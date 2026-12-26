import csv

import pytest

from tools import calibration as cal


def example(word="CASA"):
    return dict(
        normalized=word,
        original=word.lower(),
        word_type="N",
        gender="F",
        dex_text="Locuință.",
        definition="Adăpost pentru oameni.",
        scores={"style": 3},
        source="Muse",
    )


def test_blind_export_hides_source_and_predictions_and_is_stable(tmp_path):
    path = tmp_path / "blind.csv"
    cal.export([example(), example("VILA")], path)
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    assert len(rows) == 2
    assert set(rows[0]) == {
        "id",
        "normalized",
        "original",
        "word_type",
        "gender",
        "dex_text",
        "definition",
        "meaning",
        "style",
    }
    assert rows[0]["meaning"] == rows[0]["style"] == ""
    other = tmp_path / "other.csv"
    cal.export([example("VILA"), example()], other)
    assert path.read_bytes() == other.read_bytes()
    with pytest.raises(FileExistsError):
        cal.export([example()], path)


@pytest.mark.parametrize(
    "bad", ["", "-1", "5", "3.5", "edited", "duplicate", "missing"]
)
def test_import_matches_complete_unchanged_sheet_by_id(tmp_path, bad):
    path = tmp_path / "blind.csv"
    cal.export([example(), example("VILA")], path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()

    def write(rows):
        path.write_text("\n".join([lines[0], *rows]))

    rows = [line[:-2] + ",0,4" for line in lines[:0:-1]]
    write(rows)
    labels = cal.read_labels(path, [example(), example("VILA")])
    assert list(labels.values()) == [dict(meaning=0, style=4)] * 2
    if bad == "duplicate":
        rows.append(rows[0])
    elif bad == "missing":
        rows.pop()
    elif bad == "edited":
        rows[0] = rows[0].replace("Adăpost", "Construcție")
    else:
        rows[0] = rows[0][:-1] + bad
    write(rows)
    with pytest.raises(ValueError):
        cal.read_labels(path, [example(), example("VILA")])


def test_report_leaves_out_all_variants_and_weights_words_equally():
    rows = [example(), dict(example(), definition="Altă formulare."), example("VILA")]
    labels = {
        cal.blind(r)["id"]: dict(meaning=m, style=4)
        for r, m in zip(rows, [3, 3, 0], strict=True)
    }
    predictions = {key: dict(meaning=2, style=3) for key in labels}
    result = cal.report(rows, labels, predictions)
    assert result["words"] == 2
    assert result["meaning"] == dict(offset=-0.5, raw_mae=1.5, held_out_mae=3)
    assert result["style"] == dict(offset=1, raw_mae=1, held_out_mae=0)
    with pytest.raises(ValueError):
        cal.report(rows[:2], labels, predictions)


def test_export_pilot_and_archive_only_eligible_verified_context(tmp_path):
    import json

    from tools.clue_pilot import DECISION

    case = example()
    pilot = dict(
        batch=[
            dict(
                case=case,
                clues=[
                    dict(definition="Prima.", scores={}),
                    dict(definition="Refuz", rejected="bad"),
                ],
            )
        ]
    )
    archive = dict(
        candidates=[
            dict(word="X", definition="Other"),
            dict(word="VILA", definition="Istorică."),
        ]
    )
    evidence = {
        "VILA": dict(
            example("VILA"),
            morphology="attested",
            dex="compatible",
            context={"usable": 1},
        )
    }
    with pytest.raises(FileNotFoundError):
        cal.prepare(pilot, archive, evidence, tmp_path)
    rows = cal.prepare(pilot, archive, {}, tmp_path)
    assert len(rows) == 1 and rows[0]["definition"] == "Prima."
    path = tmp_path / "predictions"
    record = dict(id=rows[0]["id"], model=DECISION, meaning=2, style=3)
    path.write_text(json.dumps(record))
    assert cal.read_predictions(path, rows)[record["id"]]["meaning"] == 2
    for bad in [
        dict(record, model="wrong"),
        dict(record, style=float("nan")),
        dict(record, id="old"),
    ]:
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            cal.read_predictions(path, rows)


def test_cli_report_requires_complete_labels_before_reading_predictions(tmp_path):
    import json

    from tools.clue_pilot import DECISION

    rows = [cal.blind(example()), cal.blind(example("VILA"))]
    (tmp_path / "cases.json").write_text(json.dumps(rows))
    sheet = tmp_path / "definitions.csv"
    cal.export(rows, sheet)
    with pytest.raises(ValueError, match="ratings"):
        cal.main(["report", str(tmp_path)])
    sheet.write_text(sheet.read_text().replace(",,\n", ",2,4\n"))
    (tmp_path / "predictions.jsonl").write_text(
        "\n".join(
            json.dumps(dict(id=r["id"], model=DECISION, meaning=1, style=4))
            for r in rows
        )
    )
    cal.main(["report", str(tmp_path)])
    assert (
        json.loads((tmp_path / "report.json").read_text())["meaning"]["held_out_mae"]
        == 0
    )


def test_source_reports_stay_separate_and_single_word_is_not_calibrated():
    rows = [
        dict(cal.blind(example(word)), source=source)
        for word, source in [
            ("CASA", "muse"),
            ("VILA", "archive"),
            ("CASUTA", "archive"),
        ]
    ]
    labels = {r["id"]: dict(meaning=3, style=4) for r in rows}
    scores = {
        r["id"]: dict(meaning=1 if r["source"] == "muse" else 3, style=4) for r in rows
    }
    result = cal.report(rows, labels, scores)
    assert result["sources"]["archive"]["meaning"]["raw_mae"] == 0
    assert result["sources"]["muse"] == dict(words=1, definitions=1)

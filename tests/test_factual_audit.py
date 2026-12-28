import json

import httpx
import pytest

from tools import factual_audit as audit
from tools.calibration import blind
from tools.clue_pilot import DECISION


def case():
    return blind(
        dict(
            normalized="IN",
            original="in",
            word_type="N",
            gender="N",
            dex_text="- Pânză.",
            definition="Țesătură textilă.",
        )
    )


def test_review_reads_full_scoped_reference_without_mutating_the_frozen_case(tmp_path):
    html = (
        '<h3 class="tree-heading">in<span class="tree-pos-info">substantiv masculin</span></h3>'
        '<span class="tree-def html">Plantă.</span>'
        '<h3 class="tree-heading">in<span class="tree-pos-info">substantiv neutru</span></h3>'
        '<span class="tree-def html">Fir de in.</span>'
        '<span class="tree-def html">Pânză.</span>'
    )
    (tmp_path / "IN.json").write_text(
        json.dumps(dict(word="IN", original="in", status="ok", html=html))
    )
    row = case()
    new = audit.reference(row, tmp_path)
    assert new["dex_text"] == "- Fir de in.\n- Pânză."
    assert row == case()
    assert new["id"] != row["id"]
    assert audit.reference(dict(row, gender="F"), tmp_path) is None


def test_factual_judge_reports_support_and_contradiction_separately():
    def reply(request):
        body = json.loads(request.content)
        assert set(body["questions"]) == {"support", "contradiction"}
        assert json.loads(body["state"]["prompt"])["gloss"] == case()["dex_text"]
        answers = {
            name: dict(
                type="score",
                legend=dict(zip("01234", q["criteria"], strict=True)),
                probabilities={k: int(int(k) == value) for k in "01234"},
            )
            for (name, q), value in zip(body["questions"].items(), [2, 0], strict=True)
        }
        return httpx.Response(200, json=dict(model=DECISION, answers=answers))

    with httpx.Client(
        base_url="http://local", transport=httpx.MockTransport(reply)
    ) as client:
        assert audit.assess(client, case()) == dict(support=2, contradiction=0)


def test_pairs_skip_missing_evidence_and_reuse_identical_references():
    row = case()
    calls = []

    def score(r):
        calls.append(r)
        return dict(support=3, contradiction=0)

    assert audit.pair(row, None, score) == {"id": row["id"], "status": "unscored"}
    assert calls == []
    same = audit.pair(row, row, score)
    assert same["before"] == same["after"]
    assert calls == [row]
    changed = blind(dict(row, dex_text="Altă glosă."))
    assert audit.pair(row, changed, score)["reference_id"] == changed["id"]
    assert calls == [row, row, changed]
    with pytest.raises(ValueError):
        audit.pair(dict(row, definition="Modificat"), row, score)


def test_summary_separates_reference_changes_from_unscored_cases():
    weak = dict(support=1, contradiction=0)
    strong = dict(support=4, contradiction=0)
    conflict = dict(support=0, contradiction=4)
    rows = [
        dict(id="a", reference_id="b", status="scored", before=weak, after=strong),
        dict(id="c", reference_id="c", status="scored", before=weak, after=weak),
        dict(id="d", status="unscored"),
    ]
    report = audit.summarize(rows, [[strong, conflict, weak], [weak, weak, weak]])
    assert report["changed"] == 1 and report["unscored"] == 1
    assert report["mean_delta"] == dict(support=3, contradiction=0)
    assert report["control_passes"] == 1
    assert audit.summarize(rows[1:], [])["mean_delta"] is None


def test_coverage_counts_unique_words_not_repeated_generations():
    row = case()
    other = blind(dict(row, definition="Alt indiciu."))
    pairs = [
        (r, blind(dict(r, dex_text="- Fir de in.\n- Material."))) for r in (row, other)
    ]
    assert audit.coverage(pairs) == dict(words=1, retained=0, added=2, removed=1)

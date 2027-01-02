import hashlib
import json
from types import SimpleNamespace

import pytest

from rebus_generator.platform.io.loc6 import prepare_words
from rebus_generator.platform.io.rust_bridge import (
    _load_words,
    _materialize_augmented_words,
)
from rebus_generator.workflows.generate.prepare import (
    _choose_metadata_variants_for_puzzle,
)


def test_compound_resolves_each_identity_before_definition():
    clue = SimpleNamespace(word_normalized="NOR - CASA")
    puzzle = SimpleNamespace(horizontal_clues=[clue])
    metadata = {
        "NOR": [dict(original="nor", word_type="N", loc_ids=[2])],
        "CASA": [dict(original="casă", word_type="N", loc_ids=[7])],
    }
    selected = _choose_metadata_variants_for_puzzle(puzzle, metadata)
    assert selected == {k: v[0] for k, v in metadata.items()}
    assert clue.word_original == "nor - casă"


def bundle(root, level=4, extra=""):
    folder = root / "baseline"
    folder.mkdir(exist_ok=True)
    words = folder / "words.json"
    words.write_text(
        json.dumps(
            [
                dict(
                    normalized="NOR",
                    original="nor",
                    word_type="N",
                    length=3,
                    rarity_level=level,
                )
            ]
        )
    )
    (folder / "source.csv").write_text(
        "id,word,type,gender,rarity_level,added\n"
        f"9,nor,N,M,{level},t\n2,nor,N,M,{level},f\n" + extra
    )
    (folder / "conflicts.json").write_text("{}")
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  baseline/{p.name}\n"
            for p in folder.iterdir()
        )
    )
    return words


def test_active_ids_and_rarity_are_pinned_without_supplements(tmp_path):
    source = bundle(tmp_path)
    path = prepare_words(source, tmp_path / "cache")
    rows = _load_words(path)
    assert rows[0]["loc_ids"] == [2, 9]
    assert rows[0]["added_ids"] == [9]
    assert rows[0]["gender"] == "M"
    assert rows[0]["rarity_level"] == 4
    assert _materialize_augmented_words(path, rows) == (path, rows)
    assert prepare_words(bundle(tmp_path, 3), tmp_path / "cache") != path


@pytest.mark.parametrize(
    "extra", ["1,nor,N,M,1,f\n", "1,nor,A,,4,f\n", "9,nor,N,M,4,t\n"]
)
def test_incompatible_source(tmp_path, extra):
    with pytest.raises(ValueError):
        prepare_words(bundle(tmp_path, extra=extra), tmp_path / "cache")


def test_tampering(tmp_path):
    path = bundle(tmp_path)
    path.write_text("[]")
    with pytest.raises(ValueError, match="SHA256"):
        prepare_words(path, tmp_path / "cache")


def test_legacy_conflicts_fail_in_both_orders(tmp_path):
    path = tmp_path / "words.json"
    rows = [
        dict(normalized="ATA", original=w, length=3, word_type="N", rarity_level=4)
        for w in ("ata", "ată", "ață")
    ]
    for order in (rows, rows[::-1]):
        path.write_text(json.dumps(order))
        with pytest.raises(ValueError, match="ATA"):
            _load_words(path)


def test_loc6_download_excludes_ambiguous_keys():
    from rebus_generator.workflows.generate.download import unambiguous_words

    rows = [
        dict(id=i, word=w, type="N", gender="M", rarity_level=4)
        for i, w in enumerate(("ata", "ată", "ață", "nor", "nor"), 1)
    ]
    assert unambiguous_words(rows) == unambiguous_words(rows[::-1])
    assert [r["normalized"] for r in unambiguous_words(rows)] == ["NOR"]


def test_crossings_count_each_edge_once():
    from tools.loc6_report import metrics

    grid = dict(
        words=[dict(slot_id=i, normalized=w) for i, w in enumerate("ABC")],
        slots=[
            dict(id=i, intersections=[dict(other_slot_id=j) for j in neighbors])
            for i, neighbors in enumerate([[1], [0, 2], [1]])
        ],
    )
    assert metrics(grid, dict(A=4, B=5, C=3)) == (1 / 3, 1 / 3, 0.5)


def test_download_groups_exact_identities_only():
    from rebus_generator.workflows.generate.download import unambiguous_words

    rows = [
        dict(id=i, word=w, type=pos, gender=gender, rarity_level=level)
        for i, (w, pos, gender, level) in enumerate(
            [
                ("nor", "N", "M", 2),
                ("nor", "N", "M", 2),
                ("post", "N", "M", 3),
                ("post", "N", "N", 3),
                ("mare", "A", None, 1),
                ("mare", "N", "F", 1),
                ("mic", "A", None, 2),
                ("mic", "A", None, 3),
                ("x", "N", "M", 2),
                ("a-b", "A", None, 2),
            ],
            1,
        )
    ]
    assert unambiguous_words(rows[::-1]) == [
        dict(
            normalized="NOR",
            original="nor",
            length=3,
            word_type="N",
            gender="M",
            rarity_level=2,
            loc_ids=[1, 2],
            source="loc6",
            sense_verified=False,
        )
    ]


def test_download_active_pages_and_fail_closed(monkeypatch, tmp_path):
    from unittest.mock import MagicMock, call
    from rebus_generator.workflows.generate import download

    client = MagicMock()
    client.table.side_effect = lambda name: (
        client.table.return_value if name == "loc_words" else pytest.fail(name)
    )
    monkeypatch.setattr(download, "SUPABASE_URL", "offline")
    monkeypatch.setattr(download, "SUPABASE_SERVICE_ROLE_KEY", "offline")
    monkeypatch.setattr(download, "create_client", lambda *_: client)
    table = client.table.return_value
    query = table.select.return_value
    execute = query.gt.return_value.order.return_value.limit.return_value.execute
    first = dict(id=3, word="post", type="N", gender="M", rarity_level=3)
    last = dict(id=21, word="citi", type="V", gender=None, rarity_level=1)
    page = SimpleNamespace(data=[first], count=3)
    execute.side_effect = [
        page,
        SimpleNamespace(data=[dict(first, id=10, gender="N"), last]),
    ]
    target = tmp_path / "words.json"
    download.run("-", str(target))
    assert client.table.call_args_list == [call("loc_words")] * 2
    assert table.select.call_args_list[0] == call(
        "id,word,type,gender,rarity_level", count="exact"
    )
    assert query.gt.call_args_list == [call("id", 0), call("id", 3)]
    assert query.gt.return_value.order.call_args_list == [call("id")] * 2
    saved = target.read_bytes()
    (row,) = json.loads(saved)
    assert row["loc_ids"] == [21] and row["gender"] == ""
    for bad in (
        [],
        [first, last],
        [last, last],
        [last, dict(last, id=25, rarity_level=None)],
        [last, dict(first, id=30, gender=None)],
    ):
        execute.side_effect = [page, SimpleNamespace(data=bad)]
        with pytest.raises(ValueError):
            download.run("-", str(target))
        assert target.read_bytes() == saved

import pytest
from tools.lexical_audit import morphology


def test_cross_snapshot_identity_ignores_ids_and_finite_verb_mismatch():
    source = [("1", "ști", "V", ""), ("2", "casă", "N", "F")]
    evidence = [
        dict(
            id="1",
            word="casă",
            pos="N",
            gender="F",
            paradigms=[
                dict(
                    slots=[
                        dict(value="casă", status="attested"),
                        dict(status="mismatch"),
                    ]
                )
            ],
        ),
        dict(
            id="2",
            word="ști",
            pos="V",
            gender="",
            paradigms=[dict(slots=[dict(status="mismatch")])],
        ),
    ]
    assert morphology(source, evidence) == {"1": "indicative_only", "2": "attested"}
    with pytest.raises(ValueError, match="inventory"):
        morphology(source, evidence[:1])
    duplicate = dict(evidence[0], id="3", paradigms=[])
    result = morphology(source + [("3", "casă", "N", "F")], evidence + [duplicate])
    assert result["2"] == result["3"] == "ambiguous"


def test_only_definitions_under_exact_headword_pos_and_gender_count():
    from tools.lexical_audit import dex_support

    def tree(word, pos):
        return f'<h3 class="tree-heading"><div>{word}<span class="tree-pos-info">{pos}</span></div></h3><div class="tree-body"><span class="tree-def html">O locuință.</span></div>'

    entry = dict(
        word="CASA",
        original="casă",
        status="ok",
        html=tree("casa", "verb") + tree("casă", "substantiv neutru"),
    )
    assert dex_support(entry, "CASA", "casă", "N", "F") == ("incompatible_heading", 0)
    entry["html"] += tree(
        'c<span class="tonic-accent">a</span>să', "substantiv feminin"
    )
    assert dex_support(entry, "CASA", "casă", "N", "F") == ("compatible", 1)
    entry["original"] = "CASĂ"
    assert dex_support(entry, "CASA", "casă", "N", "F") == ("compatible", 1)
    assert dex_support(entry, "CASA", "casa", "V", "") == ("cache_collision", 0)


def test_collision_review_requires_exact_tree_and_preserves_strict_status():
    from tools.lexical_audit import collision_review, dex_support

    entry = dict(
        word="CASA",
        original="casa",
        status="ok",
        html=(
            '<h3 class="tree-heading">casă<span class="tree-pos-info">substantiv feminin</span></h3>'
            '<div class="tree-body"><span class="tree-def html">O locuință.</span></div>'
        ),
    )
    args = (entry, "CASA", "casă", "N", "F")
    assert collision_review(*args) == "exact_tree"
    assert dex_support(*args) == ("cache_collision", 0)
    assert collision_review(*args[:-1], "M") == "incompatible_heading"
    entry["word"] = "CAS"
    assert collision_review(*args) == "wrong_key"


def test_review_does_not_borrow_a_definition_from_a_different_heading():
    from tools.lexical_audit import collision_review

    entry = dict(
        word="CASA",
        original="casa",
        status="ok",
        html=(
            '<h3 class="tree-heading">casă<span class="tree-pos-info">substantiv feminin</span></h3>'
            '<div class="tree-body"></div><h3 class="tree-heading other">casa</h3>'
            '<div class="tree-body"><span class="tree-def html">A anula.</span></div>'
        ),
    )
    assert collision_review(entry, "CASA", "casă", "N", "F") == "no_definition"


def test_exposure_counts_each_crossing_once_and_preserves_unselected_keys():
    from tools.lexical_audit import exposure

    inventory = {
        w: dict(
            original=w.lower(),
            dex="missing",
            morphology="attested",
            rarity_level=4,
            added=False,
        )
        for w in ["AA", "BB", "CC"]
    }
    grid = dict(
        words=[
            dict(slot_id=i, normalized=w, original=w.lower())
            for i, w in enumerate(["AA", "BB"])
        ],
        slots=[dict(id=i, intersections=[dict(other_slot_id=1 - i)]) for i in range(2)],
    )
    result = exposure(inventory, [grid, None, grid])
    assert result["unsupported_crossings"] == 2
    assert result["solved"] == 2
    assert result["repeated_keys"] == 2
    assert inventory["CC"]["uses"] == 0

    grid["words"][0]["original"] = "other"
    with pytest.raises(ValueError, match="identity"):
        exposure(inventory, [grid])


def test_audit_checks_snapshot_and_keeps_lexical_data_private(tmp_path):
    import json
    from hashlib import sha256
    from tools.lexical_audit import audit

    root = tmp_path / "baseline"
    root.mkdir()
    dex = tmp_path / "dex"
    dex.mkdir()
    rows = [
        ["1", "casă", "N", "F", "4", "t"],
        ["2", "ac", "N", "N", "2", "f"],
        ["3", "ac", "N", "M", "3", "f"],
    ]
    words = json.dumps(
        [
            dict(
                original="casă",
                normalized="CASA",
                length=4,
                word_type="N",
                rarity_level=4,
            )
        ]
    ).encode()
    files = {
        "words.json": words,
        "conflicts.json": json.dumps({"AC": rows[1:]}).encode(),
        "source.csv": (
            "id,word,type,gender,rarity_level,added\n"
            + "\n".join(",".join(r) for r in rows)
        ).encode(),
    }
    for name, data in files.items():
        (root / name).write_bytes(data)
    (tmp_path / "SHA256SUMS").write_text(
        "".join(
            f"{sha256(data).hexdigest()}  baseline/{name}\n"
            for name, data in files.items()
        )
    )
    morph = tmp_path / "morph"
    morph.write_text(
        "\n".join(
            json.dumps(dict(id=i, word=w, pos=p, gender=g, paradigms=[]))
            for i, w, p, g, *_ in rows
        )
    )
    (tmp_path / "config.json").write_text(
        json.dumps(dict(count=1, first=341, words=sha256(words).hexdigest()))
    )
    for size in (7, 9, 11):
        (tmp_path / f"{size}-341.json").write_text(
            json.dumps(
                {arm: dict(grid=None) for arm in ("base", "replay", "candidate")}
            )
        )
    (dex / "CASA.json").write_text(
        json.dumps(dict(word="CASA", original="casa", status="ok", html=""))
    )
    summary, private = audit(root, morph, dex, tmp_path)
    assert summary["config"]["first"] == 341
    assert summary["collision_keys"] == {"unverified": 1}
    assert summary["collision_uses"] == {}
    assert summary["context_uses"] == {"legacy": 0, "scoped": 0, "usable": 0}
    assert private["CASA"]["context"]["scoped"] == 0
    assert private["CASA"]["collision_review"] == "unverified"
    assert summary["conflicts"] == 1
    assert summary["conflict_axes"] == {"gender": 1, "level": 1}
    assert "CASA" not in json.dumps(summary)
    assert private["CASA"]["added"]
    assert private["AC"]["conflict"]
    (tmp_path / "config.json").write_text(json.dumps(dict(count=1, words="wrong")))
    with pytest.raises(ValueError, match="benchmark dictionary"):
        audit(root, morph, dex, tmp_path)
    (root / "words.json").write_bytes(b"[]")
    with pytest.raises(ValueError, match="SHA256"):
        audit(root, morph, dex, tmp_path)

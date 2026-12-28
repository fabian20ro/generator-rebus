import json
import pytest

from tools.editorial_report import report, load_votes

target = dict(puzzleId="p", revision="2026-01-01T00:00:00Z", clueId="c")
clue = dict(
    target,
    word_normalized="IN",
    word_original="in",
    word_type="N",
    definition="Plantă.",
    verified=True,
    semantic_score=4,
    rebus_score=3,
)
vote = dict(
    target,
    votes=4,
    easy=0,
    medium=0,
    hard=2,
    unclear=1,
    incorrect=2,
    typo=0,
    observed=3,
    withReveal=1,
)


def test_empty_or_superseded_feedback_is_not_an_easy_rating(tmp_path):
    assert report([], [], {}, tmp_path)["rows"] == []
    result = report([vote], [dict(clue, revision="2026-02-01T00:00:00Z")], {}, tmp_path)
    assert result["rows"] == []
    assert result["unmatched_votes"] == 4
    assert result["unmatched_targets"] == 1


def test_report_preserves_denominators_scores_and_exact_lexical_identity(tmp_path):
    inventory = {"IN": dict(original="IN", word_type="N", gender="M", rarity_level=5)}
    (row,) = report([vote], [clue], inventory, tmp_path)["rows"]
    assert row["hardRate"] == 1
    assert row["rated"] == 2
    assert row["revealRate"] == 1 / 3
    assert row["semantic_score"] == 4 and row["rebus_score"] == 3
    assert row["rarity"] == 5 and row["dex"] == "missing"
    assert row["incorrect"] == 2

    homograph = dict(clue, word_original="în")
    (row,) = report([vote], [homograph], inventory, tmp_path)["rows"]
    assert row["rarity"] is None and row["dex"] == "unmatched"


def test_groups_pool_counts_and_preserve_missing_evidence(tmp_path):
    other = dict(clue, clueId="d")
    more = dict(vote, clueId="d", votes=8, hard=0, easy=8, observed=0, withReveal=0)
    data = report([vote, more], [clue, other], {}, tmp_path)
    (group,) = data["groups"]["semantic_score"]
    assert group["value"] == 4 and group["targets"] == 2
    assert group["hardRate"] == 0.2 and group["revealRate"] == 1 / 3
    assert data["rows"][1]["revealRate"] is None
    assert data["groups"]["rarity"][0]["value"] is None


def test_rejects_duplicate_targets_and_impossible_counts(tmp_path):
    for votes, clues in [
        ([vote, vote], [clue]),
        ([vote], [clue, clue]),
        ([dict(vote, withReveal=4)], [clue]),
    ]:
        with pytest.raises(ValueError):
            report(votes, clues, {}, tmp_path)


def test_reads_one_successful_wrangler_result_even_when_empty(tmp_path):
    path = tmp_path / "feedback.json"
    path.write_text(json.dumps([{"success": True, "results": []}]))
    assert load_votes(path) == []
    path.write_text(json.dumps([{"success": False, "results": []}]))
    with pytest.raises(ValueError):
        load_votes(path)


def test_only_gender_compatible_glosses_are_counted(tmp_path):
    html = (
        '<h3 class="tree-heading">in<span class="tree-pos-info">substantiv masculin</span></h3>'
        '<span class="tree-def html">Plantă.</span>'
        '<h3 class="tree-heading">in<span class="tree-pos-info">substantiv neutru</span></h3>'
        '<span class="tree-def html">Pânză.</span>'
    )
    (tmp_path / "IN.json").write_text(
        json.dumps(dict(word="IN", original="in", status="ok", html=html))
    )
    inventory = {"IN": dict(original="in", word_type="N", gender="M", rarity_level=5)}
    (row,) = report([vote], [clue], inventory, tmp_path)["rows"]
    assert row["dex"] == "compatible"
    assert row["glosses"] == 1

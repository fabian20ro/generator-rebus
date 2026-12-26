import pytest

from tools.grid_benchmark import compare, summarize


def test_replay_ignores_only_timings_and_pairs_only_successes():
    grid = {"stats": {"elapsed_ms": 1}, "words": [{"normalized": "AA"}]}
    replay = dict(grid, stats={"elapsed_ms": 2})
    changed = dict(grid, words=[{"normalized": "BB"}])
    assert compare(grid, replay, changed) == 0
    assert compare(grid, replay, None) is None
    with pytest.raises(ValueError, match="replay"):
        compare(grid, changed, changed)


def test_crossings_and_distribution_on_paired_successes():
    grid = {
        "stats": {"chosen_black_count": 1},
        "quality": {"average_length": 3, "two_letter_words": 0},
        "words": [
            {"slot_id": i, "normalized": w} for i, w in enumerate(["AAA", "ABA", "ACA"])
        ],
        "slots": [
            {"id": i, "intersections": [{"other_slot_id": j} for j in edges]}
            for i, edges in enumerate([[1, 2], [0], [0]])
        ],
    }
    result = summarize(grid, {"AAA": 4, "ABA": 5, "ACA": 1})
    assert result["cross45"] == 50
    assert result["rare"] == pytest.approx(200 / 3)
    assert result["level5"] == pytest.approx(100 / 3)

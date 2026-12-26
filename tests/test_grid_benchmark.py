import pytest

from tools.grid_benchmark import compare, summarize


def test_paired_diversity_measures_exposure_without_counting_failed_pairs():
    from tools.grid_benchmark import paired_diversity

    def arm(word):
        return dict(
            grid=dict(
                words=[dict(normalized=word)], quality=dict(score=9, average_rarity=2)
            )
            if word
            else None
        )

    runs = [dict(base=arm("AA"), candidate=arm(w)) for w in ["AA", "BB", None]]
    result = paired_diversity(runs, {"AA": 3})
    assert result["base"]["peak"] == 2
    assert result["candidate"]["peak"] == 1
    assert result["candidate"]["historical_uses"] == 1
    assert result["candidate"]["distinct"] == 2
    assert result["delta"] == pytest.approx(-0.5)
    assert result["se"] == pytest.approx(0.5)
    assert paired_diversity([], {})["delta"] is None


def test_repeat_costs_count_solved_baselines_once_and_reject_leakage(tmp_path):
    import json
    from tools.grid_benchmark import repeat_costs

    config = dict(words="abc", count=2)
    (tmp_path / "config.json").write_text(json.dumps(config))
    for seed, keys in [(41, ["AA", "AA", "BB"]), (42, ["AA"])]:
        arm = dict(grid=dict(stats={}, words=[dict(normalized=k) for k in keys]))
        for size in (7, 9, 11):
            run = dict(base=arm, replay=arm, candidate=dict(grid=None))
            if size == 11:
                run["base"] = run["replay"] = dict(grid=None)
            (tmp_path / f"{size}-{seed}.json").write_text(json.dumps(run))
    assert repeat_costs(tmp_path, "abc", 43) == {"AA": 10, "BB": 5}
    with pytest.raises(ValueError, match="overlap"):
        repeat_costs(tmp_path, "abc", 42)
    with pytest.raises(ValueError, match="dictionary"):
        repeat_costs(tmp_path, "wrong", 43)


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

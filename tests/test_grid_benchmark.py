import pytest

from tools.grid_benchmark import compare, summarize


def test_guard_filters_both_rare_crossing_count_and_share():
    from tools.grid_benchmark import guarded_choice

    levels = {"AA": 4, "BB": 5, "CC": 1, "DD": 4, "EE": 1}

    def grid(words):
        return dict(
            words=[dict(slot_id=i, normalized=w) for i, w in enumerate(words)],
            slots=[
                dict(
                    id=0,
                    intersections=[dict(other_slot_id=i) for i in range(1, len(words))],
                )
            ],
        )

    base = grid(["AA", "BB", "CC"])
    safe = grid(["AA", "CC", "EE"])
    assert guarded_choice(base, safe, levels) is safe
    assert guarded_choice(base, grid(["AA", "BB"]), levels) is base
    assert (
        guarded_choice(grid(["AA", "BB"]), grid(["AA", "BB", "DD", "CC"]), levels)[
            "words"
        ]
        == grid(["AA", "BB"])["words"]
    )
    assert guarded_choice(base, None, levels) is base
    assert guarded_choice(None, safe, levels) is safe
    assert guarded_choice(None, base, levels) is None
    with pytest.raises(ValueError, match="duplicate grid answer"):
        guarded_choice(base, grid(["AA", "AA"]), levels)


def test_guarded_report_keeps_raw_outcomes_and_accounts_for_fallback_cost():
    from tools.grid_benchmark import apply_guard

    def arm(word):
        return dict(
            seconds=1,
            grid=dict(
                words=[
                    dict(slot_id=0, normalized="AA"),
                    dict(slot_id=1, normalized=word),
                ],
                slots=[dict(id=0, intersections=[dict(other_slot_id=1)])],
            ),
        )

    run = dict(base=arm("BB"), candidate=arm("CC"))
    stats = apply_guard([run], {"AA": 4, "BB": 1, "CC": 5})
    assert stats["rejected"] == 1
    assert stats["choices"] == ["base"]
    assert stats["changed"] == 0
    assert run["candidate"]["grid"] == run["base"]["grid"]
    assert run["candidate"]["seconds"] == 2
    assert run["raw"]["grid"] != run["candidate"]["grid"]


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

import pytest

from rebus_generator.domain.crossing_selection import select_grid


def grid(rare, *, five=0, edges=20, score=1000, blacks=16):
    slots, words = [], []
    for i in range(edges):
        for j in (0, 1):
            ident = 2 * i + j
            slots.append(dict(id=ident, intersections=[dict(other_slot_id=ident ^ 1)]))
            level = 5 if i < five else 4 if i < rare else 2
            words.append(dict(slot_id=ident, normalized=f"{level}-{ident}"))
    return dict(
        words=words,
        slots=slots,
        quality=dict(score=score),
        stats=dict(chosen_black_count=blacks, elapsed_ms=20),
    )


def select(first, second=None, size=11):
    calls = []

    def generate(seed):
        calls.append(seed)
        if seed == 41:
            return first
        assert seed == 1041 and len(calls) == 2
        if isinstance(second, Exception):
            raise second
        return second

    chosen = select_grid(size, 41, generate, lambda key: int(key[0]))
    return chosen, calls


def test_selects_lower_fraction_at_guard_limits():
    initial = grid(8, five=2)
    alternative = grid(9, edges=24, five=2, score=990, blacks=18)
    choice, calls = select(initial, alternative)
    assert choice is alternative
    assert calls == [41, 1041]


@pytest.mark.parametrize("size,rare", [(11, 7), (11, 6), (7, 15), (9, 20), (15, 12)])
def test_no_retry_at_or_below_threshold_or_other_sizes(size, rare):
    initial = grid(rare)
    assert select(initial, size=size) == (initial, [41])


@pytest.mark.parametrize(
    "alternative",
    [
        grid(6, edges=15),
        grid(7, edges=14),
        grid(5, five=3),
        grid(3, score=989.99),
        grid(4, blacks=19),
    ],
)
def test_each_guard_preserves_the_original(alternative):
    initial = grid(8, five=2)
    assert select(initial, alternative) == (initial, [41, 1041])


def test_decision_reports_both_grids_and_total_engine_time():
    choice, _ = select(grid(8, five=2), grid(4, five=1))
    stats = choice["stats"]
    event = stats["crossing_selection"]
    assert event["decision"] == "accepted"
    assert event["selected_seed"] == 1041
    assert event["base"]["hard"] == 8 and event["base"]["edges"] == 20
    assert event["alternative"]["both5"] == 1
    assert stats["elapsed_ms"] == 40
    rejected, _ = select(grid(8), grid(4, five=1, score=980))
    assert rejected["stats"]["crossing_selection"]["reasons"] == ["both5", "score"]
    skipped, _ = select(grid(7))
    assert skipped["stats"]["crossing_selection"]["decision"] == "skipped"


def test_optional_failure_preserves_first_solution_and_reports_failure():
    first = grid(9)
    choice, calls = select(first, RuntimeError("no solution"))
    assert choice is first and calls == [41, 1041]
    assert choice["stats"]["crossing_selection"]["decision"] == "failed"
    assert choice["stats"]["elapsed_ms"] >= 20
    with pytest.raises(RuntimeError, match="base"):
        select_grid(
            11, 41, lambda seed: (_ for _ in ()).throw(RuntimeError("base")), int
        )


def test_phase_one_renders_selected_grid_and_emits_audit(monkeypatch, tmp_path):
    import json
    from types import SimpleNamespace
    from rebus_generator.platform.io import rust_bridge

    rows = [
        dict(normalized=k, source="loc6", rarity_level=v)
        for k, v in [("AA", 5), ("AB", 4), ("AC", 2)]
    ]
    calls = []

    def engine(cmd, **kwargs):
        seed = int(cmd[cmd.index("--seed") + 1])
        calls.append(seed)
        assert cmd[-2:] == ["--step-time-budget-ms", "150"]
        answer = "AB" if seed == 41 else "AC"
        payload = dict(
            template=[[True, True], [True, False]],
            filled_grid=[["A", "A"], [answer[1], None]],
            slots=[
                dict(
                    id=0,
                    direction="H",
                    start_row=0,
                    intersections=[dict(other_slot_id=1)],
                ),
                dict(
                    id=1,
                    direction="V",
                    start_col=0,
                    intersections=[dict(other_slot_id=0)],
                ),
            ],
            words=[
                dict(slot_id=0, normalized="AA"),
                dict(slot_id=1, normalized=answer),
            ],
            quality=dict(score=1000),
            stats=dict(chosen_black_count=1, elapsed_ms=7),
        )
        return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(payload))

    events = []
    monkeypatch.setattr(rust_bridge, "RUST_ENGINE_BINARY", tmp_path)
    monkeypatch.setattr(rust_bridge.subprocess, "run", engine)
    monkeypatch.setattr(
        rust_bridge,
        "audit",
        lambda event, payload: events.append((event, payload)),
        raising=False,
    )
    result = rust_bridge._best_candidate(
        11,
        "Test",
        rows,
        SimpleNamespace(randint=lambda *_: 41),
        words_path=tmp_path / "words.json",
        word_metadata={"AA": dict(normalized="AA", source="loc6", rarity_level=1)},
        step_time_budget_ms=150,
    )
    assert calls == [41, 1041]
    assert "AC" in result.markdown and "AB" not in result.markdown
    assert events == [("phase1.crossing_selection", result.stats["crossing_selection"])]

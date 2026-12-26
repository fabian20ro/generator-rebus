from tools.diversity import compare_pools, describe, select_series


def test_penalty_uses_only_previous_winners_and_never_drops_a_solution():
    def grid(word, score, black=1):
        return dict(
            words=[dict(normalized=word)],
            quality=dict(score=score, average_rarity=2),
            stats=dict(chosen_black_count=black),
        )

    a, b, c = grid("AA", 10), grid("BB", 9), grid("CC", 11, 2)
    pools = [[a, b], [None, None], [a, b], [c, a], [None, b]]
    assert select_series(pools, 0) == [a, None, a, a, b]
    assert select_series(pools, 2) == [a, None, b, a, b]
    result = compare_pools(pools)
    assert result["two_solutions"] == 3
    assert result["equal_blacks"] == 2
    assert result["switched"] == 1


def test_report_counts_failures_and_tracks_concentration_by_length():
    a = dict(
        words=[dict(normalized="AA"), dict(normalized="BBB")],
        quality=dict(score=9, average_rarity=3),
    )
    result = describe([a, None, a])
    assert result["solved"] == 2
    assert result["by_length"][2] == dict(distinct=1, total=2, peak=2)
    assert result["peak"] == 2

"""One optional retry for rare crossings in 11×11 grids."""

from time import monotonic


def _metrics(grid, level):
    ranks = {w["slot_id"]: level(w["normalized"]) for w in grid["words"]}
    edges = hard = both5 = 0
    for slot in grid["slots"]:
        i = slot["id"]
        for intersection in slot["intersections"]:
            j = intersection["other_slot_id"]
            if i < j:
                lower = min(ranks[i], ranks[j])
                edges += 1
                hard += lower >= 4
                both5 += lower == 5
    return dict(
        edges=edges,
        hard=hard,
        both5=both5,
        score=grid["quality"]["score"],
        blacks=grid["stats"]["chosen_black_count"],
        elapsed_ms=grid["stats"]["elapsed_ms"],
    )


def _rejections(base, other):
    if other["hard"] * base["edges"] >= base["hard"] * other["edges"]:
        yield "rate"
    if other["both5"] > base["both5"]:
        yield "both5"
    if other["score"] < base["score"] - 10:
        yield "score"
    if other["blacks"] > base["blacks"] + 2:
        yield "blacks"


def select_grid(size, seed, generate, level):
    initial = generate(seed)
    if size != 11:
        return initial
    base = _metrics(initial, level)
    event = dict(base_seed=seed, selected_seed=seed, decision="skipped", base=base)
    chosen = initial
    if 100 * base["hard"] > 35 * base["edges"]:
        event["alternative_seed"] = seed + 1000
        start = monotonic()
        try:
            alternative = generate(seed + 1000)
            other = _metrics(alternative, level)
        except (
            RuntimeError,
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
        ) as exc:
            extra_ms = round((monotonic() - start) * 1000)
            event.update(decision="failed", error=type(exc).__name__)
        else:
            extra_ms = other["elapsed_ms"]
            reasons = list(_rejections(base, other))
            event.update(alternative=other, reasons=reasons, decision="rejected")
            if not reasons:
                chosen = alternative
                event.update(selected_seed=seed + 1000, decision="accepted")
        event["extra_ms"] = extra_ms
        chosen["stats"]["elapsed_ms"] = base["elapsed_ms"] + extra_ms
    chosen["stats"]["crossing_selection"] = event
    return chosen

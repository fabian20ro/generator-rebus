"""Paired offline reranking of fixed-work baseline grids."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from rebus_generator.platform.io.loc6 import verified_files
from tools.grid_benchmark import BINARY, SIZES, solve


def select_series(pools, penalty):
    seen = Counter()

    def rank(grid):
        repeats = sum(seen[w["normalized"]] for w in grid["words"])
        score = grid["quality"]["score"] - penalty * repeats
        return -grid["stats"]["chosen_black_count"], score

    result = []
    for pool in pools:
        winner = max((g for g in pool if g is not None), key=rank, default=None)
        if winner is not None:
            seen.update({w["normalized"] for w in winner["words"]})
        result.append(winner)
    return result


def describe(series):
    grids = [g for g in series if g is not None]
    counts = defaultdict(Counter)
    for grid in grids:
        for w in grid["words"]:
            key = w["normalized"]
            counts[len(key)][key] += 1
    by_length = {
        n: dict(distinct=len(c), total=c.total(), peak=max(c.values()))
        for n, c in counts.items()
    }
    return dict(
        solved=len(grids),
        by_length=by_length,
        peak=max((v["peak"] for v in by_length.values()), default=0),
        distinct=sum(v["distinct"] for v in by_length.values()),
        total=sum(v["total"] for v in by_length.values()),
        **{
            k: mean(g["quality"][k] for g in grids) if grids else None
            for k in ("score", "average_rarity")
        },
    )


def compare_pools(pools):
    base = select_series(pools, 0)
    candidate = select_series(pools, 2)
    pairs = [(a, b) for a, b in pools if a is not None and b is not None]
    return dict(
        base=describe(base),
        candidate=describe(candidate),
        two_solutions=len(pairs),
        equal_blacks=sum(
            a["stats"]["chosen_black_count"] == b["stats"]["chosen_black_count"]
            for a, b in pairs
        ),
        switched=sum(a is not b for a, b in zip(base, candidate, strict=True)),
    )


def run(args):
    data = verified_files(args.root / "baseline")["words.json"]
    config = dict(
        binary=sha256(BINARY.read_bytes()).hexdigest(),
        words=sha256(data).hexdigest(),
        first=141,
        last=340,
        nodes=args.nodes,
        templates=args.templates,
    )
    manifest = json.dumps(config, sort_keys=True)
    out = Path("build/diversity") / sha256(manifest.encode()).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    print(out, flush=True)
    words = out / "words.json"
    if words.with_suffix(".profile.json").exists():
        raise ValueError("unexpected dictionary profile")
    words.write_bytes(data)
    (out / "config.json").write_text(manifest)
    seeds = range(config["first"], config["last"] + 1)

    def trial(pair):
        size, seed = pair
        path = out / f"{size}-{seed}.json"
        if not path.exists():
            grid = solve(words, size, seed, args)["grid"]
            path.with_suffix(".tmp").write_text(json.dumps(grid))
            path.with_suffix(".tmp").replace(path)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(trial, ((size, seed) for seed in seeds for size in SIZES)))
    report = {}
    for size in SIZES:
        grids = [
            json.loads((out / f"{size}-{seed}.json").read_bytes()) for seed in seeds
        ]
        pools = list(zip(grids[::2], grids[1::2], strict=True))
        report[size] = compare_pools(pools)
    (out / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.set_defaults(nodes=300, templates=32)
    run(parser.parse_args())

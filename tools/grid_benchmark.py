"""Paired offline trial. Run as python -m tools.grid_benchmark."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean, stdev
import subprocess
from time import monotonic

from rebus_generator.platform.io.loc6 import verified_files

from tools.loc6_report import metrics

BINARY = Path("engines/crossword-engine/target/release/crossword_phase1")
SIZES = (7, 9, 11)


def compare(base, replay, candidate):
    def stable(grid):
        if grid is None:
            return None
        stats = grid["stats"].copy()
        for key in ("elapsed_ms", "inward_elapsed_ms", "outward_elapsed_ms"):
            stats.pop(key, None)
        return dict(grid, stats=stats)

    if stable(base) != stable(replay):
        raise ValueError("baseline replay mismatch")
    if not base or not candidate:
        return None
    a, b = [{w["normalized"] for w in grid["words"]} for grid in (base, candidate)]
    return len(a & b) / len(a | b)


def summarize(grid, levels):
    ranks = [levels[w["normalized"]] for w in grid["words"]]
    four, five, cross = metrics(grid, levels)
    return {
        **{f"level{i}": 100 * ranks.count(i) / len(ranks) for i in range(1, 6)},
        "rare": 100 * (four + five),
        "cross45": 100 * cross,
        "length": grid["quality"]["average_length"],
        "short": grid["quality"]["two_letter_words"],
        "black": grid["stats"]["chosen_black_count"],
    }


def report(out):
    levels = {
        row["normalized"]: row["rarity_level"]
        for row in json.loads((out / "words.json").read_bytes())
    }
    count = json.loads((out / "config.json").read_text())["count"]
    for size in SIZES:
        runs = [
            json.loads((out / f"{size}-{seed}.json").read_bytes())
            for seed in range(41, 41 + count)
        ]
        arms = ("base", "candidate")
        overlap = []
        pairs = []
        for run in runs:
            j = compare(*(run[k]["grid"] for k in ("base", "replay", "candidate")))
            if j is not None:
                overlap.append(j)
                pairs.append(run)
        print(
            size,
            "paired",
            len(pairs),
            "Jaccard",
            round(mean(overlap), 3) if pairs else None,
        )
        summaries = []
        for arm in arms:
            grids = [p[arm]["grid"] for p in pairs]
            words = [w["normalized"] for grid in grids for w in grid["words"]]
            print(
                arm,
                "solved",
                sum(r[arm]["grid"] is not None for r in runs),
                "seconds",
                round(mean(r[arm]["seconds"] for r in runs), 3),
                "unique/total",
                len(set(words)),
                len(words),
            )
            summaries.append([summarize(grid, levels) for grid in grids])
        if not pairs:
            continue
        base, candidate = summaries
        for key in base[0]:
            diff = [b[key] - a[key] for a, b in zip(base, candidate, strict=True)]
            print(
                key,
                *(round(mean(row[key] for row in group), 2) for group in summaries),
                "delta",
                round(mean(diff), 2),
                "SE",
                round(stdev(diff) / len(diff) ** 0.5, 2) if len(diff) > 1 else None,
            )


def run(args):
    data = verified_files(args.root / "baseline")["words.json"]
    config = dict(
        count=args.count,
        nodes=args.nodes,
        templates=args.templates,
        penalty=args.penalty,
        workers=args.workers,
        binary=sha256(BINARY.read_bytes()).hexdigest(),
        words=sha256(data).hexdigest(),
    )
    manifest = json.dumps(config, sort_keys=True)
    out = Path("build/grid-benchmark") / sha256(manifest.encode()).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    print(out, flush=True)
    (out / "config.json").write_text(manifest)
    words = out / "words.json"
    words.write_bytes(data)
    if words.with_suffix(".profile.json").exists():
        raise ValueError("Unexpected dictionary profile")

    def trial(pair):
        size, seed = pair
        dest = out / f"{size}-{seed}.json"
        if dest.exists():
            return
        runs = {}
        arms = ["base", "replay", "candidate"]
        for i in range(3):
            arm = arms[(seed + i) % 3]
            start = monotonic()
            result = subprocess.run(
                [
                    BINARY,
                    "--size",
                    str(size),
                    "--seed",
                    str(seed),
                    "--words",
                    words,
                    "--nodes-per-template",
                    str(args.nodes),
                    "--templates-per-step",
                    str(args.templates),
                    "--rarity-penalty",
                    str(args.penalty if arm == "candidate" else 0),
                ],
                env=dict(os.environ, RAYON_NUM_THREADS="1"),
                capture_output=True,
                text=True,
            )
            if result.returncode and not (
                result.returncode == 1
                and result.stderr.rstrip().endswith(
                    f"could not generate a valid filled grid for {size}x{size}"
                )
            ):
                result.check_returncode()
            runs[arm] = dict(
                seconds=monotonic() - start,
                grid=json.loads(result.stdout) if not result.returncode else None,
            )
        compare(*(runs[k]["grid"] for k in arms))
        dest.with_suffix(".tmp").write_text(json.dumps(runs))
        dest.with_suffix(".tmp").replace(dest)

    with ThreadPoolExecutor(args.workers) as pool:
        for i, _ in enumerate(
            pool.map(
                trial,
                ((size, seed) for seed in range(41, 41 + args.count) for size in SIZES),
            ),
            1,
        ):
            if i % 30 == 0:
                print(i, flush=True)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    for name, value in dict(
        count=100, nodes=300, templates=32, penalty=5, workers=6
    ).items():
        parser.add_argument("--" + name, type=int, default=value)
    args = parser.parse_args()
    if min(args.count, args.nodes, args.templates, args.penalty, args.workers) < 1:
        parser.error("positive integers required")
    report(run(args))

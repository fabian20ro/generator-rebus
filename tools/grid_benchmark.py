"""Paired offline trial. Run as python -m tools.grid_benchmark."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import mean, stdev
import subprocess
from time import monotonic

from rebus_generator.platform.io.loc6 import verified_files
from rebus_generator.domain.slot_extractor import duplicate_answer

from tools.loc6_report import metrics, crossing_counts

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


def repeat_costs(history, digest, first):
    config = json.loads((history / "config.json").read_bytes())
    if config["words"] != digest:
        raise ValueError("history dictionary mismatch")
    start = config.get("first", 41)
    if start + config["count"] > first:
        raise ValueError("history and evaluation seeds overlap")
    counts = Counter()
    solved = 0
    for seed in range(start, start + config["count"]):
        for size in SIZES:
            run = json.loads((history / f"{size}-{seed}.json").read_bytes())
            base = run["base"]["grid"]
            compare(base, run["replay"]["grid"], None)
            if base is not None:
                counts.update({w["normalized"] for w in base["words"]})
                solved += 1
    if not solved:
        raise ValueError("empty history")
    return {k: n * 10 // solved for k, n in counts.items() if n * 10 >= solved}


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


def paired_diversity(runs, costs):
    arms = ("base", "candidate")
    pairs = [r for r in runs if all(r[a]["grid"] is not None for a in arms)]
    result = {}
    uses = {}
    for arm in arms:
        grids = [r[arm]["grid"] for r in pairs]
        result[arm] = describe(grids)
        uses[arm] = [sum(w["normalized"] in costs for w in g["words"]) for g in grids]
        result[arm]["historical_uses"] = sum(uses[arm])
    diff = [b - a for a, b in zip(uses["base"], uses["candidate"], strict=True)]
    result["delta"] = mean(diff) if diff else None
    result["se"] = stdev(diff) / len(diff) ** 0.5 if len(diff) > 1 else None
    return result


def guarded_choice(base, candidate, levels):
    for grid in (base, candidate):
        if grid is not None and (
            duplicate := duplicate_answer(w["normalized"] for w in grid["words"])
        ):
            raise ValueError(f"duplicate grid answer: {duplicate}")
    if candidate is None:
        return base
    rare, total = crossing_counts(candidate, levels)
    if base is None:
        return candidate if rare == 0 else None
    before, edges = crossing_counts(base, levels)
    if rare > before or rare * edges > before * total:
        return base
    return candidate


def apply_guard(runs, levels):
    stats = dict(raw_solved=0, rejected=0, missing=0, changed=0, choices=[])
    for run in runs:
        base = run["base"]
        raw = run["candidate"]
        selected = guarded_choice(base["grid"], raw["grid"], levels)
        if selected is None:
            stats["choices"].append(None)
        elif selected is base["grid"]:
            stats["choices"].append("base")
        else:
            stats["choices"].append("candidate")
            stats["changed"] += (
                base["grid"] is None or selected["words"] != base["grid"]["words"]
            )
        if raw["grid"] is not None:
            stats["raw_solved"] += 1
            stats["rejected"] += selected is not raw["grid"]
        elif base["grid"] is not None:
            stats["missing"] += 1
        run["raw"] = raw
        run["candidate"] = dict(grid=selected, seconds=base["seconds"] + raw["seconds"])
    return stats


def report(out):
    levels = {
        row["normalized"]: row["rarity_level"]
        for row in json.loads((out / "words.json").read_bytes())
    }
    config = json.loads((out / "config.json").read_text())
    first = config.get("first", 41)
    diversity = {}
    if "repeat_digest" in config:
        data = (out / "costs.json").read_bytes()
        if sha256(data).hexdigest() != config["repeat_digest"]:
            raise ValueError("repeat cost digest mismatch")
        costs = json.loads(data)
    for size in SIZES:
        runs = [
            json.loads((out / f"{size}-{seed}.json").read_bytes())
            for seed in range(first, first + config["count"])
        ]
        arms = ("base", "candidate")
        if config.get("guarded_ties"):
            guard = apply_guard(runs, levels)
            print(size, {k: v for k, v in guard.items() if k != "choices"})
        if "repeat_digest" in config:
            diversity[size] = paired_diversity(runs, costs)
            if config.get("guarded_ties"):
                diversity[size]["guard"] = guard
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

    if diversity:
        (out / "diversity.json").write_text(
            json.dumps(diversity, sort_keys=True, indent=2)
        )


def solve(words, size, seed, args, penalty=0, costs=None):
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
            str(penalty),
            *(["--repeat-costs", costs] if costs is not None else []),
            *(
                ["--repeat-ties-only"]
                if costs is not None and args.guarded_ties
                else []
            ),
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
    return dict(
        seconds=monotonic() - start,
        grid=json.loads(result.stdout) if not result.returncode else None,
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
    first = 41
    if args.history:
        first = 441 if args.guarded_ties else 341
        if args.guarded_ties:
            config["guarded_ties"] = True
        costs = json.dumps(
            repeat_costs(args.history, config["words"], first), sort_keys=True
        )
        config.update(
            first=first, penalty=0, repeat_digest=sha256(costs.encode()).hexdigest()
        )
    manifest = json.dumps(config, sort_keys=True)
    out = Path("build/grid-benchmark") / sha256(manifest.encode()).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    print(out, flush=True)
    (out / "config.json").write_text(manifest)
    words = out / "words.json"
    words.write_bytes(data)
    cost_path = None
    if args.history:
        cost_path = out / "costs.json"
        cost_path.write_text(costs)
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
            runs[arm] = solve(
                words,
                size,
                seed,
                args,
                config["penalty"] if arm == "candidate" else 0,
                cost_path if arm == "candidate" else None,
            )
        compare(*(runs[k]["grid"] for k in arms))
        dest.with_suffix(".tmp").write_text(json.dumps(runs))
        dest.with_suffix(".tmp").replace(dest)

    with ThreadPoolExecutor(args.workers) as pool:
        for i, _ in enumerate(
            pool.map(
                trial,
                (
                    (size, seed)
                    for seed in range(first, first + args.count)
                    for size in SIZES
                ),
            ),
            1,
        ):
            if i % 30 == 0:
                print(i, flush=True)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--history",
        type=Path,
        help="Prior grid benchmark directory for the repetition trial",
    )
    mode.add_argument("--penalty", type=int, default=5)
    parser.add_argument(
        "--guarded-ties",
        action="store_true",
        help="Tie-only history costs and baseline crossing guard",
    )
    for name, value in dict(count=100, nodes=300, templates=32, workers=6).items():
        parser.add_argument("--" + name, type=int, default=value)
    args = parser.parse_args()
    if args.guarded_ties and not args.history:
        parser.error("--guarded-ties requires --history")
    if min(args.count, args.nodes, args.templates, args.penalty, args.workers) < 1:
        parser.error("positive integers required")
    report(run(args))

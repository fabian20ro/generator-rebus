"""Print aggregate metrics only. Run after loc6_benchmark.py."""

import argparse
import json
from functools import cache
from pathlib import Path
from statistics import mean, stdev

from rebus_generator.platform.io.dex_cache import parse_definitions_from_html
from rebus_generator.platform.io.loc6 import prepare_words

NAMES = ("migration", "baseline", "nemotron")


def crossing_counts(grid, levels):
    ranks = {row["slot_id"]: levels[row["normalized"]] for row in grid["words"]}
    edges = [
        (s["id"], e["other_slot_id"])
        for s in grid["slots"]
        for e in s["intersections"]
        if s["id"] < e["other_slot_id"]
    ]
    return sum(ranks[a] >= 4 and ranks[b] >= 4 for a, b in edges), len(edges)


def metrics(grid, levels):
    ranks = {row["slot_id"]: levels[row["normalized"]] for row in grid["words"]}
    rare, total = crossing_counts(grid, levels)
    return (
        mean(r == 4 for r in ranks.values()),
        mean(r == 5 for r in ranks.values()),
        rare / total,
    )


def trial(group, paired, levels, penalty):
    changes = []
    for i in range(0, len(paired) - 1, 2):
        grids = [group[k]["grid"] for k in paired[i : i + 2]]

        def rank(grid, weight):
            return (
                -grid["stats"]["chosen_black_count"],
                grid["quality"]["score"] - weight * metrics(grid, levels)[2],
            )

        before, after = [max(grids, key=lambda g: rank(g, w)) for w in (0, penalty)]
        changes.append(
            (
                100 * (metrics(after, levels)[2] - metrics(before, levels)[2]),
                after["quality"]["score"] - before["quality"]["score"],
            )
        )
    if changes:
        print(
            "trial pairs, switched, delta pp, delta score",
            len(changes),
            sum(x != 0 for x, y in changes),
            [round(mean(v), 2) for v in zip(*changes)],
        )


def report(root, runs, dex, penalty):
    tables = {}
    for name in NAMES:
        path = root / name / "words.json"
        if path.read_bytes() != (runs / name / "words.json").read_bytes():
            raise ValueError("Wrong run inputs")
        tables[name] = {
            r["normalized"]: r for r in json.loads(prepare_words(path).read_bytes())
        }
    base = tables["baseline"]
    levels = {
        n: {k: r["rarity_level"] for k, r in rows.items()} for n, rows in tables.items()
    }
    disputed = {
        k for k in base if abs(levels["baseline"][k] - levels["nemotron"][k]) >= 2
    }

    @cache
    def support(w):
        path = dex / f"{w}.json"
        if not path.exists():
            return False
        d = json.loads(path.read_bytes())
        return bool(
            d.get("word") == w
            and d.get("original") == base[w]["original"]
            and d.get("status") == "ok"
            and parse_definitions_from_html(d.get("html") or "")
        )

    for size in (7, 9, 11):
        data = {
            n: {
                p.stem: json.loads(p.read_bytes())
                for p in sorted((runs / n).glob(f"{size}-*.json"))
            }
            for n in NAMES
        }
        paired = sorted(
            set.intersection(
                *[{k for k, d in group.items() if d["grid"]} for group in data.values()]
            )
        )
        print(size, "paired", len(paired))
        trial(data["baseline"], paired, levels["baseline"], penalty)
        if not paired:
            print("No paired solves", {n: len(group) for n, group in data.items()})
            continue

        def answers(n, k):
            return {r["normalized"] for r in data[n][k]["grid"]["words"]}

        for n, group in data.items():
            words = [w for k in paired for w in answers(n, k)]
            overlap = mean(
                len(answers(n, k) & answers("baseline", k))
                / len(answers(n, k) | answers("baseline", k))
                for k in paired
            )
            print(
                n,
                "solved,total,seconds,tokens,unique,length,added,disputed,unique disputed,dex,J",
                sum(bool(d["grid"]) for d in group.values()),
                len(group),
                round(sum(d["seconds"] for d in group.values()), 2),
                len(words),
                len(set(words)),
                round(mean(map(len, words)), 2),
                sum(bool(base[w]["added_ids"]) for w in words),
                sum(w in disputed for w in words),
                len(set(words) & disputed),
                sum(map(support, words)),
                round(overlap, 3),
            )
        for ref in NAMES:
            scores = {
                n: [metrics(data[n][k]["grid"], levels[ref]) for k in paired]
                for n in NAMES
            }
            for n in NAMES:
                values = list(zip(*scores[n]))
                delta = [
                    [100 * (a - b) for a, b in zip(v, bv)]
                    for v, bv in zip(values, zip(*scores["baseline"]))
                ]
                print(
                    ref,
                    n,
                    [round(mean(v) * 100, 2) for v in values],
                    [
                        (
                            round(mean(d), 2),
                            round(1.96 * stdev(d) / len(d) ** 0.5, 2)
                            if len(d) > 1
                            else None,
                        )
                        for d in delta
                    ],
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("runs", type=Path)
    parser.add_argument("dex", type=Path)
    parser.add_argument("--penalty", type=float, default=100)
    args = parser.parse_args()
    report(args.root, args.runs, args.dex, args.penalty)

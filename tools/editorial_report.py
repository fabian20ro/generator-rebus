"""Join anonymous feedback counters with a frozen editorial snapshot, offline."""

import argparse
import json
from collections import defaultdict, Counter
from pathlib import Path

from rebus_generator.platform.io.loc6 import prepare_words

from tools.lexical_audit import dex_support


def lexical(clue, inventory, dex):
    normalized = clue["word_normalized"]
    item = inventory.get(normalized)
    if (
        not item
        or item["original"].casefold() != clue["word_original"].casefold()
        or item["word_type"] != clue["word_type"]
    ):
        return dict(rarity=None, dex="unmatched", glosses=None)
    path = dex / f"{normalized}.json"
    entry = json.loads(path.read_bytes()) if path.exists() else None
    status, count = dex_support(
        entry, normalized, item["original"], item["word_type"], item["gender"]
    )
    return dict(rarity=item["rarity_level"], dex=status, glosses=count)


COUNTS = (
    "votes",
    "easy",
    "medium",
    "hard",
    "unclear",
    "incorrect",
    "typo",
    "observed",
    "withReveal",
)


def indexed(rows):
    result = {}
    for row in rows:
        key = (row["puzzleId"], row["revision"], row["clueId"])
        if key in result or not all(isinstance(v, str) and v for v in key):
            raise ValueError("Invalid or duplicate feedback target")
        result[key] = row
    return result


def metrics(row):
    counts = {name: row[name] for name in COUNTS}
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("Invalid count")
    rated = row["easy"] + row["medium"] + row["hard"]
    issues = row["unclear"] + row["incorrect"] + row["typo"]
    if not (
        0 < row["votes"] <= rated + issues
        and max(rated, issues) <= row["votes"]
        and row["withReveal"] <= row["observed"] <= row["votes"]
    ):
        raise ValueError("Inconsistent counts")
    return dict(
        counts,
        rated=rated,
        hardRate=row["hard"] / rated if rated else None,
        revealRate=row["withReveal"] / row["observed"] if row["observed"] else None,
    )


def group(rows, field):
    totals = defaultdict(Counter)
    for row in rows:
        counts = totals[row[field]]
        counts.update({k: row[k] for k in COUNTS})
        counts["targets"] += 1
    return [
        dict(value=v, targets=c["targets"], **metrics(c)) for v, c in totals.items()
    ]


def report(votes, clues, inventory, dex):
    index = indexed(clues)
    rows = []
    unmatched_targets = unmatched_votes = 0
    for key, vote in sorted(indexed(votes).items()):
        counts = metrics(vote)
        if key not in index:
            unmatched_targets += 1
            unmatched_votes += counts["votes"]
            continue
        clue = index[key]
        rows.append({**clue, **counts, **lexical(clue, inventory, dex)})
    rows.sort(key=lambda r: (-r["incorrect"], -r["unclear"], -r["typo"]))
    groups = {
        k: group(rows, k)
        for k in ("rarity", "dex", "verified", "semantic_score", "rebus_score")
    }
    return dict(
        rows=rows,
        groups=groups,
        unmatched_targets=unmatched_targets,
        unmatched_votes=unmatched_votes,
    )


def load_votes(path):
    match json.loads(path.read_bytes()):
        case [{"success": True, "results": list(rows)}]:
            return rows
        case _:
            raise ValueError("Expected one successful Wrangler JSON result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("feedback", "snapshot", "handoff", "dex"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    votes = load_votes(args.feedback)
    clues = json.loads(args.snapshot.read_bytes())
    if not isinstance(clues, list):
        parser.error("Expected a clue array")
    if not args.dex.is_dir() or not (args.handoff / "SHA256SUMS").is_file():
        parser.error("Missing DEX cache or LOC manifest")
    path = prepare_words(args.handoff / "nemotron" / "words.json")
    inventory = {item["normalized"]: item for item in json.loads(path.read_bytes())}
    print(
        json.dumps(
            report(votes, clues, inventory, args.dex), ensure_ascii=False, indent=2
        )
    )


if __name__ == "__main__":
    main()

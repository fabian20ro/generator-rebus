"""Blind human annotation and held-out calibration for the Decision pilot."""

import argparse
import csv
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import mean

import httpx

from tools.clue_pilot import DECISION, judge, with_context

FIELDS = ("normalized", "original", "word_type", "gender", "dex_text", "definition")
AXES = ("meaning", "style")


def blind(row):
    case = {k: row[k] for k in FIELDS}
    return dict(
        id=sha256(json.dumps(case, sort_keys=True).encode()).hexdigest()[:16], **case
    )


def export(rows, path):
    cases = sorted(map(blind, rows), key=lambda r: r["id"])
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("id", *FIELDS, *AXES))
        writer.writeheader()
        writer.writerows(cases)


def read_labels(path, rows):
    expected = {blind(r)["id"] for r in rows}
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["id", *FIELDS, *AXES]:
            raise ValueError("unexpected CSV header")
        for row in reader:
            key = row["id"]
            if (
                None in row
                or key in labels
                or key not in expected
                or key != blind(row)["id"]
            ):
                raise ValueError(
                    f"line {reader.line_num}: duplicate, unknown or edited case"
                )
            if any(row[k] not in ("0", "1", "2", "3", "4") for k in AXES):
                raise ValueError(
                    f"line {reader.line_num}: both ratings required (0..4)"
                )
            labels[key] = {k: int(row[k]) for k in AXES}
    if not expected or expected != labels.keys():
        raise ValueError("incomplete review")
    return labels


def report(rows, labels, predictions):
    result = _metrics(rows, labels, predictions)
    subsets = defaultdict(list)
    for row in rows:
        if "source" in row:
            subsets[row["source"]].append(row)
    result["sources"] = {}
    for source, subset in subsets.items():
        result["sources"][source] = (
            _metrics(subset, labels, predictions)
            if len({r["normalized"] for r in subset}) > 1
            else dict(words=1, definitions=len(subset))
        )
    return result


def _metrics(rows, labels, predictions):
    groups = defaultdict(list)
    for row in rows:
        groups[row["normalized"]].append(blind(row)["id"])
    if len(groups) < 2:
        raise ValueError("need at least two words")
    result = dict(words=len(groups), definitions=len(rows))
    for axis in AXES:
        errors = [
            [predictions[k][axis] - labels[k][axis] for k in keys]
            for keys in groups.values()
        ]
        total = sum(map(mean, errors))
        held = []
        for keys, residuals in zip(groups.values(), errors, strict=True):
            offset = (mean(residuals) - total) / (len(groups) - 1)
            held.append(
                mean(
                    abs(min(4, max(0, predictions[k][axis] + offset)) - labels[k][axis])
                    for k in keys
                )
            )
        result[axis] = dict(
            offset=-total / len(groups),
            raw_mae=mean(mean(map(abs, e)) for e in errors),
            held_out_mae=mean(held),
        )
    return result


def prepare(pilot, archive, evidence, cache):
    rows = [
        dict(blind(dict(item["case"], definition=c["definition"])), source="muse")
        for item in pilot["batch"]
        for c in item["clues"]
        if "scores" in c
    ]
    eligible = []
    for candidate in archive["candidates"]:
        row = evidence.get(candidate["word"], {})
        if (
            row.get("dex") == "compatible"
            and row["morphology"] == "attested"
            and row["context"]["usable"]
        ):
            eligible.append(dict(row, definition=candidate["definition"]))
    rows.extend(dict(blind(r), source="archive") for r in with_context(eligible, cache))
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate corpus")
    return rows


def read_predictions(path, rows):
    scores = {}
    for line in path.read_text().splitlines():
        p = json.loads(line)
        if (
            p["id"] in scores
            or p["model"] != DECISION
            or any(type(p[k]) not in (int, float) or not 0 <= p[k] <= 4 for k in AXES)
        ):
            raise ValueError("invalid Decision prediction")
        scores[p["id"]] = p
    if scores.keys() != {r["id"] for r in rows}:
        raise ValueError("different prediction corpus")
    return scores


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("export", "predict", "report"):
        cmd = commands.add_parser(name)
        cmd.add_argument("out", type=Path)
        if name == "export":
            for arg in ("pilot", "archive", "evidence", "cache"):
                cmd.add_argument(arg, type=Path)
    args = parser.parse_args(argv)
    manifest = args.out / "cases.json"
    sheet = args.out / "definitions.csv"
    predictions = args.out / "predictions.jsonl"
    if args.action == "export":
        rows = prepare(
            json.loads(args.pilot.read_bytes()),
            json.loads(args.archive.read_bytes()),
            json.loads(args.evidence.read_bytes()),
            args.cache,
        )
        args.out.mkdir(parents=True, exist_ok=False)
        export(rows, sheet)
        manifest.write_text(json.dumps(rows, ensure_ascii=False))
        return
    rows = json.loads(manifest.read_bytes())
    if (
        not rows
        or any(blind(r)["id"] != r["id"] for r in rows)
        or len({r["id"] for r in rows}) != len(rows)
    ):
        raise ValueError("invalid case manifest")
    if args.action == "predict":
        with (
            httpx.Client(
                base_url="http://127.0.0.1:1234", trust_env=False, timeout=240
            ) as client,
            predictions.open("x") as dest,
        ):
            for row in sorted(rows, key=lambda r: r["id"]):
                scores = judge(client, row, row["definition"])
                print(
                    json.dumps(dict(id=row["id"], model=DECISION, **scores)),
                    file=dest,
                    flush=True,
                )
        return
    labels = read_labels(sheet, rows)
    result = report(rows, labels, read_predictions(predictions, rows))
    (args.out / "report.json").write_text(json.dumps(result, indent=2))
    print(result)


if __name__ == "__main__":
    main()

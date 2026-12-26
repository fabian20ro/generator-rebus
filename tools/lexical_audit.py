"""Offline LOC evidence and grid exposure. No service clients."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import unescape
import io
import json
from pathlib import Path
import re

from rebus_generator.platform.io.dex_cache import parse_definitions_from_html
from rebus_generator.platform.io.loc6 import prepare_words, verified_files
from rebus_generator.domain.diacritics import normalize
from tools.grid_benchmark import compare, SIZES


def dex_support(entry, key, word, pos, gender):
    if not entry:
        return "missing", 0
    if entry["word"] != key or (entry["original"] or "").casefold() != word.casefold():
        return "cache_collision", 0
    return _tree_support(entry, word, pos, gender)


def collision_review(entry, key, word, pos, gender):
    if entry["word"] != key:
        return "wrong_key"
    status, _ = _tree_support(entry, word, pos, gender)
    return "exact_tree" if status == "compatible" else status


def _tree_support(entry, word, pos, gender):
    if entry["status"] != "ok":
        return "unavailable", 0
    expected = {
        "V": "verb",
        "A": "adjectiv",
        "N": {
            "F": "substantiv feminin",
            "M": "substantiv masculin",
            "N": "substantiv neutru",
        }.get(gender),
    }[pos]
    definitions = set()
    status = "unverified"
    # Accept only the cached dexonline tree layout. Raw dictionary blocks
    # elsewhere on the page do not establish which lemma owns a definition.
    for section in (entry["html"] or "").split('<h3 class="tree-heading">')[1:]:
        heading, sep, body = section.partition("</h3>")
        name, marker, label = heading.partition('<span class="tree-pos-info">')
        if not sep or not marker:
            continue
        name = re.split(r'<span class="tree-inflected-form">|<sup', name)[0]
        if unescape(re.sub("<[^>]+>", "", name)).strip() != word:
            continue
        if not expected or label.partition("</span>")[0].strip() != expected:
            if status == "unverified":
                status = "incompatible_heading"
            continue
        status = "no_definition"
        body = re.split(r"<h[1-6]\b", body, maxsplit=1, flags=re.I)[0]
        for fragment in re.findall(
            r'<span class="tree-def html">.*?</span>', body, re.S
        ):
            definitions.update(parse_definitions_from_html(fragment))
    return ("compatible", len(definitions)) if definitions else (status, 0)


def morphology(source, evidence):
    groups = defaultdict(list)
    seen = set()
    for item in evidence:
        if item["id"] in seen:
            raise ValueError("duplicate morphology ID")
        seen.add(item["id"])
        key = item["word"], item["pos"], item["gender"]
        if item["pos"] == "V":
            verdict = "indicative_only"
        else:
            slots = [p["slots"][0] for p in item["paradigms"]]
            if any(s["value"] != item["word"] for s in slots):
                raise ValueError("invalid base form")
            statuses = {s["status"] for s in slots}
            verdict = "unknown"
            if statuses == {"attested"}:
                verdict = "attested"
            elif statuses and statuses <= {
                "mismatch",
                "multiple_unmatched",
                "forbidden",
            }:
                verdict = "contradicted"
        groups[key].append(verdict)
    if Counter(tuple(row[1:4]) for row in source) != {
        key: len(v) for key, v in groups.items()
    }:
        raise ValueError("morphology inventory mismatch")
    result = {}
    for row in source:
        values = groups[tuple(row[1:4])]
        result[row[0]] = values[0] if len(values) == 1 else "ambiguous"
    return result


def distribution(rows):
    return {
        field: dict(Counter(row[field] for row in rows))
        for field in ("morphology", "dex", "rarity_level", "added")
    }


def exposure(inventory, grids):
    uses = Counter()
    appearances = Counter()
    by_length = Counter()
    answers = []
    totals = Counter(
        solved=0, crossings=0, unsupported_crossings=0, short=0, short_unsupported=0
    )
    for grid in grids:
        totals["attempts"] += 1
        if grid is None:
            continue
        totals["solved"] += 1
        slots = {}
        for answer in grid["words"]:
            key = answer["normalized"]
            row = inventory.get(key)
            if not row or answer["original"] != row["original"]:
                raise ValueError("answer identity mismatch")
            slots[answer["slot_id"]] = key
            uses[key] += 1
            by_length[len(key)] += 1
            answers.append(row)
            if len(key) <= 3:
                totals["short"] += 1
                totals["short_unsupported"] += row["dex"] != "compatible"
        if (
            not slots
            or len(slots) != len(grid["words"])
            or set(slots) != {s["id"] for s in grid["slots"]}
        ):
            raise ValueError("invalid grid slots")
        appearances.update(set(slots.values()))
        for slot in grid["slots"]:
            for edge in slot["intersections"]:
                i, j = slot["id"], edge["other_slot_id"]
                if i < j:
                    totals["crossings"] += 1
                    totals["unsupported_crossings"] += all(
                        inventory[slots[x]]["dex"] != "compatible" for x in (i, j)
                    )
    sizes = Counter(map(len, inventory))
    for key, row in inventory.items():
        expected = by_length[len(key)] / sizes[len(key)]
        row.update(uses=uses[key], grids=appearances[key], uniform_expected=expected)
    return dict(
        **totals,
        answers=len(answers),
        distinct=len(uses),
        repeated_keys=sum(n > 1 for n in appearances.values()),
        max_grids=max(appearances.values(), default=0),
        distribution=distribution(answers),
    )


def audit(folder, morph, dex, runs):
    files = verified_files(folder)
    config = json.loads((runs / "config.json").read_bytes())
    if (
        sha256(files["words.json"]).hexdigest() != config["words"]
        or config["count"] < 1
    ):
        raise ValueError("benchmark dictionary or count mismatch")
    if not dex.is_dir():
        raise ValueError("missing DEX cache")
    rows = json.loads(prepare_words(folder / "words.json").read_bytes())
    source = list(csv.reader(io.StringIO(files["source.csv"].decode())))[1:]
    with morph.open() as stream:
        verdicts = morphology(source, map(json.loads, stream))
    conflicts = json.loads(files["conflicts.json"])
    excluded = defaultdict(list)
    for ident, word, pos, gender, level, added in source:
        key = normalize(word)
        if key in conflicts:
            excluded[key].append(
                dict(
                    id=ident,
                    word=word,
                    pos=pos,
                    gender=gender,
                    level=level,
                    added=added,
                    morphology=verdicts[ident],
                )
            )
    if excluded.keys() != conflicts.keys():
        raise ValueError("conflict inventory mismatch")
    axes = Counter()
    for key, variants in excluded.items():
        if sorted(
            [v[f] for f in ("id", "word", "pos", "gender", "level")] for v in variants
        ) != sorted(r[:5] for r in conflicts[key]):
            raise ValueError("conflict identity mismatch")
        axes.update(
            field
            for field in ("word", "pos", "gender", "level")
            if len({v[field] for v in variants}) > 1
        )
    cache_hash = sha256()
    inventory = {}
    for row in sorted(rows, key=lambda r: r["normalized"]):
        key = row["normalized"]
        path = dex / f"{key}.json"
        data = path.read_bytes() if path.exists() else None
        if data is not None:
            cache_hash.update(sha256(data).digest())
        lookup = (
            json.loads(data) if data is not None else None,
            key,
            row["original"],
            row["word_type"],
            row["gender"],
        )
        status, count = dex_support(*lookup)
        if status == "cache_collision":
            row["collision_review"] = collision_review(*lookup)
        row.update(
            dex=status,
            definitions=count,
            morphology=verdicts[str(row["loc_ids"][0])]
            if len(row["loc_ids"]) == 1
            else "ambiguous",
            added=bool(row["added_ids"]),
        )
        inventory[key] = row

    def grids(size):
        first = config.get("first", 41)
        for seed in range(first, first + config["count"]):
            trial = json.loads((runs / f"{size}-{seed}.json").read_bytes())
            base = trial["base"]["grid"]
            compare(base, trial["replay"]["grid"], trial["candidate"]["grid"])
            yield base

    samples = {size: list(grids(size)) for size in SIZES}
    by_size = {size: exposure(inventory, group) for size, group in samples.items()}
    overall = exposure(
        inventory, (grid for group in samples.values() for grid in group)
    )
    collisions = [r for r in rows if "collision_review" in r]
    uses = Counter()
    for row in collisions:
        if row["uses"]:
            uses[row["collision_review"]] += row["uses"]
    summary = dict(
        collision_keys=dict(Counter(r["collision_review"] for r in collisions)),
        selected_collision_keys=dict(
            Counter(r["collision_review"] for r in collisions if r["uses"])
        ),
        collision_uses=dict(uses),
        config={
            k: config[k]
            for k in (
                "words",
                "binary",
                "count",
                "nodes",
                "templates",
                "workers",
                "first",
            )
            if k in config
        },
        conflict_axes=dict(axes),
        hashes={
            **{name: sha256(data).hexdigest() for name, data in files.items()},
            "morph": sha256(morph.read_bytes()).hexdigest(),
            "dex": cache_hash.hexdigest(),
        },
        active=len(source),
        eligible=len(inventory),
        conflicts=len(conflicts),
        conflict_ids=sum(map(len, excluded.values())),
        inventory=distribution(rows),
        multiple_definitions=sum(r["definitions"] > 1 for r in rows),
        by_size=by_size,
        overall=overall,
    )
    inventory.update({k: dict(conflict=True, variants=v) for k, v in excluded.items()})
    return summary, inventory


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("folder", "morph", "dex", "runs"):
        parser.add_argument(arg, type=Path)
    summary, private = audit(**vars(parser.parse_args()))
    out = Path("build/lexical-audit")
    out.mkdir(parents=True, exist_ok=True)
    (out / "evidence.json").write_text(
        json.dumps(private, ensure_ascii=False, sort_keys=True)
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))
    print(out / "summary.json")

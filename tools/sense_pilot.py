"""Paired, single-gloss Muse generation and claim-level Decision review."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from statistics import mean

import httpx

from tools.clue_pilot import DECISION, MUSE, cases, generate_one, judge, rejection
from tools.factual_audit import CONTROLS, QUESTIONS
from tools.factual_audit import summarize as summarize_controls

INSTRUCTION = """
Construiește o perifrază scurtă și firească dintr-un singur sens al glosei.
Verifică în gând fiecare detaliu: trebuie să rezulte din glosă. Elimină
atributele presupuse, chiar dacă sunt plauzibile. Păstrează trăsătura
distinctivă și acordul gramatical. Răspunde doar cu definiția sau [NECLAR]."""


def require_only(client, expected):
    models = client.get("/api/v1/models").raise_for_status().json()["models"]
    loaded = [m["key"] for m in models for _ in m["loaded_instances"]]
    if loaded != [expected]:
        raise ValueError(f"Expected only {expected}; found {loaded}")


def generate(client, row):
    gloss = min(row["dex_text"].splitlines(), key=lambda s: (-len(s), s))
    case = dict(row, dex_text=gloss)
    pair = {"case": case}
    for name, extra in (("current", ""), ("grounded", INSTRUCTION)):
        require_only(client, MUSE)
        clue = generate_one(client, case, True, extra=extra)
        clue["rejected"] = rejection(case["normalized"], clue)
        pair[name] = clue
    return pair


def validate_parts(clue, parts):
    if (
        not isinstance(parts, list)
        or not parts
        or any(
            not isinstance(p, str) or not p.strip() or "[" in p or "]" in p
            for p in parts
        )
        or " ".join(parts) != clue["definition"]
    ):
        raise ValueError("Parts must reproduce the complete definition")


CLAIMS = {
    "support": dict(
        QUESTIONS["support"],
        instructions="Doar afirmația dintre [ ]: rezultă integral din glosă, în contextul definiției? Nu completa din memorie.",
    ),
    "contradiction": dict(
        QUESTIONS["contradiction"],
        instructions="Doar afirmația dintre [ ]: contrazice explicit glosa? Absența unui detaliu nu este contradicție.",
    ),
}


def shared_trigrams(gloss, definition):
    def trigrams(text):
        words = re.findall(r"\w+", text.casefold())
        return set(zip(words, words[1:], words[2:]))

    return len(trigrams(gloss) & trigrams(definition))


def score(client, case, parts):
    scores = []
    for i, part in enumerate(parts):
        text = " ".join([*parts[:i], f"[{part}]", *parts[i + 1 :]])
        require_only(client, DECISION)
        scores.append(judge(client, case, text, questions=CLAIMS))
    require_only(client, DECISION)
    whole = judge(client, case, " ".join(parts))
    return dict(
        **whole,
        shared_trigrams=shared_trigrams(case["dex_text"], " ".join(parts)),
        parts=parts,
        scores=scores,
        support=min(s["support"] for s in scores),
        contradiction=max(s["contradiction"] for s in scores),
    )


ARMS = ("current", "grounded")


def summarize(results):
    complete = [p for p in results if all(p[a] for a in ARMS)]
    return dict(
        attempts=len(results),
        valid={a: sum(p[a] is not None for p in results) for a in ARMS},
        pairs=len(complete),
        delta={
            axis: mean(p["grounded"][axis] - p["current"][axis] for p in complete)
            for axis in (*CLAIMS, "meaning", "style")
        }
        if complete
        else None,
    )


def digest(data):
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def eligible(batch):
    for pair in batch:
        case = pair["case"]
        for arm in ARMS:
            clue = pair[arm]
            if not rejection(case["normalized"], clue):
                yield digest([case, clue["definition"]]), case, clue


def sheet(batch):
    return dict(sorted((key, [clue["definition"]]) for key, _, clue in eligible(batch)))


def controls(client):
    results = []
    for (word, gender, gloss, good, bad, extra), targets in zip(
        CONTROLS,
        [
            ("12", "11", "începută obligatoriu în martie."),
            ("rotundă", "pătrată", "din argint"),
            ("stă pe loc.", "curge repede.", "la munte."),
        ],
        strict=True,
    ):
        case = dict(original=word, word_type="N", gender=gender, dex_text=gloss)
        triple = []
        for text, part in zip((good, bad, extra), targets, strict=True):
            require_only(client, DECISION)
            triple.append(
                judge(client, case, text.replace(part, f"[{part}]"), questions=CLAIMS)
            )
        results.append(triple)
    return results


def evaluate(client, batch, annotations):
    if annotations.keys() != sheet(batch).keys():
        raise ValueError("Mismatched annotation sheet")
    for key, _, clue in eligible(batch):
        validate_parts(clue, annotations[key])
    checks = controls(client)
    scores = {}
    for key, case, _ in eligible(batch):
        if key not in scores:
            scores[key] = score(client, case, annotations[key])
    results = []
    for pair in batch:
        row = dict.fromkeys(ARMS)
        for arm in ARMS:
            clue = pair[arm]
            if not rejection(pair["case"]["normalized"], clue):
                row[arm] = scores[digest([pair["case"], clue["definition"]])]
        results.append(row)
    return dict(
        input_sha256=digest([batch, annotations]),
        generator=MUSE,
        judge=DECISION,
        controls=checks,
        control_passes=summarize_controls([], checks)["control_passes"],
        results=results,
        summary=summarize(results),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    commands = parser.add_subparsers(dest="stage", required=True)
    generation = commands.add_parser("generate")
    generation.add_argument("evidence", type=Path)
    generation.add_argument("cache", type=Path)
    commands.add_parser("sheet")
    commands.add_parser("judge")
    args = parser.parse_args()
    with httpx.Client(
        base_url="http://127.0.0.1:1234", trust_env=False, timeout=240
    ) as client:
        if args.stage != "generate":
            batch = [
                json.loads((args.out / f"{i}.json").read_bytes()) for i in range(6)
            ]
            if len({p["case"]["normalized"] for p in batch}) != len(batch):
                raise ValueError("duplicate word in batch")
            path = args.out / "parts.json"
            if args.stage == "sheet":
                with path.open("x") as stream:
                    json.dump(sheet(batch), stream, ensure_ascii=False, indent=2)
            else:
                output = args.out / "report.json"
                if output.exists():
                    raise FileExistsError(output)
                report = evaluate(client, batch, json.loads(path.read_bytes()))
                with output.open("x") as stream:
                    json.dump(report, stream, ensure_ascii=False, indent=2)
                print(report["control_passes"], report["summary"])
            return
        rows = cases(args.evidence, args.cache)
        args.out.mkdir(parents=True, exist_ok=False)
        for i, row in enumerate(rows):
            pair = generate(client, row)
            (args.out / f"{i}.json").write_text(json.dumps(pair, ensure_ascii=False))
            print(i, flush=True)


if __name__ == "__main__":
    main()

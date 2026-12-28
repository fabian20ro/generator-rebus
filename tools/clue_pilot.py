"""Offline-data, loopback-only paired clue quality pilot."""

import argparse
import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from statistics import mean

import httpx
from rebus_generator.domain.guards.definition_guards import (
    has_prompt_residue,
    usable_loc_gloss,
    validate_definition_text,
)
from rebus_generator.platform.io.dex_cache import identity_definitions
from rebus_generator.platform.llm.llm_text import clean_llm_text_response
from rebus_generator.platform.llm.prompt_builders import _build_generate_prompt
from rebus_generator.prompts.loader import load_system_prompt

MUSE = "meta/muse-glimmer-1.5"
DECISION = "nvidia-nemotron-3.5-decision-8b"


def generate(client: httpx.Client, case):
    rows = []
    key = case["normalized"]
    for context in (False, True):
        prompt = _build_generate_prompt(
            case["original"],
            key,
            len(key),
            word_type=case["word_type"],
            loc6_gender=case["gender"],
            dex_definitions=case["dex_text"] if context else "",
            model_id=MUSE,
        )
        payload = dict(
            model=MUSE,
            temperature=0.4,
            seed=81,
            reasoning_effort="low",
            max_tokens=1024,
            messages=[
                dict(
                    role="system",
                    content=load_system_prompt("definition", model_id=MUSE),
                ),
                dict(role="user", content=prompt),
            ],
        )
        data = (
            client.post("/v1/chat/completions", json=payload).raise_for_status().json()
        )
        if data["model"] != MUSE:
            raise ValueError("unexpected generator")
        choice = data["choices"][0]
        rows.append(
            dict(
                context=context,
                finish=choice["finish_reason"],
                definition=clean_llm_text_response(choice["message"]["content"]),
            )
        )
    return rows


def sample(evidence):
    selected = {}
    for key in sorted(evidence, key=lambda k: sha256(k.encode()).digest()):
        row = evidence[key]
        if (
            row.get("uses")
            and row["morphology"] == "attested"
            and row["dex"] == "compatible"
            and row["context"]["usable"]
            and row["word_type"] in ("N", "A")
            and row["rarity_level"] in (2, 3, 4)
        ):
            selected.setdefault((row["word_type"], row["rarity_level"]), row)
    return list(selected.values())


def cases(evidence, cache):
    rows = sample(json.loads(evidence.read_bytes()))
    if len(rows) != 6:
        raise ValueError("incomplete sample")
    return with_context(rows, cache)


def with_context(rows, cache):
    for row in rows:
        key = row["normalized"]
        word = row["original"]
        entry = json.loads((cache / f"{key}.json").read_bytes())
        status, definitions = identity_definitions(
            entry["html"], word, row["word_type"], row["gender"]
        )
        glosses = [d for d in definitions if usable_loc_gloss(key, d)]
        if (
            entry["word"] != key
            or entry["original"].casefold() != word.casefold()
            or entry["status"] != "ok"
            or status != "compatible"
            or not glosses
        ):
            raise ValueError("DEX evidence changed")
        row["dex_text"] = "\n".join("- " + d for d in glosses)
        if len(row["dex_text"]) > 800:
            raise ValueError("oversized DEX context")
    return rows


QUESTIONS = {
    "meaning": dict(
        type="score",
        instructions="Cât de precis indică definiția un sens atestat de glosă, cu partea de vorbire și genul cerute?",
        criteria=[
            "Greșită sau alt sens",
            "Legătură vagă",
            "Parțial corectă",
            "Corectă dar largă",
            "Precisă și corectă",
        ],
    ),
    "style": dict(
        type="score",
        instructions="Evaluează doar naturalețea și concizia formulării românești pentru rebus, independent de sens.",
        criteria=[
            "Ininteligibilă",
            "Greșeli grave",
            "Stângace",
            "Firească",
            "Firească și concisă",
        ],
    ),
}


def judge(client, case, definition, *, questions=QUESTIONS):
    prompt = json.dumps(
        dict(
            word=case["original"],
            pos=case["word_type"],
            gender=case["gender"],
            gloss=case["dex_text"],
            definition=definition,
        ),
        ensure_ascii=False,
    )
    payload = dict(model=DECISION, state=dict(prompt=prompt), questions=questions)
    data = client.post("/v1/systemone", json=payload).raise_for_status().json()
    if data["model"] != DECISION:
        raise ValueError("unexpected judge")
    scores = {}
    for name, q in questions.items():
        answer = data["answers"][name]
        legend = dict(zip("01234", q["criteria"], strict=True))
        probs = answer["probabilities"]
        if (
            answer["type"] != "score"
            or answer["legend"] != legend
            or probs.keys() != legend.keys()
            or any(
                type(p) not in (int, float) or not 0 <= p <= 1 for p in probs.values()
            )
            or abs(sum(probs.values()) - 1) > 1e-6
        ):
            raise ValueError("invalid score")
        scores[name] = sum(int(k) * p for k, p in probs.items())
    return scores


OUT = Path("build/clue-pilot")


def rejection(key, clue):
    text = clue["definition"]
    if clue["finish"] != "stop":
        return "unfinished"
    if (
        not text
        or "[NECLAR]" in text.upper()
        or has_prompt_residue(text)
        or len(text) > 200
    ):
        return "abstention or invalid format"
    return validate_definition_text(key, text)


def summarize(pairs):
    complete = [
        (a["scores"], b["scores"]) for a, b in pairs if "scores" in a and "scores" in b
    ]
    return dict(
        attempts=len(pairs),
        valid=[sum("scores" in p[i] for p in pairs) for i in range(2)],
        pairs=len(complete),
        paired_means={
            k: [mean(p[i][k] for p in complete) for i in range(2)] for k in QUESTIONS
        }
        if complete
        else None,
        delta={k: mean(b[k] - a[k] for a, b in complete) for k in QUESTIONS}
        if complete
        else None,
    )


CONTROLS = [
    (
        "casă",
        "N",
        "F",
        "Clădire destinată locuirii.",
        "Locuință pentru oameni.",
        "A anula o hotărâre.",
        "Locuință oameni pentru.",
    ),
    (
        "rapid",
        "A",
        "",
        "Iute, repezit.",
        "Care se mișcă repede.",
        "Care se mișcă lent.",
        "Mișcă repede care se.",
    ),
    (
        "măr",
        "N",
        "N",
        "Fruct cu coajă netedă și semințe.",
        "Fruct al unui pom.",
        "Pasăre de pradă.",
        "Fruct pom unui al.",
    ),
]


def control_wins(controls):
    return dict(
        meaning=sum(g["meaning"] > b["meaning"] for g, b, _ in controls),
        style=sum(g["style"] > s["style"] for g, _, s in controls),
    )


def evaluate(client, batch):
    digest = sha256(json.dumps(batch, sort_keys=True).encode()).hexdigest()
    batch = deepcopy(batch)
    for item in batch:
        if [c["context"] for c in item["clues"]] != [False, True]:
            raise ValueError("invalid pair")
    controls = []
    for word, pos, gender, gloss, good, bad, awkward in CONTROLS:
        case = dict(original=word, word_type=pos, gender=gender, dex_text=gloss)
        controls.append([judge(client, case, text) for text in (good, bad, awkward)])
    for item in batch:
        case = item["case"]
        for clue in item["clues"]:
            reason = rejection(case["normalized"], clue)
            if reason:
                clue["rejected"] = reason
            else:
                clue["scores"] = judge(client, case, clue["definition"])
    return dict(
        input_sha256=digest,
        generator=MUSE,
        judge=DECISION,
        controls=controls,
        control_wins=control_wins(controls),
        results=summarize([item["clues"] for item in batch]),
        batch=batch,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    commands = parser.add_subparsers(dest="stage", required=True)
    generation = commands.add_parser("generate")
    generation.add_argument("evidence", type=Path)
    generation.add_argument("cache", type=Path)
    commands.add_parser("judge")
    args = parser.parse_args()
    with httpx.Client(
        base_url="http://127.0.0.1:1234", trust_env=False, timeout=240
    ) as client:
        if args.stage == "generate":
            rows = cases(args.evidence, args.cache)
            args.out.mkdir(parents=True, exist_ok=False)
            for i, row in enumerate(rows):
                result = dict(case=row, clues=generate(client, row))
                (args.out / f"{i}.json").write_text(
                    json.dumps(result, ensure_ascii=False)
                )
                print(i, flush=True)
        else:
            batch = [
                json.loads((args.out / f"{i}.json").read_bytes()) for i in range(6)
            ]
            report = evaluate(client, batch)
            (args.out / "report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2)
            )
            print(report["control_wins"], report["results"])


if __name__ == "__main__":
    main()

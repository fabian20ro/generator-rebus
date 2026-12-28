"""Recheck frozen clues against identity-scoped DEX evidence, never as a publication gate."""

import argparse
import json
from functools import partial
from pathlib import Path
from statistics import mean

import httpx
from rebus_generator.domain.guards.definition_guards import has_prompt_residue
from rebus_generator.platform.io.dex_cache import identity_definitions

from tools.calibration import blind
from tools.clue_pilot import DECISION, judge


def reference(row, cache: Path):
    key = row["normalized"]
    entry = json.loads((cache / f"{key}.json").read_bytes())
    if entry["word"] != key or entry["status"] != "ok":
        return None
    status, definitions = identity_definitions(
        entry["html"], row["original"], row["word_type"], row["gender"]
    )
    if status != "compatible":
        return None
    # Evidence may name the answer; player-facing rescue still may not.
    text = "\n".join("- " + d for d in definitions if not has_prompt_residue(d))
    if not text or len(text) > 1600:
        return None
    return blind(dict(row, dex_text=text))


QUESTIONS = {
    "support": dict(
        type="score",
        instructions="Un singur sens din glosă trebuie să susțină toate detaliile definiției. Nu completa din memorie.",
        criteria=[
            "Niciun sprijin",
            "Doar domeniul coincide",
            "Sens apropiat cu detalii nejustificate",
            "Aproape integral susținută",
            "Toate afirmațiile sunt susținute",
        ],
    ),
    "contradiction": dict(
        type="score",
        instructions="Contrazice definiția explicit sensul relevant? Lipsa unui detaliu sau sens nu este contradicție.",
        criteria=[
            "Nicio contradicție explicită",
            "Improbabilă",
            "Posibilă",
            "Probabilă",
            "Incompatibilitate explicită",
        ],
    ),
}


def assess(client, row):
    return judge(client, row, row["definition"], questions=QUESTIONS)


def pair(row, updated, score):
    if blind(row)["id"] != row["id"]:
        raise ValueError("Changed case")
    if updated is None:
        return dict(id=row["id"], status="unscored")
    before = score(row)
    after = before if updated["id"] == row["id"] else score(updated)
    return dict(
        id=row["id"],
        reference_id=updated["id"],
        status="scored",
        before=before,
        after=after,
    )


CONTROLS = [
    (
        "an",
        "M",
        "Interval de douăsprezece luni.",
        "Perioadă de 12 luni.",
        "Perioadă de 11 luni.",
        "Perioadă de 12 luni începută obligatoriu în martie.",
    ),
    (
        "inel",
        "N",
        "Podoabă circulară purtată pe deget.",
        "Bijuterie rotundă pentru deget.",
        "Bijuterie pătrată pentru deget.",
        "Bijuterie rotundă din argint pentru deget.",
    ),
    (
        "lac",
        "N",
        "Întindere de apă stătătoare.",
        "Apă care stă pe loc.",
        "Apă care curge repede.",
        "Apă care stă pe loc la munte.",
    ),
]


def coverage(pairs):
    before, after = set(), set()
    words = set()
    for row, updated in pairs:
        identity = (row["normalized"], row["original"], row["word_type"], row["gender"])
        words.add(identity)
        before.update((identity, line) for line in row["dex_text"].splitlines())
        if updated:
            after.update((identity, line) for line in updated["dex_text"].splitlines())
    return dict(
        words=len(words),
        retained=len(before & after),
        added=len(after - before),
        removed=len(before - after),
    )


def summarize(rows, controls):
    scored = [r for r in rows if r["status"] == "scored"]
    changed = [r for r in scored if r["id"] != r["reference_id"]]
    return dict(
        cases=len(rows),
        unscored=len(rows) - len(scored),
        changed=len(changed),
        controls=len(controls),
        control_passes=sum(
            good["support"] > max(bad["support"], extra["support"])
            and bad["contradiction"]
            > max(good["contradiction"], extra["contradiction"])
            for good, bad, extra in controls
        ),
        mean_delta={
            axis: mean(r["after"][axis] - r["before"][axis] for r in changed)
            for axis in QUESTIONS
        }
        if changed
        else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--out", type=Path, default=Path("build/facts"))
    args = parser.parse_args()
    rows = json.loads(args.manifest.read_bytes())
    if (
        not rows
        or len({r["id"] for r in rows}) != len(rows)
        or any(blind(r)["id"] != r["id"] for r in rows)
    ):
        raise ValueError("Invalid manifest")
    pairs = [(row, reference(row, args.cache)) for row in rows]
    args.out.mkdir(parents=True, exist_ok=False)
    with httpx.Client(
        base_url="http://127.0.0.1:1234", trust_env=False, timeout=240
    ) as client:
        score = partial(assess, client)
        controls = []
        for word, gender, gloss, *texts in CONTROLS:
            controls.append(
                [
                    score(
                        dict(
                            original=word,
                            gender=gender,
                            word_type="N",
                            dex_text=gloss,
                            definition=t,
                        )
                    )
                    for t in texts
                ]
            )
        (args.out / "controls.json").write_text(json.dumps(controls))
        results = []
        with (args.out / "pairs.jsonl").open("x") as dest:
            for row, updated in pairs:
                result = pair(row, updated, score)
                results.append(result)
                print(json.dumps(dict(model=DECISION, **result)), file=dest, flush=True)
        report = summarize(results, controls)
        report["coverage"] = coverage(pairs)
        (args.out / "summary.json").write_text(json.dumps(report, indent=2))
        print(report)


if __name__ == "__main__":
    main()

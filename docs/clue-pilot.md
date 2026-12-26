# Paired clue pilot, 2026-12-27

Local experiment only. No generator defaults, database, network DEX fetches
or publication. Use the [baseline audit](lexical-audit.md) and its frozen cache.
The CLI talks only to LM Studio on 127.0.0.1:1234. Reserve the server first:
loading a model can evict another. Load each model separately, context 4096,
parallel 1. Use a fresh ignored directory per generation run.

```sh
# meta/muse-glimmer-1.5 (MLX 4-bit)
.venv/bin/python -m tools.clue_pilot generate build/lexical-audit/evidence.json .cache/dex_definitions
# nvidia-nemotron-3.5-decision-8b (GGUF Q8_0)
.venv/bin/python -m tools.clue_pilot judge
```

Local only: build/clue-pilot/{0..5}.json and report.json. Rerunning judge
replaces the report, not the generations. Use --out before the subcommand
to select a different directory. The report fingerprints the parsed input
batch, not the model weights. A requested seed does not guarantee replay.

Select the lowest SHA256(normalized) in each noun/adjective × rarity
2/3/4 cell among used, attested, compatible original-cache matches with
a usable gloss. Recheck the DEX tree. Generate once without and once with
eligible glosses, in that order. Production prompt builder, temperature 0.4,
seed 81, low reasoning, 1024 output tokens. No retries, rewrites or rescue.
This tests giving available evidence, not words missing from the cache.

Count local failures against coverage. Score only finished, locally eligible
clues via /v1/systemone. Same reference, spelling, POS and gender, no arm
label, rarity or generator identity. Two expected scores (0–4): agreement
with a supplied sense and natural concise Romanian. Compare means only
within complete pairs. These ordinal summaries are descriptive; a different
valid sense may be penalized. Three synthetic triples check whether a
paraphrase beats a wrong meaning and a scrambled phrasing on the respective
axes. Ties are not wins. These checks cannot establish calibration.

## Results

Input SHA256: 5feb2f79716e2676f58cfdd56d69fb85e96a97970a5270ca178caa2bb6f022fb.

| Measure | No gloss | With gloss |
| --- | ---: | ---: |
| Eligible | 5/6 | 6/6 |
| Meaning, five complete pairs | 2.634 | 3.270 |
| Style, same pairs | 3.458 | 3.484 |

One abstention without context. All five meaning deltas positive, but the
largest two account for 89% of the total. The extra eligible clue scored
2.755 for meaning and is excluded from paired means. Sharing glosses
between generation and judging may reward lexical overlap.

Controls: 3/3 meaning, 2/3 style. For the first synthetic control the
scrambled phrase scored 3.619 for style versus 3.274 for natural order.
Do not gate on these scores. Next: independent blind human labels for
sense, agreement and style, including fluent near-misses and variant
spellings. Measure solver success separately without showing the answer.

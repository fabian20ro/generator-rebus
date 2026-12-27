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

## Blind human calibration, 2026-12-27

**Pending human review.** Frozen local batch: 11 eligible Muse definitions
from six words plus 34 older assessment candidates from 34 other words.
From 70 historical candidates, 40 had attested morphology and compatible
DEX; six of those lacked eligible glosses. Historical normalized matches
do not establish the author's intended sense. Review against the displayed
entry. Neither historical ratings nor model outputs are human labels.
Decision means: meaning 2.643, style 3.398. No agreement estimate yet.

Use a new private directory. Only predict requires LM Studio with the
same Decision instance and settings as above. Keep the manifest and
predictions private; give reviewers **only definitions.csv**.

```sh
D=build/human-review-v2
.venv/bin/python -m tools.calibration export "$D" build/clue-pilot/report.json build/assessment_runs/baseline_results_20260321_20260321_142651.json build/lexical-audit/evidence.json .cache/dex_definitions
.venv/bin/python -m tools.calibration predict "$D"
# After replacing definitions.csv with a complete human review:
.venv/bin/python -m tools.calibration report "$D"
```

Fișă: CSV UTF-8, separator virgulă. Importă coloanele ca text, păstrează
ID-urile, diacriticele și liniile din celule. Completează numai ultimele
două coloane. N = substantiv, A = adjectiv; gen M/F/N = masculin/feminin/neutru.
Nu consulta predicțiile. Pentru cazuri incerte cere o a doua opinie;
lasă celula goală până la adjudecare. Zero nu înseamnă „nu știu”.

| Notă | meaning: sens, parte de vorbire și gen față de glosă | style: română independent de corectitudinea sensului |
| --- | --- | --- |
| 0 | Greșită sau alt sens | Ininteligibilă |
| 1 | Legătură vagă | Greșeli grave |
| 2 | Parțial corectă | Stângace |
| 3 | Corectă dar largă | Firească |
| 4 | Precisă și corectă | Firească și concisă |

One complete adjudicated sheet per report. Content IDs bind the clue and
reference, not the ordering. Blank, edited, missing or duplicate cases
block reporting. The two axes are ordinal; absolute error assumes equal
steps. Per axis, average signed human minus model residuals within each
normalized word, then across words. For each held-out word add the offset
estimated from all other words only, clip to [0,4], and compare mean absolute
error with raw MAE, weighting words equally. Lower is better. The reported
offset uses all labels and is not the held-out estimate. Repeat independently
per source; one-word subsets get counts only. No deployment, threshold or
solver-success inference. Six Muse words are insufficient for rollout.

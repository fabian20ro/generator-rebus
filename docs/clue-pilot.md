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

## Factual audit

Use the **frozen** #83 manifest and the matching DEX snapshot. Re-exporting
after a parser change is not the same baseline. Reserve LM Studio with
Decision loaded as above. Pick a fresh ignored directory each run.

```sh
.venv/bin/python -m tools.factual_audit build/human-review-v2/cases.json .cache/dex_definitions --out build/factual-v1
```

This does not regenerate clues or import human scores. Model input is the
original spelling, POS, gender, clue and either the old or revised reference.
Reuse identical pairs. The new reference retains direct glosses that
mention the answer or exceed the direct-rescue length. Keep the same
identity and exclude prompt residue. Missing or ambiguous evidence and
references over 1,600 characters are unscored, not zeros. A missing cache
file or model error aborts the run. Only use runs with summary.json.
Keep controls.json and pairs.jsonl private; join on the old ID and never
reuse human labels as if they were given for the revised reference.

Both expected scores are on 0–4. Support asks whether one sense justifies
all details. Contradiction asks whether the reference explicitly conflicts
with the clue. A missing qualifier is not necessarily false. Each synthetic
control requires higher support for the supported paraphrase than either
alternative and higher contradiction for the incompatible variant than
either the paraphrase or the unsupported addition.

### Frozen run, 2026-12-28

All 45 cases scored. Across 40 distinct lexical identities, 64 reference
texts were retained, 10 removed and 59 added (74 to 123). Count exact
texts, not verified sense IDs. Compare only the 23 definitions with changed
references: mean support delta +0.305, median -0.003; mean contradiction
delta -0.116, median +0.016. One recovered literal sense contributed
+3.843 support and -2.846 contradiction. The same spelling under another
noun gender was correctly not imported. This is a reference change, not
evidence that generators improved.

Decision passed 3/3 synthetic triples but scored two questionable details
(an anatomical location and a material structure) above 3.9 for support.
Do not gate publication. Next compare individual claims to one selected
sense with human adjudication. An earlier longer rubric exceeded the local
512-token physical batch on one request. Discarded that partial run and
repeated the whole batch with shorter instructions and uncut references.

## Single-gloss experiment (#92)

This is an opt-in comparison, not a production prompt or a publication gate.
Reserve LM Studio exclusively. **Never load both models.** Use 4096 context,
parallel 1. Before every inference this pilot checks the local model list
and requires exactly one instance of the expected model. It does not load,
unload or switch models. Do not start other clients during the experiment.

```sh
# Load only Muse Glimmer. Use a new private directory.
D=build/sense-v1
.venv/bin/python -m tools.sense_pilot --out "$D" generate build/lexical-audit/evidence.json .cache/dex_definitions
# Unload Muse, verify zero instances, wait for memory release.
.venv/bin/python -m tools.sense_pilot --out "$D" sheet
# Segment the arrays in parts.json before scoring. Check zero instances again.
# Load only Nemotron Decision.
.venv/bin/python -m tools.sense_pilot --out "$D" judge
# Unload Decision.
```

Same six sampling cells and inference settings as above. For both prompts
choose the longest eligible identity-scoped DEX line (lexical tie-break).
Length is a reproducible heuristic, not evidence of the intended sense.
One line can still contain several related meanings. Compare current first
and then the same prompt with an instruction to remove unsupported details
without losing the distinctive feature. No retry or candidate selection.

The sheet maps a digest of case and definition to a list of exact spans.
Split each clue into its independently checkable claims; retain punctuation
and connectors. Joining with one space must reproduce the clue. Keep a
single span for an indivisible claim. No arm labels or scores in the sheet.
Save the exact segmentation for replay. Hashes detect mismatches, not
annotation quality. Keep numbered files, sheet and report private.

Decision sees the full clue with one span in brackets per request. Keep
minimum support and maximum contradiction across spans, and evaluate
meaning and style separately on the unmarked clue. More spans give more
opportunities for an extreme score. Shared distinct three-word sequences
(case-insensitive, punctuation ignored) describe overlap, not plagiarism.
Identical clues for the same input are scored once. Deltas are grounded
minus current over complete pairs. Only contradiction is better lower.
Three control triples highlight the relevant supported, contradictory or
unsupported detail. No solver or human calibration is inferred.

### Local results, 2026-12-28

Input plus segmentation SHA256:
`b8b9ade9560e254ae32ac625f5ba87683f31d48c747856932d4cbaf197b60010`.
Codex segmented the outputs before scoring, with access to the variants.
Not independent or human annotation. Both arms eligible 6/6; controls 3/3.

| Metric | Current | Grounded | Paired delta |
|---|---:|---:|---:|
| Minimum support | 2.281 | 3.212 | +0.931 |
| Maximum contradiction | 0.242 | 0.099 | -0.143 |
| Whole meaning | 3.447 | 3.365 | -0.082 |
| Whole style | 3.579 | 3.550 | -0.029 |

Support improved on five pairs but spans dropped from 23 to 15. One
grounded clue shared two distinct trigrams with the reference; none of
the current clues shared any. One chemical definition lost the specific
acid, yielding a broader category; meaning fell from 3.96 to 2.95. In
another case, dropping unsupported motion details raised minimum support
from 1.71 to 3.43 while whole meaning fell from 2.87 to 2.17. These are
judge responses, not factual ground truth. Keep the existing default.
Next test retaining a discriminating feature against plausible alternative
answers and independently review matched-length pairs.

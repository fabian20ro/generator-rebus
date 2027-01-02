## Active LOC download

Run during a stable release window. The first page requests an exact count.
Increasing IDs and the count catch repeated pages and short reads. Separate
HTTP requests cannot guarantee a single database snapshot across a release.
For a pinned comparison use the signed-off export with SHA256SUMS below.

```sh
mkdir -p build
uv run python -m rebus_generator download - build/words.json
uv run python -m rebus_generator profile build/words.json -
```

The download reads active IDs from `loc_words`. For each playable normalized
key, all rows must agree on exact spelling, POS, gender and rarity. A conflict
excludes the entire key. The JSON retains sorted `loc_ids`, gender,
`source=loc6` and `sense_verified=false`. This prevents legacy supplementation.
Only the private CSV supplies `added_ids`. Download failures leave the previous
file intact. Refresh the profile before generating.

See the [v3.6 paired replay](loc6-v36.md).

# LOC 6.0 offline trial, 2026-12-26

Keep the existing difficulty policy. Nemotron stays experimental. This rehearsal
doesn't certify production IDs, sense frequency or human solve time.

## Inputs and workflow

Use the complete private handoff. Each of migration, baseline and nemotron
contains words.json, source.csv and conflicts.json under a shared SHA256SUMS.
Use the upstream consumer exporter from propozitii-nostime on loc_words.
Only the active export establishes membership. Historical words can include
inactive IDs and generation_words is narrower. Check the export against the
installation before production. Never transfer rehearsal IDs between databases.

Pass --words "$D/baseline/words.json" to generation to use the verified export.
The normal supervisor also contacts services and can publish. For offline work
use only the commands below. A lone JSON file cannot authenticate a handoff.
Missing inputs fail without downloading.

The bridge checks the manifest, joins exact spelling/POS/gender/level,
retains sorted loc_ids and added_ids, and stages rows under build/loc6-input
by content hash. Changing rarity changes the profile and metrics namespace.
Use source.csv for added membership even for level 4. The rehearsal conflict
rows have placeholder added flags. The working puzzle's resolved_word_metadata
retains the identity. sense_verified=false means human review required.
In a separate profiled 7x7 smoke test all 17 answers retained active IDs
after parsing compound markdown rows and resolving each spelling.
The export lacks sense IDs. Do not assign word rarity to a specific clue.
Generation with resolved LOC metadata now scopes DEX evidence to a single
compatible tree. [Identity checks and limitations](lexical-audit.md#loc-definition-context)
apply before generation and rewrite. Legacy markdown alone cannot recover
LOC identities. Avoid automated promotion until reviewed. The separate
assessment dataset refreshes DEX and doesn't represent these grids.

## Reproduce

From repository root, with dependencies installed (uv sync --frozen).

```sh
D="$HOME/git/word-rarity-classifier/build/loc6-work/build/rebus-handoff"
cargo build --locked --release --manifest-path engines/crossword-engine/Cargo.toml
.venv/bin/python tools/loc6_benchmark.py "$D" --count 20 --budget 150
# Set RUN to the build/loc6/<hash> directory printed by the command.
.venv/bin/python tools/loc6_report.py "$D" "$RUN" "$HOME/git/generator-rebus/.cache/dex_definitions" --penalty 100
.venv/bin/python -m rebus_generator profile "$D/baseline/words.json" -
```

Unmodified Rust phase 1 at 17bdbbe (same engine as a37fded), seeds 41–60,
one Rayon thread and one preparation attempt, 150 ms per step, rotating order.
Raw JSON, no sidecar or supplements. The production profile can change
positional tie breaks and budgets. Legacy grid supply adds 236 keys, overlaps
24 and restores zero of the 4,316 excluded conflicts here. Strict LOC skips
that augmentation. This controls the inventory across runs. These results
do not estimate the effect of enabling a profile or supplements.
Cache keyed by binary, ordered input bytes and settings. Move the run directory
to repeat from scratch. Time limits, hash iteration and local DEX snapshots
can vary. Archive the private run for exact rescoring.

## Results

All nine groups solved 20/20, zero failures. Same 76,677 unique ordered
keys. Baseline to Nemotron changes 2,549 labels, 1,310 by at least two
levels. Only a small fraction occur in these grids. Seconds include startup.
Counts use answer occurrences except distinct answers and distinct large
disagreements in parentheses. Added means at least one new ID. DEX counts
local parseable definitions matching exact original and key. J is mean
paired answer-set Jaccard against baseline. All answers from the LOC export.

|Size|Generator|Seconds|Answers|Distinct|Mean length|Added|Large disagreement|DEX|J|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|7|migration|16.35|319|280|5.68|14|3 (3)|101|.953|
|7|baseline|16.36|319|279|5.69|15|4 (4)|100|1|
|7|nemotron|16.58|319|277|5.68|14|3 (3)|98|.903|
|9|migration|26.15|567|473|4.88|30|8 (8)|222|1|
|9|baseline|26.17|567|473|4.88|30|8 (8)|222|1|
|9|nemotron|26.24|567|472|4.88|31|8 (8)|221|.996|
|11|migration|30.04|850|663|4.75|45|10 (10)|337|.928|
|11|baseline|29.94|850|663|4.75|45|9 (9)|339|1|
|11|nemotron|29.95|850|663|4.75|45|10 (10)|337|.981|

Each cell gives mean grid percentages for level 4 / level 5 / crossings
where both answers score 4 or 5. Each edge counted once. Read across for
pure relabeling, down within size for selection. Primary reference fixed
before generation was baseline. Last column gives paired crossing difference
against baseline generation on that scale, percentage points ± 1.96 sample
standard errors across seeds. Descriptive only, especially for sparse changes.
The script prints the same uncertainty for every metric and reference.

|Size|Generator|Migration scale|Baseline scale|Nemotron scale|Selection Δ|
|---|---|---|---|---|---|
|7|migration|62.02/3.48/53.69|59.81/3.48/50.57|58.54/3.48/48.44|+1.44 ±2.83|
|7|baseline|60.77/3.80/51.89|58.56/3.80/49.13|57.29/3.80/47.00|0|
|7|nemotron|62.31/3.19/53.81|60.40/3.19/51.16|59.13/3.19/49.02|+2.02 ±2.99|
|9|migration|45.88/4.62/38.81|44.11/4.62/36.50|42.19/4.62/33.13|0|
|9|baseline|45.88/4.62/38.81|44.11/4.62/36.50|42.19/4.62/33.13|0|
|9|nemotron|45.88/4.62/38.81|44.11/4.62/36.50|42.00/4.62/32.98|0|
|11|migration|46.19/3.66/38.62|44.43/3.66/36.98|43.73/3.91/35.30|−0.40 ±2.81|
|11|baseline|47.37/3.32/39.23|45.26/3.32/37.38|44.79/3.56/36.01|0|
|11|nemotron|47.25/3.44/39.34|45.26/3.44/37.59|44.56/3.68/35.86|+0.21 ±0.42|

At 11 the Nemotron selection effect reverses sign on its own scale (−0.16).
At 9 the apparent gain is mostly relabeling. Level 4 includes real ratings
and fallback. Model probabilities are uncalibrated. Disagreements need labels.

## One offline intervention

Pair adjacent baseline seeds within size. Prefer fewer black cells, then
maximize quality minus 100 times the high-rarity crossing fraction. Compare
with weight zero on identical pairs. Changed 0/10 at 7 and 9, 1/10 at 11
(mean −1.04 pp crossings and −0.72 quality points at 11). No rollout.
This tests reranking without changing search or fitting global class quotas.

Before setting difficulty targets, blind reviewers to source and sample
agreements, large disagreements and fallback cases by size and length.
Check exact spelling, gender, POS, intended sense, idiomaticity, ambiguity
and clue leakage. Randomize comparable grids between solvers of similar
experience. Record unaided completion, time, hints and failures at crossings.
Use those outcomes to calibrate grid-level targets independently of dictionary
frequencies. DEX availability alone cannot measure clue quality.

## Fixed-work candidate ordering trial (2026-12-26)

From the repository root with the locked Python environment and Rust 1.100.1:

```sh
cargo build --release --locked --manifest-path engines/crossword-engine/Cargo.toml --bin crossword_phase1
uv run --frozen python -m tools.grid_benchmark ~/git/word-rarity-classifier/build/loc6-work/build/rebus-handoff
```

Only baseline (76,677 keys, words SHA256 prefix 72013f0df1f7), verified
against the handoff manifest, no profile. Private resumable files under
`build/grid-benchmark/` keyed by binary, dictionary and settings. Use a
fresh worktree for an independent repetition. Seeds 41 through 140 for
each size. Six workers, one Rayon thread per process, rotating arm order.
The benchmark runs baseline twice and candidate once. All 300 repeats
matched (216 identical JSON successes excluding three elapsed fields,
84 repeated no-solution outcomes). Other process errors abort the trial.

CLI: `--nodes-per-template 300 --templates-per-step 32` replaces deadlines
with a cap on assignment attempts per solve (including probes and outward
solves) and one inward batch per black step. Incremental template probes
and outward beam removals are separate from that batch. Ordered intersection
traversal removes per-process hash order. The normal timed path retains
its budgets and ranking policy. Results are not comparable to timed runs.

Experimental `--rarity-penalty 5` subtracts 5 remaining crossing options per
rarity level above 1 from the candidate ordering score. No quota, filtering
or label change. Zero is the default. The same dictionary scores both
outputs, so differences reflect selection including downstream template
changes. Jaccard is the mean within-seed overlap of answer sets.

|Size|Solved /100 (0 to 5)|Paired|Jaccard|Rare words %|Rare crossings %|Crossing delta pp ± SE|
|---|---|---|---|---|---|---|
|7|100 to 100|100|.600|58.05 to 56.14|44.18 to 40.81|-3.37 ± 1.34|
|9|76 to 74|64|.316|50.28 to 45.63|38.63 to 32.24|-6.39 ± 1.58|
|11|40 to 27|21|.224|49.23 to 45.20|36.05 to 32.88|-3.17 ± 2.23|

Rare = level 4 or 5, both answers for crossings, each edge counted once.
Grid means on paired successes only, SE across paired differences.
Wall seconds include failures, startup and concurrent load.

|Size|Weight|Levels 1/2/3/4/5 (%)|Unique/total|Length|2-letter count|Blacks|Seconds|
|---|---|---|---|---|---|---|---|
|7|0|11.30/20.94/9.71/54.98/3.07|1078/1656|5.44|1.48|3.14|1.050|
|7|5|10.80/22.73/10.33/52.36/3.78|1117/1645|5.46|1.52|3.17|1.059|
|9|0|12.85/27.19/9.68/46.63/3.64|1332/1819|4.91|3.34|9.16|.428|
|9|5|14.56/30.47/9.35/42.10/3.53|1323/1819|4.93|3.25|9.02|.441|
|11|0|11.80/27.49/11.48/45.08/4.15|712/894|4.85|5.38|15.48|.498|
|11|5|15.37/28.24/11.19/42.25/2.95|709/892|4.84|5.48|15.57|.459|

Keep weight zero. At 7, level 5 rises even though combined rarity falls.
At 11, 19 baseline-only versus 6 candidate-only successes make the paired
subset particularly selective. Next test a smaller weight at 9 on held-out
seeds, with completion rate as a guardrail. Separate level 4 fallback in
the classifier before interpreting gains as vocabulary improvements.
Blind clue and human solving trials remain necessary.

## Lexical evidence and exposure

See [offline audit](lexical-audit.md) for the baseline inventory, morphology,
DEX coverage, repetition and crossing results.

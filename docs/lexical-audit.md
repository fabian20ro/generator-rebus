# LOC 6.0 lexical audit, 2026-12-26

The original DEX counts below describe the historical parser. For the
current parser see [LOC definition context](#loc-definition-context).

Run after the [fixed-work trial](loc6.md#fixed-work-candidate-ordering-trial-2026-12-26).
Set RUN to the directory printed by tools.grid_benchmark. Use the same
verified baseline handoff, the local morphology export from propozitii-nostime
and a frozen DEX directory. No fetch, DB, model, or production generator call.

```sh
D="$HOME/git/word-rarity-classifier/build/loc6-work/build/rebus-handoff"
M="$HOME/git/propozitii-nostime/build/morphology-ids.jsonl"
.venv/bin/python -m tools.lexical_audit "$D/baseline" "$M" "$HOME/git/generator-rebus/.cache/dex_definitions" "${RUN:?set RUN}"
```

Local only: build/lexical-audit/evidence.json keyed by normalized answer,
including zero-use keys and excluded variants. Each run replaces the outputs.
summary.json contains aggregates, benchmark settings and SHA256 fingerprints.
This run: words 72013f0df1f7, morphology e1d0f68e284c, DEX 1ed6f97a1032
(hash of concatenated binary SHA256 digests of present eligible cache files
in sorted key order). Baseline only, seeds 41–140, 300 nodes, 32 templates.
Check replay equality before counting each base outcome once. Failure counts
towards attempts only. No causal comparison with the penalty arm.

## Inventory and evidence

87,111 active IDs, 76,677 eligible normalized keys. 4,316 excluded groups
(8,995 IDs) differ by spelling (1,517), POS (2,923), gender including blank
(3,568) or level (539), overlapping. Added flags come from source.csv.
7,473 eligible keys include new IDs, with 314 selected occurrences.
Level 4 covers 62,582 keys and 2,673 occurrences. The export cannot separate
fallback from rated level 4. Added is not a fallback indicator.

Morphology uses different ID namespaces. Require equal multisets of exact
spelling/POS/gender and mark repeated identities ambiguous. Only check the
first (base) slot per noun/adjective paradigm. All must attest or all
must contradict/restrict to give a definite signal. Mixed or missing
evidence stays unknown. Finite verb evidence cannot validate infinitives.

|Evidence|Eligible keys|Answer occurrences|
|---|---:|---:|
|Attested|64,548|4,371|
|Contradiction or restriction|228|21|
|Unknown|4,014|225|
|Indicative only|6,468|724|
|Ambiguous|1,419|162|

DEX requires the same cache key, original spelling ignoring case only,
exact tree headword, simple POS label and noun gender with a parsed
definition in that section. Unsupported HTML, qualified POS labels and
missing cache files do not establish absence from DEX. 7,573 compatible
keys, 5,281 with multiple distinct definition texts. Neither counts senses
nor verifies a clue. Review the intended sense manually.

## Grid exposure

|Size|Solved /100|Answers|Distinct|Compatible DEX|Cache identity mismatch|Both unsupported / crossings|
|---|---:|---:|---:|---:|---:|---:|
|7|100|1,656|1,078|656|215|2,084 / 4,385|
|9|76|2,156|1,543|1,061|302|1,985 / 5,133|
|11|40|1,691|1,271|814|241|1,594 / 4,029|
|All|216|5,503|3,339|2,531|758|5,663 / 13,547|

1,938 occurrences lack a cache file. Of 1,645 answers of length 2–3,
366 lack compatible local evidence. Unsupported crossings count each edge
once and measure documentation gaps, not solver difficulty.

750 keys recur across grids. The most repeated two-letter key appears in
137/216 grids (137 uses vs 14.6 if slots were uniform within length).
A three-letter key appears in 55 (2.32 expected). This descriptive reference
ignores letter constraints and feasibility. It is not a significance test.

Next: manually review the 11 distinct flagged forms behind 21 occurrences
and inspect cache spelling mismatches before using DEX to score anything.
No blocklists or policy changes.

## Cache collision review

The audit now stops each definition section at the next heading, excluding
etymologies. The strict figures above reflect this correction. The original
7,580 compatible keys included seven without definition evidence under this
rule. Multiple texts are especially sensitive to etymology leakage.

The same audit command also inspects pages with mismatched original spelling.
Require the correct normalized cache key, exact LOC heading and POS/gender,
and definition text before the next heading. Keep the original strict
collision status. Never substitute a page wholesale or rewrite the cache.

|Evidence|Inventory keys|Selected keys|Occurrences|
|---|---:|---:|---:|
|Exact tree|2,235|346|643|
|Incompatible label|45|13|15|
|No definition|2|1|1|
|Unavailable|15|2|15|
|Unverified|372|63|84|

Potential coverage rises from 2,531 to 3,174 of 5,503 answer occurrences
(46.0% to 57.7%). Review the individual tree and sense before use.
The remaining 115 occurrences do not justify relaxed spelling checks.

## Diversity on held-out seeds

Build the locked release binary as in [the fixed-work trial](loc6.md).
With D from above, run:

```sh
.venv/bin/python -m tools.diversity "$D"
```

Private results in build/diversity/ keyed by binary, dictionary and budgets.
Use a fresh worktree for an independent run. Same binary (280477864662)
and baseline as above. Six workers, one Rayon thread per solve, no profile,
300 nodes per solve, 32 templates per step, no rarity penalty. Pair seeds
141–142 through 339–340 in order at each size. Both policies see identical
pairs, keep a sole solution, prefer fewer black cells, then maximize raw
quality minus 0 or 2 points per earlier selected grid containing each answer.
First seed wins ties. Each policy starts a fresh history per size.

|Size|Solved /100|Two solutions|Equal blacks|Switched|Distinct / total (0 to 2)|Peak uses|Mean score|Mean rarity|
|---|---:|---:|---:|---:|---|---|---|---|
|7|100|100|51|8|882 to 910 / 1630|43 to 43|1087.11 to 1086.52|3.118 to 3.137|
|9|91|53|17|4|1825 to 1827 / 2539|61 to 58|1067.75 to 1066.97|3.047 to 3.057|
|11|53|11|3|0|1603 to 1603 / 2235|44 to 44|1025.87 unchanged|3.044 unchanged|

At 7, distinct two-letter keys rose from 12 to 14 and three-letter keys
from 80 to 85. At 9 these changed from 28 to 28 and 210 to 209. See
summary.json for all lengths. Completion parity follows by construction:
two solves per pool, not a comparison with single-solve throughput.
Only three 11x11 pools allowed any intervention. This single ordered series
does not support rollout. Next measure alternatives within a fixed template
before increasing penalties. Keep DEX evidence independent of ranking.

## Repetition costs during fill

Build the release binary as above. RUN is the original fixed-work benchmark
directory (seeds 41–140), not the reranking output. Use the same handoff.

```sh
.venv/bin/python -m tools.grid_benchmark "$D" --history "${RUN:?set RUN}"
```

Verify the historical dictionary hash and baseline replays. Across all
sizes count each normalized answer once per solved baseline grid. Discard
failures, replay copies and the rarity arm. Freeze this history before
evaluation. No test outcomes feed back into costs.

For 216 historical grids the cost is floor(10 × grids containing answer / 216).
Twelve keys have nonzero costs. This subtracts remaining crossing options
during solver candidate ordering only. No exclusions or changes to grid
quality scores. The experimental Rust flag `--repeat-costs` takes a JSON file
mapping normalized keys to unsigned integer costs and requires fixed work.

Seeds 341–440 avoid both previous trials. Same budgets as above. Each size
has 100 independent seed pairs, one unpenalized replay per seed and no
rarity penalty. Count completions on all attempts. Compare vocabulary only
on joint successes. Read diversity.json under the printed build directory
for length breakdowns, average quality and rarity. Historical uses are
occurrences of the twelve keys. Peak counts any single answer's uses.
The reported SE is across paired differences in historical uses per grid.

|Size|Solved /100|Paired|Historical uses|Delta per grid ± SE|Peak|Distinct / total|
|---|---|---:|---|---|---|---|
|7|100 to 100|100|163 to 151|-0.120 ± 0.048|43 to 40|1045/1662 to 1090/1659|
|9|77 to 75|74|221 to 214|-0.095 ± 0.075|47 to 42|1507/2097 to 1509/2097|
|11|33 to 33|29|114 to 113|-0.034 ± 0.161|21 to 20|953/1215 to 951/1217|

All 300 baseline replays matched, including 90 failures. Binary SHA256
prefix 1c198e6e6334, costs 7371368638fa. The 203 paired successes have
498 to 478 historical uses. At size 7 distinct two-letter keys increased
from 17 to 20, but levels 4–5 increased from 54.95% to 55.95% and the
share of crossings with both answers at 4–5 rose from 39.83% to 40.81%.
At size 9 three baseline-only successes and one candidate-only success
limit the benefit. At 11 each arm solved four cases missed by the other.

Keep the default unchanged. Next test a tie-only preference on fresh seeds
at size 7 with rare crossings as a guardrail. Do not compare absolute
completion rates with the two-attempt reranking trial.

## Uniqueness and guarded ties

Within one grid a repeated answer is invalid, regardless of direction,
definition, or sense. Compare normalized grid letters, including each part
of a compound clue. Rust already excludes used answers. The bridge now
rejects duplicates before rendering clues, the quality gate checks clue
answers, and upload checks actual slots even with force. Repeated words
in the prose of different definitions are not repeated answers.

Across grids repetition remains a preference. Rebuild the release engine
and reuse the original RUN (41–140) and D from above:

```sh
.venv/bin/python -m tools.grid_benchmark "$D" --history "$RUN" --guarded-ties
```

Seeds 441–540. Rust flag --repeat-ties-only requires --repeat-costs.
Prefer lower historical cost only after equal crossing impact, positional
surprisal and definability. Remaining ties use the existing seeded shuffle.
The offline selector compares complete grids because later assignments
can introduce new rare crossings. Keep the baseline on candidate failure
or any increase in count OR fraction of edges joining two level 4–5
answers. Without a baseline only accept zero rare crossings.

Seed files retain raw candidate results. The report and diversity.json use
the guarded choice. Candidate seconds include both solves, excluding the
independent baseline replay. Completion parity is a fallback property,
not evidence of equal search efficiency. No timed ranking change.

|Size|Baseline / raw / guarded solved|Rejected raw|Changed answer lists|Historical uses|Peak|Rare crossing share|
|---|---|---:|---:|---|---:|---|
|7|100 / 100 / 100|2|0|178 to 178|51|38.93% to 38.93%|
|9|80 / 79 / 80|4|3|232 to 230|59|36.00% to 35.94%|
|11|30 / 32 / 30|5|1|138 to 139|23|35.02% to 34.93%|

All 300 baseline replays matched. No duplicate answers in 421 successful
baseline and raw outputs. Rejections include two size-11 candidates without
a solved baseline. One missing size-9 candidate also fell back to baseline.
In diversity.json the guard.choices array names the selected raw arm (or
null for no solution) in ascending seed order. Distinct answers by size:
1,037 unchanged, 1,616 to 1,615, 973 unchanged. Peak uses never changed.
The guard prevented regressions but roughly doubled solve cost for one
fewer historical use across 210 grids. Keep this policy experimental.

## LOC definition context

2026-12-27. Reuse the audit command and snapshots at the top of this
document. No network refresh. Read context_uses in summary.json for
answer-weighted counts and context in private evidence.json for text
counts per key. A repeated answer in different grids counts each time.

Direct generation and run_all split compound entries and attach resolved
metadata before DEX prefetch. For source=loc6 the cache key only locates a
page. Require a single matching tree heading (exact original spelling,
POS and noun gender). Accept a matching tree even if the cached lookup
spelling differs. Exclude neighboring headings, etymologies, recognized
redirects and unscoped dictionary blocks. Preserve source order, deduplicate
and keep at most eight direct texts. Multiple glosses within one tree
remain possible. A different original spelling on get cannot reuse the
in-memory result. Missing or ambiguous context stays empty.

Generation and rewrite prompts request one compatible sense and permit
[NECLAR]. LOC clues skip normalized-only canonical examples, scored
canonical fallbacks, external short-answer suggestions and homograph hints.
The run_all rescue path only considers DEX text for these clues, with
the existing local definition checks plus a 200-character limit and
prompt-residue check. A rejected long gloss is never truncated for rescue.
These restrictions can leave more clues unresolved. They do not migrate
stored canonicals, change publishing rules or certify a generated clue.

The audit compares local page text availability before legacy redirect
expansion with identity-scoped context on the same 216 baseline grids.
There were 3,538 occurrences with any legacy text and 2,812 with scoped
context (2,223 matching original cache spellings plus 589 recovered from
spelling collisions). Of 5,503 occurrences, 2,458 had at least one scoped
text passing the local rescue checks. 363 had multiple compatible headings.
These are coverage counts, not a count of previously incorrect answers.
Without sense IDs, sense_verified remains false. For the next evaluation,
blind reviewers to the generation policy and label intended sense, agreement,
naturalness and answer leakage separately, including no-context cases.
See the [Muse and Decision pilot](clue-pilot.md) for initial paired results.

## LOC meaning rows, 2026-12-28

Replayed the 5,503 occurrences above with the saved identities and local
pages. LOC extraction now skips examples, expressions and other non-meaning
list items including their children **before** the eight-text limit. Some
meaning rows are actually multiword subentries: a leading word followed by
more text and a spaced equals sign is a heuristic, not a linguistic proof.
A parenthesized usage note alone does not trigger this rule. The generic
non-LOC parser is unchanged.

| Occurrences with at least one text | Before | After |
| --- | ---: | ---: |
| Identity-scoped context | 2,812 | 2,794 |
| Eligible for direct rescue | 2,458 | 2,452 |

29 occurrences gained a rescue candidate and 35 lost their last one.
An example following a redirect is not a definition. Do not recover
coverage by merging homographs or loosening rescue checks. See the
[factual audit](clue-pilot.md#factual-audit) for the separate evidence policy.

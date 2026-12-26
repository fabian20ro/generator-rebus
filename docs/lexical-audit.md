# LOC 6.0 lexical audit, 2026-12-26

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
missing cache files do not establish absence from DEX. 7,580 compatible
keys, 7,443 with multiple distinct definition texts. Neither counts senses
nor verifies a clue. Review the intended sense manually.

## Grid exposure

|Size|Solved /100|Answers|Distinct|Compatible DEX|Cache identity mismatch|Both unsupported / crossings|
|---|---:|---:|---:|---:|---:|---:|
|7|100|1,656|1,078|657|215|2,079 / 4,385|
|9|76|2,156|1,543|1,061|302|1,985 / 5,133|
|11|40|1,691|1,271|814|241|1,594 / 4,029|
|All|216|5,503|3,339|2,532|758|5,658 / 13,547|

1,938 occurrences lack a cache file. Of 1,645 answers of length 2–3,
366 lack compatible local evidence. Unsupported crossings count each edge
once and measure documentation gaps, not solver difficulty.

750 keys recur across grids. The most repeated two-letter key appears in
137/216 grids (137 uses vs 14.6 if slots were uniform within length).
A three-letter key appears in 55 (2.32 expected). This descriptive reference
ignores letter constraints and feasibility. It is not a significance test.

Next: manually review the 11 distinct flagged forms behind 21 occurrences
and inspect cache spelling mismatches before using DEX to score anything.
Test a soft repetition penalty against held-out seeds with completion rate
and diversity by length as guardrails. No blocklists or policy changes.

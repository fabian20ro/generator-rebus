# Editorial feedback report

Requires the D1 feedback_report view from #90. Snapshot both sources close
together. Keep all exports and output private under ignored build/. No
database credentials, model calls or production writes in the report.

From the repo root, after installing the Worker dependencies:

```sh
mkdir -p build/editorial
apps/worker/node_modules/.bin/wrangler d1 execute rebus-feedback --config apps/worker/wrangler.toml --remote --json --command "SELECT * FROM feedback_report ORDER BY puzzleId, revision, clueId" > build/editorial/d1.json
```

Save the JSON array returned by this read-only PostgreSQL query (the
**snapshot** value, not the result wrapper) as build/editorial/clues.json.
Use UTC to match PostgREST timestamps. For an empty D1 report use [] and
skip PostgreSQL entirely.

```sql
SELECT coalesce(json_agg(s), '[]'::json) AS snapshot FROM (
  SELECT p.id AS "puzzleId", c.id AS "clueId",
    coalesce(p.repaired_at, p.created_at) AS revision,
    c.word_normalized, c.word_original, c.word_type, c.definition, c.verified,
    d.semantic_score, d.rebus_score
  FROM crossword_puzzles p
  JOIN crossword_clue_effective c ON c.puzzle_id = p.id
  JOIN canonical_clue_definitions d ON d.id = c.canonical_definition_id
  WHERE p.published
) s;
```

```sh
D="$HOME/git/word-rarity-classifier/build/loc6-work/build/rebus-handoff"
.venv/bin/python -m tools.editorial_report build/editorial/d1.json build/editorial/clues.json "$D" .cache/dex_definitions > build/editorial/report.json
```

Check unmatched_targets and unmatched_votes first. The exact revision string
must match. Never map old votes to new clues. Changes that did not bump
repaired_at cannot be distinguished. Rows prioritize reported sense errors,
ambiguity, then spelling by count, not severity or confidence.

Groups pool votes by experimental Nemotron level, DEX status, verification
and each canonical score. hardRate = hard / rated; revealRate = withReveal /
observed. Missing denominators yield null. A revealed crossing counts too.
No votes means no evidence, not easy. Votes are self-selected, not unique
people. Compare sample sizes before interpreting rates; no automatic tuning.

Only matching spelling (ignoring case) and POS in the verified LOC inventory
get rarity and gender-scoped DEX evidence. Unmatched identity is unknown.
Gloss count measures documentation, not factual accuracy or intended sense.
Canonical scores are not attributed to a judge without model provenance.

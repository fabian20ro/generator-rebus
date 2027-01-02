# generator-rebus

Romanian rebus generator. Pipeline CLI: build puzzles from Scrabble dictionary, LLM definitions, publish to web.

## Current map

For private LOC 6.0 exports see [offline generation and benchmark](docs/loc6.md).
Missing word files now fail immediately. Use the explicit [active LOC download](docs/loc6.md#active-loc-download) to refresh the vocabulary.

- `workflows/generate/service.py`: Main gen workflow. Candidate grids, definition/rewrite/title, publish.
- `domain/`: Puzzle/clue state, scoring, selection, rules, logic.
- `platform/llm/`: LM Studio client, registry, prompt helpers.
- `evaluation/`: Assessment, datasets, policy, reports, tools.
- `engines/crossword-engine/`: Rust fill engine.
- `apps/frontend/`: Static client. Reads worker API.
- `apps/worker/`: Cloudflare Worker. Supabase proxy.
- `tests/`: Prompt, selection, quality, title, verify tests.
- `run_all.sh`: Production entrypoint. `generate`, `redefine`, `retitle`, `simplify`.

```
run_all / cli -> workflows -> platform -> engines/Supabase/LM Studio/apps
```

## Publication quality

New puzzles require a consensus pass rate of at least `50%` and a minimum
rebus score of `5/10`. Override these defaults with
`PUBLICATION_MIN_PASS_RATE` and `PUBLICATION_MIN_REBUS_SCORE`.

Audit the public catalog without mutations:

```sh
uv run python -m rebus_generator.workflows.generate.catalog_audit \
  --api-base https://generator-rebus.fabian20ro.workers.dev \
  --output build/catalog-quality.json
```

Use `--input puzzles.json` instead of `--api-base` for a saved API response.

## Public puzzle cache

The Worker keeps the audit catalog (`GET /puzzles`, including legacy
descriptions) separate from the smaller player catalog (`?view=play`).
Player ranking still runs locally. The two catalogs, puzzle details and
solutions use Cloudflare [Cache API](https://developers.cloudflare.com/workers/runtime-apis/cache/)
entries per data center, Worker host and Supabase host. Only public GETs
are eligible. Origin checks run first; CORS headers are rebuilt on hits.
Read failures fall back to Supabase. Writes use `waitUntil`.

The freshness window is 180 seconds. Browser hits receive only the remaining
time. On seeing a newer `repaired_at`, the player requests both detail and
solution with `?rev=<epoch milliseconds>` so stale entries are bypassed.
This is not instant revocation: an old catalog or a withdrawn puzzle can
remain visible until expiry. The existing offline PWA fallback (up to 24 h)
is separate. Do not put player-specific data on these routes.

Run `npm test` in `apps/worker` for the two-session regression. One cold
session needs four upstream requests (catalog, puzzle, clues, solution);
another player opening the same grid at the same warm edge needs none.
Simultaneous misses, eviction and different data centers can add reads.

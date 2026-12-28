# Solver feedback

## Optional central collection

With D1 configured, **Salvează și trimite anonim** saves locally and sends
only this rating to POST /feedback. Local save, export, delete and later edits
never upload. No background retries. The payload is puzzleId, revision, clueId,
difficulty, issue and revealed (any revealed cell including crossings, or null
if unknown). No text, exact count, client ID, credentials or referrer.

The Worker checks the allowed Origin, JSON shape (1 KiB max), then membership
in the published detail cache (up to 180 seconds stale). One atomic upsert adds
counts only. No public report endpoint. No IP or individual events in D1.
Cloudflare still handles network metadata; review access logging, retention
and traces before launch. Do not log request bodies. Restrict D1 access and
avoid sharing small cohorts.

Accepted votes cannot be retracted. A local sent marker prevents ordinary
repeat submissions even after local vote deletion. This does not count unique
people: storage resets, concurrent tabs, lost acknowledgements and deliberate
replays can duplicate votes. CORS is not authentication. The shared limiter
(60/min per Cloudflare location, not per IP) limits upstream load, not a
global budget. Treat the results as diagnostic. Never pool overlapping local
exports and central totals.

### Operator activation (not part of CI)

The EU database rebus-feedback is provisioned, migration 0001 applied and
FEEDBACK_DB configured in wrangler.toml. Do not recreate it. The Worker
build must include the binding and the frontend must include the send action.
For the existing deployment, start at the verification in step 4.

For a new environment, from apps/worker after npm ci:

1. Authenticate if needed and run `npx wrangler d1 create rebus-feedback --jurisdiction eu`.
2. In wrangler.toml edit the d1_databases block and insert the
   returned database_id. Keep one binding named FEEDBACK_DB. Verify limiter
   namespace 90090 is unused elsewhere in this account. No new secrets.
3. Before pushing the config, run `npx wrangler d1 migrations apply rebus-feedback --remote`.
   Check the target database before confirming.
4. Commit the binding and deploy via the existing Worker build. A fresh puzzle
   detail should expose X-Feedback: enabled. Cached clients may need a reload
   after expiry. Verify a voluntary submission returns 201, then inspect
   `SELECT * FROM feedback_report ORDER BY votes DESC LIMIT 20;` in D1 Console.
5. To pause, remove the D1 binding and redeploy. Stale clients get 503 and
   keep the local rating. This does not erase existing totals.

See [D1 setup](https://developers.cloudflare.com/d1/get-started/),
[migrations](https://developers.cloudflare.com/d1/cli-commands/) and
[rate limits](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/).

## Local pilot

Open a clue, choose **Votează**, rate difficulty and/or flag a problem,
then save locally. Reopen to edit, delete this vote or download all saved
votes. No automatic upload, tracking ID, answers or free text. Treat exports
as private: puzzle IDs reveal what was played. Keep files under ignored
`build/feedback/`. Use one browser profile per participant.

For comparison, assign the same puzzle revision and a fixed set of clues.
Ask everyone to rate each assigned clue before leaving play, including
unresolved clues. Record how many participants were invited separately.
Collect only the latest voluntary export per participant: snapshots overlap,
and different files cannot be deduplicated without participant identities.

From the repository root:

```sh
node apps/frontend/scripts/feedback-report.mjs build/feedback/*.json
```

Version 1 files contain a `votes` array. Join on puzzleId, revision
(repaired_at or created_at) and clueId, not normalized word. Inspect counts
alongside rates:

- hardRate = hard / (easy + medium + hard). Issue-only votes are not ratings.
- revealRate = withReveal / observed. A snapshot at save counts any revealed
  letter, including crossings, not hint requests for this clue. A solved
  replay preserves an earlier observation or contributes null. Zero revealed
  letters does not prove independent success.
- Missing denominators produce null. Review incorrect, unclear and typo
  reports against the exact DEX sense separately from difficulty.

These are self-selected signals, not population success rates or evidence
that a factual error occurred. Do not automatically adjust rarity or scoring.

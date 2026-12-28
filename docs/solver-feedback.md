# Solver feedback pilot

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

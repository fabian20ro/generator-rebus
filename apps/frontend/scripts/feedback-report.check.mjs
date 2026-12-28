import test from "node:test";
import assert from "node:assert/strict";
import { summarize } from "./feedback-report.mjs";

const vote = {
  puzzleId: "p", revision: "v1", clueId: "c", difficulty: "hard", issue: null,
  observation: { length: 4, revealedCells: 1 },
};
const file = (...votes) => ({ version: 1, votes });

test("report separates revisions, missing ratings and unavailable observations", () => {
  const [first, repaired] = summarize([
    file(vote, { ...vote, revision: "v2", difficulty: "medium", observation: null }),
    file({ ...vote, difficulty: null, issue: "incorrect", observation: null }),
    file({ ...vote, difficulty: "easy", observation: { length: 4, revealedCells: 0 } }),
  ]);
  assert.deepEqual(first, {
    puzzleId: "p", revision: "v1", clueId: "c", votes: 3,
    easy: 1, medium: 0, hard: 1, hardRate: 0.5,
    incorrect: 1, unclear: 0, typo: 0,
    observed: 2, withReveal: 1, revealRate: 0.5,
  });
  assert.equal(repaired.revealRate, null);
  assert.equal(repaired.medium, 1);
});

test("rejects malformed or repeated votes rather than inflating counts", () => {
  assert.throws(() => summarize([file(vote, vote)]));
  for (const invalid of [{ difficulty: "votes" }, { issue: "other" },
    { observation: { length: 1, revealedCells: 2 } }, { clueId: "" }]) {
    assert.throws(() => summarize([file({ ...vote, ...invalid })]));
  }
});

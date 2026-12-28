import type { Clue } from "../../../shared/types/puzzle";
import type { GridState } from "../grid/grid-renderer";

export function observeClue(grid: GridState, clue: Clue) {
  if (grid.isSolvedView) return null;
  let revealedCells = 0;
  for (let i = 0; i < clue.length; i++) {
    const row = clue.start_row + (clue.direction === "V" ? i : 0);
    const col = clue.start_col + (clue.direction === "H" ? i : 0);
    if (grid.revealed[row][col]) revealedCells++;
  }
  return { revealedCells, length: clue.length };
}

const KEY = "rebus:feedback:v1";

export interface Target {
  puzzleId: string;
  revision: string;
  clueId: string;
}

export interface Rating {
  difficulty: "easy" | "medium" | "hard" | null;
  issue: "unclear" | "incorrect" | "typo" | null;
  observation: ReturnType<typeof observeClue>;
}

type Vote = Target & Rating;

export function sameTarget(a: Target, b: Target) {
  return a.puzzleId === b.puzzleId && a.revision === b.revision && a.clueId === b.clueId;
}

export function readFeedback(): Vote[] {
  const rows: Vote[] = JSON.parse(localStorage.getItem(KEY) ?? "[]");
  return rows.map(({ puzzleId, revision, clueId, difficulty, issue, observation }) => ({
    puzzleId, revision, clueId, difficulty, issue,
    observation: observation && { length: observation.length, revealedCells: observation.revealedCells },
  }));
}

export function saveFeedback(target: Target, rating: Rating | null) {
  const rows = readFeedback().filter(row => !sameTarget(target, row));
  if (rating) {
    const { difficulty, issue, observation } = rating;
    rows.push({ ...target, difficulty, issue, observation });
  }
  if (rows.length) localStorage.setItem(KEY, JSON.stringify(rows));
  else localStorage.removeItem(KEY);
}

export type SharedVote = Target & Pick<Rating, "difficulty" | "issue"> & { revealed: boolean | null };
export type SendVote = (vote: SharedVote) => Promise<void>;

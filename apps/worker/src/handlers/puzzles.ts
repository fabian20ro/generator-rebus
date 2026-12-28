import { type Env } from "../shared/cors";
import { jsonResponse } from "../shared/http";
import { fetchRows, fetchPuzzleClues } from "../infra/supabase";

function validateGrid(raw: unknown, size?: unknown): void {
  if (typeof raw !== "string") throw new Error("Missing grid");
  const grid: unknown = JSON.parse(raw);
  if (!Array.isArray(grid) || !grid.length || (size !== undefined && size !== grid.length)
    || grid.some(row => !Array.isArray(row) || row.length !== grid.length)) {
    throw new Error("Invalid grid");
  }
}

function normalizeClues(clues: Array<Record<string, unknown>>) {
  return clues.map((clue) => ({
    id: clue.id,
    direction: clue.direction,
    start_row: clue.start_row,
    start_col: clue.start_col,
    length: clue.length,
    clue_number: clue.clue_number,
    definition: String(clue.definition || ""),
  }));
}

export async function handlePuzzleList(request: Request, env: Env, compact: boolean): Promise<Response> {
  const fields = compact ? "id,title" : "id,title,description";
  const url = `${env.SUPABASE_URL}/rest/v1/crossword_puzzles?published=eq.true&select=${fields},grid_size,difficulty,pass_rate,created_at,repaired_at&order=repaired_at.desc.nullslast,created_at.desc`;
  const puzzles = await fetchRows(url, env);
  if (puzzles.some(row => typeof row.id !== "string")) throw new Error("Invalid catalog");
  return jsonResponse(puzzles, request, env);
}

export async function handlePuzzleDetail(
  request: Request,
  env: Env,
  puzzleId: string,
): Promise<Response> {
  const puzzleUrl = `${env.SUPABASE_URL}/rest/v1/crossword_puzzles?id=eq.${puzzleId}&published=eq.true&select=id,title,grid_size,grid_template,difficulty,created_at,repaired_at`;
  const puzzles = await fetchRows(puzzleUrl, env);

  if (!puzzles.length) {
    return jsonResponse({ error: "Puzzle not found" }, request, env, 404);
  }

  if (puzzles[0].id !== puzzleId) throw new Error("Invalid puzzle");
  validateGrid(puzzles[0].grid_template, puzzles[0].grid_size);
  const clues = await fetchPuzzleClues(puzzleId, env);
  return jsonResponse({ puzzle: puzzles[0], clues: normalizeClues(clues) }, request, env);
}

export async function handlePuzzleSolution(
  request: Request,
  env: Env,
  puzzleId: string,
): Promise<Response> {
  const solutionUrl = `${env.SUPABASE_URL}/rest/v1/crossword_puzzles?id=eq.${puzzleId}&published=eq.true&select=grid_solution`;
  const data = await fetchRows(solutionUrl, env);

  if (!data.length) {
    return jsonResponse({ error: "Puzzle not found" }, request, env, 404);
  }

  validateGrid(data[0].grid_solution);
  return jsonResponse({ solution: data[0].grid_solution }, request, env);
}

import { cachedPuzzle } from "../infra/puzzle-cache";
import { handlePuzzleDetail } from "./puzzles";
import type { Env } from "../shared/cors";
import { jsonResponse } from "../shared/http";

const uuid = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/;

async function readVote(request: Request) {
  if (request.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase() !== "application/json") return 415;
  if (!request.body) return 400;
  const bytes = new Uint8Array(1024);
  let length = 0;
  for await (const chunk of request.body) {
    if (length + chunk.length > bytes.length) return 413;
    bytes.set(chunk, length);
    length += chunk.length;
  }
  let body;
  try {
    body = JSON.parse(new TextDecoder().decode(bytes.subarray(0, length)));
  } catch {
    return 400;
  }
  if (!body || Object.keys(body).length !== 6) return 400;
  const { puzzleId, revision, clueId, difficulty, issue, revealed } = body;
  if (typeof puzzleId !== "string" || !uuid.test(puzzleId) ||
      typeof clueId !== "string" || !uuid.test(clueId) ||
      typeof revision !== "string" || !Number.isFinite(Date.parse(revision)) ||
      ![null, "easy", "medium", "hard"].includes(difficulty) ||
      ![null, "unclear", "incorrect", "typo"].includes(issue) ||
      (!difficulty && !issue) || ![null, true, false].includes(revealed)) return 400;
  return { puzzleId, revision, clueId, difficulty, issue, revealed };
}

export async function handleFeedback(request: Request, env: Env) {
  const unavailable = () => jsonResponse({ error: "Feedback unavailable" }, request, env, 503);
  if (!env.FEEDBACK_DB || !env.FEEDBACK_LIMIT) return unavailable();
  try {
    const vote = await readVote(request);
    if (typeof vote === "number") return jsonResponse({ error: "Invalid feedback" }, request, env, vote);
    const { puzzleId, revision, clueId, difficulty, issue, revealed } = vote;
    const { success } = await env.FEEDBACK_LIMIT.limit({ key: "feedback" });
    if (!success) return jsonResponse({ error: "Try later" }, request, env, 429);

    const url = new URL("/puzzles/" + puzzleId, request.url);
    const detail = new Request(url);
    const response = await cachedPuzzle(detail, env, () => handlePuzzleDetail(detail, env, puzzleId));
    if (!response.ok) return response.status === 404
      ? jsonResponse({ error: "Unknown puzzle" }, request, env, 404) : unavailable();
    const { puzzle, clues } = await response.json<{
      puzzle: { created_at: string; repaired_at?: string }; clues: { id: string }[];
    }>();
    if ((puzzle.repaired_at || puzzle.created_at) !== revision || !clues.some(c => c.id === clueId)) {
      return jsonResponse({ error: "Outdated clue" }, request, env, 409);
    }
    await env.FEEDBACK_DB.prepare(`
      INSERT INTO feedback (puzzleId, revision, clueId, votes, easy, medium, hard,
        unclear, incorrect, typo, observed, withReveal)
      VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT (puzzleId, revision, clueId) DO UPDATE SET
        votes = votes + 1,
        easy = easy + excluded.easy, medium = medium + excluded.medium, hard = hard + excluded.hard,
        unclear = unclear + excluded.unclear, incorrect = incorrect + excluded.incorrect,
        typo = typo + excluded.typo, observed = observed + excluded.observed,
        withReveal = withReveal + excluded.withReveal
    `).bind(puzzleId, revision, clueId,
      Number(difficulty === "easy"), Number(difficulty === "medium"), Number(difficulty === "hard"),
      Number(issue === "unclear"), Number(issue === "incorrect"), Number(issue === "typo"),
      Number(revealed !== null), Number(revealed === true)).run();
    return jsonResponse({ accepted: true }, request, env, 201);
  } catch {
    return unavailable();
  }
}

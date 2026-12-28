import { cachedPuzzle } from "../infra/puzzle-cache";
import { handleHealth } from "../handlers/health";
import {
  handlePuzzleDetail,
  handlePuzzleList,
  handlePuzzleSolution,
} from "../handlers/puzzles";
import { requireEnv } from "../infra/supabase";
import { getCorsHeaders, isOriginAllowed, type Env } from "../shared/cors";
import { jsonResponse } from "../shared/http";

export async function routeRequest(
  request: Request,
  env: Env,
  ctx?: Pick<ExecutionContext, "waitUntil">,
): Promise<Response> {
  const url = new URL(request.url);
  const path = url.pathname;

  if (request.method === "OPTIONS") {
    if (!isOriginAllowed(request, env)) {
      return new Response(null, { status: 403 });
    }
    return new Response(null, { headers: getCorsHeaders(request, env) });
  }

  if (!isOriginAllowed(request, env)) {
    return jsonResponse({ error: "Forbidden" }, request, env, 403);
  }

  if (request.method !== "GET") {
    return jsonResponse({ error: "Method not allowed" }, request, env, 405);
  }

  const envError = requireEnv(env);
  if (envError) {
    return jsonResponse({ error: envError }, request, env, 500);
  }

  if (path === "/health") {
    return handleHealth(request, env);
  }

  if (path === "/puzzles") {
    const compact = url.searchParams.get("view") === "play";
    return cachedPuzzle(request, env, () => handlePuzzleList(request, env, compact), ctx, compact);
  }

  const puzzleMatch = path.match(/^\/puzzles\/([a-f0-9-]+)$/);
  if (puzzleMatch) {
    return cachedPuzzle(request, env, () => handlePuzzleDetail(request, env, puzzleMatch[1]), ctx);
  }

  const solutionMatch = path.match(/^\/puzzles\/([a-f0-9-]+)\/solution$/);
  if (solutionMatch) {
    return cachedPuzzle(request, env, () => handlePuzzleSolution(request, env, solutionMatch[1]), ctx);
  }

  return jsonResponse({ error: "Not found" }, request, env, 404);
}

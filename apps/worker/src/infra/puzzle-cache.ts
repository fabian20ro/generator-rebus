import { getCorsHeaders, type Env } from "../shared/cors";
import { jsonResponse, PUZZLE_TTL_SECONDS } from "../shared/http";

export async function cachedPuzzle(
  request: Request,
  env: Env,
  load: () => Promise<Response>,
  ctx?: Pick<ExecutionContext, "waitUntil">,
  compact = false,
): Promise<Response> {
  const read = () => load().catch(() =>
    jsonResponse({ error: "Puzzle service unavailable" }, request, env, 502)
  );
  if (typeof caches === "undefined") return read();
  const cache = caches.default;

  const url = new URL(request.url);
  const now = Date.now();
  const revision = Number(url.searchParams.get("rev"));
  const checkRepair = url.pathname !== "/puzzles" && Number.isSafeInteger(revision)
    && revision > 0 && revision <= now;
  url.search = compact ? "?view=play" : "";
  url.searchParams.set("catalog-v1", new URL(env.SUPABASE_URL).host);
  const key = new Request(url);
  const hit = await cache.match(key).catch(() => undefined);
  // A query string is not a cache key. Only a repair after the last read matters.
  const readAt = Number(hit?.headers.get("X-Read-At"));
  const remaining = PUZZLE_TTL_SECONDS - Math.ceil(Math.max(0, now - readAt) / 1000);
  if (hit && remaining > 0 && (!checkRepair || revision <= readAt)) {
    return new Response(hit.body, {
      headers: {
        ...getCorsHeaders(request, env),
        "Content-Type": "application/json",
        "Cache-Control": `public, max-age=${remaining}`,
      },
    });
  }

  const response = await read();
  if (response.status === 200) {
    const write = cache.put(key, new Response(response.clone().body, {
      headers: {
        "X-Read-At": String(now),
        "Content-Type": "application/json",
        "Cache-Control": `public, max-age=${PUZZLE_TTL_SECONDS}`,
      },
    })).catch(() => undefined);
    if (ctx) ctx.waitUntil(write);
    else await write;
  }
  return response;
}

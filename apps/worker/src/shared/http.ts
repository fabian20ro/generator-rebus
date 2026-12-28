import { getCorsHeaders, type Env } from "./cors";

export const PUZZLE_TTL_SECONDS = 180;

export function jsonResponse(
  data: unknown,
  request: Request,
  env: Env,
  status = 200,
): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      ...getCorsHeaders(request, env),
      "Content-Type": "application/json",
      "Cache-Control": status === 200 ? `public, max-age=${PUZZLE_TTL_SECONDS}` : "no-store",
    },
  });
}

/// <reference types="node" />
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, test, vi } from "vitest";

import { routeRequest } from "./router";
import type { Env } from "../shared/cors";

const env: Env = {
  SUPABASE_URL: "https://example.supabase.co",
  SUPABASE_PUBLISHABLE_KEY: "publishable-test-key",
  ALLOWED_ORIGINS: "https://app.example",
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("worker router", () => {
  test("rejects an untrusted browser origin before proxying", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await routeRequest(
      new Request("https://worker.example/puzzles", {
        headers: { Origin: "https://evil.example" },
      }),
      env,
    );

    expect(response.status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  test("uses only the publishable key and published filter for puzzle details", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify([{
        id: "00000000-0000-0000-0000-000000000001",
        title: "Test", grid_template: "[[true]]", grid_size: 1,
      }])))
      .mockResolvedValueOnce(new Response(JSON.stringify([])));
    vi.stubGlobal("fetch", fetchMock);

    const response = await routeRequest(
      new Request("https://worker.example/puzzles/00000000-0000-0000-0000-000000000001"),
      env,
    );

    expect(response.status).toBe(200);
    const [url, options] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("published=eq.true");
    expect(options.headers.apikey).toBe("publishable-test-key");
    expect(options.headers.Authorization).toBeUndefined();
  });
});

function edge() {
  const entries = new Map<string, Response>();
  const cache = {
    match: vi.fn(async (key: Request) => entries.get(key.url)?.clone()),
    put: vi.fn(async (key: Request, response: Response) => {
      entries.set(key.url, response);
    }),
  };
  vi.stubGlobal("caches", { default: cache });
  return cache;
}

const get = (path: string, origin = "https://app.example") =>
  new Request("https://worker.example" + path, { headers: { Origin: origin } });

test("one catalog read serves multiple players without sharing CORS headers", async () => {
  const cache = edge();
  const upstream = vi.fn(async () => Response.json([{ id: "abc" }]));
  vi.stubGlobal("fetch", upstream);
  const config = { ...env, ALLOWED_ORIGINS: "https://app.example,https://other.example" };
  const first = await routeRequest(get("/puzzles"), config);
  expect(await first.json()).toEqual([{ id: "abc" }]);
  const next = await routeRequest(get("/puzzles?tracking=2", "https://other.example"), config);
  expect(await next.json()).toEqual([{ id: "abc" }]);
  expect(next.headers.get("Access-Control-Allow-Origin")).toBe("https://other.example");
  expect(next.headers.get("Vary")).toBe("Origin");
  expect(upstream).toHaveBeenCalledTimes(1);
  expect(cache.put.mock.calls[0][1].headers.get("Cache-Control")).toContain("max-age=180");
  expect((await routeRequest(get("/puzzles", "https://evil.example"), config)).status).toBe(403);
  expect(cache.match).toHaveBeenCalledTimes(2);
});

test("two full sessions need four upstream reads; a repair refreshes both puzzle routes", async () => {
  edge();
  const id = "00000000-0000-0000-0000-000000000001";
  const revision = "2026-12-28T01:00:00Z";
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(Date.parse(revision) - 1000);
  let repaired_at: string | null = null;
  const upstream = vi.fn(async (url: string) => {
    if (url.includes("crossword_clue_effective")) return Response.json([{ definition: "Test" }]);
    if (url.includes("grid_solution")) return Response.json([{ grid_solution: '[["A"]]', repaired_at }]);
    return Response.json([{ id, repaired_at, grid_template: "[[true]]", grid_size: 1, title: repaired_at ? "New" : "First" }]);
  });
  vi.stubGlobal("fetch", upstream);
  const path = "/puzzles/" + id;
  for (let i = 0; i < 2; i++) {
    await routeRequest(get("/puzzles?view=play"), env);
    expect(await (await routeRequest(get(path), env)).json()).toMatchObject({ puzzle: { title: "First" } });
    expect(await (await routeRequest(get(path + "/solution"), env)).json()).toEqual({ solution: '[["A"]]' });
  }
  expect(upstream).toHaveBeenCalledTimes(4);
  expect(upstream.mock.calls.map(([url]) => url).join(" ")).not.toContain("description");
  vi.setSystemTime(Date.parse(revision) + 1000);
  repaired_at = revision;
  for (let i = 0; i < 2; i++) {
    const query = "?rev=" + Date.parse(revision);
    expect(await (await routeRequest(get(path + query), env)).json()).toMatchObject({ puzzle: { title: "New" } });
    await routeRequest(get(path + "/solution" + query), env);
  }
  expect(upstream).toHaveBeenCalledTimes(7);
});

test("failed, partial and malformed upstream replies never populate the cache", async () => {
  const cache = edge();
  const upstream = vi.fn()
    .mockResolvedValueOnce(Response.json({ message: "private detail" }, { status: 503 }))
    .mockResolvedValueOnce(Response.json([], { status: 206 }))
    .mockResolvedValueOnce(Response.json({ error: "bad shape" }))
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json([{ grid_solution: null }]))
    .mockResolvedValueOnce(Response.json([{ id: "abc", grid_template: "[[true]]", grid_size: 1 }]))
    .mockResolvedValueOnce(Response.json({ message: "private detail" }, { status: 500 }));
  vi.stubGlobal("fetch", upstream);
  for (const path of ["/puzzles", "/puzzles", "/puzzles", "/puzzles/abc", "/puzzles/abc/solution", "/puzzles/abc"]) {
    const response = await routeRequest(get(path), env);
    expect(response.ok).toBe(false);
    expect(response.headers.get("Cache-Control")).toBe("no-store");
    expect(await response.text()).not.toContain("private detail");
  }
  expect(cache.put).not.toHaveBeenCalled();
});

test("cache failures do not break play; health and preflight never touch cache", async () => {
  const cache = edge();
  cache.match.mockRejectedValue(new Error("unavailable"));
  cache.put.mockRejectedValue(new Error("full"));
  const upstream = vi.fn(async () => Response.json([]));
  vi.stubGlobal("fetch", upstream);
  expect((await routeRequest(get("/health"), env)).status).toBe(200);
  expect((await routeRequest(new Request(get("/puzzles"), { method: "OPTIONS" }), env)).ok).toBe(true);
  expect(cache.match).not.toHaveBeenCalled();
  expect(await (await routeRequest(get("/puzzles"), env)).json()).toEqual([]);
  expect(upstream).toHaveBeenCalledTimes(1);
});

test("future revisions cannot bypass a warm entry and cache writes run in waitUntil", async () => {
  edge();
  const upstream = vi.fn(async () => Response.json([{ grid_solution: '[["A"]]' }]));
  vi.stubGlobal("fetch", upstream);
  const pending: Promise<unknown>[] = [];
  const ctx = { waitUntil: (task: Promise<unknown>) => { pending.push(task); } };
  const path = "/puzzles/abc/solution";
  const first = await routeRequest(get(path), env, ctx);
  expect(await first.json()).toEqual({ solution: '[["A"]]' });
  expect(pending).toHaveLength(1);
  await Promise.all(pending);
  await routeRequest(get(path + "?rev=9999999999999"), env, ctx);
  expect(upstream).toHaveBeenCalledTimes(1);
  await routeRequest(get(path), { ...env, SUPABASE_URL: "https://other.supabase.co" });
  expect(upstream).toHaveBeenCalledTimes(2);
});

test("browser freshness on a hit is limited to the remaining edge lifetime", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  edge();
  vi.stubGlobal("fetch", vi.fn(async () => Response.json([])));
  await routeRequest(get("/puzzles"), env);
  vi.setSystemTime(Date.now() + 120_000);
  const hit = await routeRequest(get("/puzzles"), env);
  expect(hit.headers.get("Cache-Control")).toBe("public, max-age=60");
  expect(hit.headers.has("X-Read-At")).toBe(false);
});

test("the legacy quality audit and player catalog cannot reuse each other's payload", async () => {
  edge();
  const upstream = vi.fn(async (url: string) => Response.json([
    url.includes("description") ? { id: "abc", description: "Scor rebus: 7/10" } : { id: "abc" },
  ]));
  vi.stubGlobal("fetch", upstream);
  for (let i = 0; i < 2; i++) {
    expect(await (await routeRequest(get("/puzzles?view=play"), env)).json()).toEqual([{ id: "abc" }]);
    expect(await (await routeRequest(get("/puzzles"), env)).json()).toEqual([
      { id: "abc", description: "Scor rebus: 7/10" },
    ]);
  }
  expect(upstream).toHaveBeenCalledTimes(2);
});

test("unpublishing after expiry drops the cached solution and does not cache a 404", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  const cache = edge();
  const upstream = vi.fn()
    .mockResolvedValueOnce(Response.json([{ grid_solution: '[["A"]]' }]))
    .mockResolvedValueOnce(Response.json([]))
    .mockResolvedValueOnce(Response.json([{ grid_solution: '[["B"]]' }]));
  vi.stubGlobal("fetch", upstream);
  const request = get("/puzzles/abc/solution");
  expect((await routeRequest(request, env)).status).toBe(200);
  vi.setSystemTime(Date.now() + 180_000);
  expect((await routeRequest(request, env)).status).toBe(404);
  expect(await (await routeRequest(request, env)).json()).toEqual({ solution: '[["B"]]' });
  expect(cache.put).toHaveBeenCalledTimes(2);
});

test("unusable grids and solutions never become shared hits", async () => {
  const cache = edge();
  vi.stubGlobal("fetch", vi.fn(async () => Response.json([
    { id: "abc", grid_template: "bad", grid_solution: "null" },
  ])));
  for (const path of ["/puzzles/abc", "/puzzles/abc/solution"]) {
    expect((await routeRequest(get(path), env)).status).toBe(502);
  }
  expect(cache.put).not.toHaveBeenCalled();
});

const vote = {
  puzzleId: "00000000-0000-0000-0000-000000000001",
  clueId: "00000000-0000-0000-0000-000000000002",
  revision: "2026-01-01T00:00:00Z",
  difficulty: "hard", issue: null, revealed: false,
};

function post(body: unknown = vote, origin = "https://app.example") {
  return new Request("https://worker.example/feedback", {
    method: "POST", headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

test("feedback requires an approved origin and configured storage", async () => {
  const preflight = await routeRequest(new Request(post().url, { method: "OPTIONS", headers: post().headers }), env);
  expect(preflight.headers.get("Access-Control-Allow-Methods")).toContain("POST");
  expect((await routeRequest(post(vote, ""), env)).status).toBe(403);
  expect((await routeRequest(post(vote, "https://other.example"), env)).status).toBe(403);
  expect((await routeRequest(post(), env)).status).toBe(503);
  expect((await routeRequest(get("/feedback"), env)).status).toBe(405);
});

function feedbackSetup() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync("migrations/0001_feedback.sql", "utf8"));
  const limit = vi.fn(async () => ({ success: true }));
  const config: Env = {
    ...env, FEEDBACK_LIMIT: { limit },
    FEEDBACK_DB: {
      prepare: (sql: string) => ({
        bind: (...args: string[]) => ({ run: async () => db.prepare(sql).run(...args) }),
      }),
    } as unknown as D1Database,
  };
  edge();
  const upstream = vi.fn(async (url: string) => Response.json(url.includes("crossword_puzzles")
    ? [{ id: vote.puzzleId, grid_template: "[[true]]", created_at: vote.revision }]
    : [{ id: vote.clueId }]));
  vi.stubGlobal("fetch", upstream);
  return { config, db, upstream, limit };
}

test("two anonymous votes update one report row using the warm published detail", async () => {
  const { config, db, upstream } = feedbackSetup();
  const detail = await routeRequest(get("/puzzles/" + vote.puzzleId), config);
  expect(detail.headers.get("X-Feedback")).toBe("enabled");
  for (const body of [vote, { ...vote, difficulty: null, issue: "incorrect", revealed: null }]) {
    const response = await routeRequest(post(body), config);
    expect(response.status).toBe(201);
    expect(response.headers.get("Cache-Control")).toBe("no-store");
  }
  expect(upstream).toHaveBeenCalledTimes(2);
  expect(db.prepare("SELECT * FROM feedback_report").all()).toEqual([{
    puzzleId: vote.puzzleId, revision: vote.revision, clueId: vote.clueId,
    votes: 2, easy: 0, medium: 0, hard: 1, hardRate: 1,
    unclear: 0, incorrect: 1, typo: 0, observed: 1, withReveal: 0, revealRate: 0,
  }]);
});

test("rejects extra fields, malformed bodies and throttled submissions before upstream reads", async () => {
  const { config, upstream, limit } = feedbackSetup();
  for (const body of [null, { ...vote, email: "private" }, { ...vote, difficulty: "other" },
    { ...vote, difficulty: null }, { ...vote, revealed: 1 }, { ...vote, puzzleId: "fake" }]) {
    expect((await routeRequest(post(body), config)).status).toBe(400);
  }
  expect((await routeRequest(post("x".repeat(1024)), config)).status).toBe(413);
  const wrongType = post();
  wrongType.headers.set("Content-Type", "text/plain");
  expect((await routeRequest(wrongType, config)).status).toBe(415);
  limit.mockResolvedValue({ success: false });
  expect((await routeRequest(post(), config)).status).toBe(429);
  expect(upstream).not.toHaveBeenCalled();
});

test("unknown clue or stale revision cannot create rows; internal failures stay private", async () => {
  const { config, db } = feedbackSetup();
  for (const body of [{ ...vote, clueId: vote.puzzleId }, { ...vote, revision: "2025-01-01T00:00:00Z" }]) {
    expect((await routeRequest(post(body), config)).status).toBe(409);
  }
  expect(db.prepare("SELECT * FROM feedback").all()).toEqual([]);
  db.close();
  const response = await routeRequest(post(), config);
  expect(response.status).toBe(503);
  expect(await response.json()).toEqual({ error: "Feedback unavailable" });
});

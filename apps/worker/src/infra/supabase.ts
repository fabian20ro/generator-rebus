import type { Env } from "../shared/cors";

export function requireEnv(env: Env): string | null {
  if (!env.SUPABASE_URL) return "Missing SUPABASE_URL";
  if (!env.SUPABASE_PUBLISHABLE_KEY) return "Missing SUPABASE_PUBLISHABLE_KEY";
  return null;
}

export async function fetchRows(url: string, env: Env): Promise<Record<string, unknown>[]> {
  const response = await fetch(url, { headers: { apikey: env.SUPABASE_PUBLISHABLE_KEY } });
  if (response.status !== 200) throw new Error("Supabase read failed");
  const rows = await response.json();
  if (!Array.isArray(rows) || rows.some(row => !row || typeof row !== "object" || Array.isArray(row))) {
    throw new Error("Invalid rows");
  }
  return rows;
}

export async function fetchPuzzleClues(puzzleId: string, env: Env): Promise<Array<Record<string, unknown>>> {
  const cluesUrl =
    `${env.SUPABASE_URL}/rest/v1/crossword_clue_effective?puzzle_id=eq.${puzzleId}` +
    `&select=id,direction,start_row,start_col,length,clue_number,definition&order=direction,clue_number`;
  return fetchRows(cluesUrl, env);
}

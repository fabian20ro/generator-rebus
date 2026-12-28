/** @jest-environment jsdom */

import { renderHighlights, renderPuzzleList } from "./puzzle-selector";
import { derivePuzzleState, type PuzzleTabItem } from "../gamification/puzzle-status";

describe("puzzle selector", () => {
  test("renders remote puzzle text without interpreting markup", () => {
    const container = document.createElement("div");
    const puzzle = {
      id: "p1",
      title: '<img src=x onerror="window.__xss=1">',
      description: "Scor rebus: 2/10 | Modele: test",
      theme: "<script>window.__xss=1</script>",
      grid_size: 7,
      difficulty: 3,
      created_at: "2026-07-21T00:00:00Z",
    } as PuzzleTabItem;

    renderPuzzleList(container, [puzzle], () => undefined, "available");

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("h3")?.textContent).toBe(puzzle.title);
    expect(container.querySelector(".puzzle-card__theme")?.textContent).toBe(puzzle.theme);
    expect(container.textContent).not.toMatch(/Scor rebus|Modele|Actualizat/);
    expect(container.textContent).toContain("7×7");
  });
});

test("keeps personal progress dates but hides generation details", () => {
  const container = document.createElement("div");
  const puzzle = {
    title: "Test", grid_size: 9, description: "Modele: test",
    savedAt: "2026-07-21T00:00:00Z", solvedAt: "2026-07-22T00:00:00Z",
  } as PuzzleTabItem;
  renderPuzzleList(container, [puzzle], () => undefined, "in_progress");
  expect(container.textContent).toContain("Salvat:");
  renderPuzzleList(container, [puzzle], () => undefined, "solved");
  expect(container.textContent).toContain("Rezolvat:");
  expect(container.textContent).not.toMatch(/Modele|Actualizat/);
});

function puzzle(id: string, size: number, rate = 0.6) {
  return {
    id, title: id, grid_size: size, difficulty: 3, theme: "",
    created_at: "2026-01-01", pass_rate: rate,
  };
}

const player = { puzzlesSolved: [], totalPoints: 500, createdAt: "2026-01-01" };

test("first game starts with the smallest unlocked size, not the newest large puzzle", () => {
  const state = derivePuzzleState([
    puzzle("Ocean", 15), puzzle("Parc", 7), puzzle("Lac", 7, 0.9),
  ], player, new Map());
  const container = document.createElement("section");
  const open = jest.fn();
  renderHighlights(container, state, open);
  const first = container.querySelector("button")!;
  expect(first.textContent).toContain("Începe aici");
  expect(first.textContent).toContain("7×7");
  first.click();
  expect(open).toHaveBeenCalledWith("Lac");
});

test("resume opens the most recent unfinished game and counts only writable cells", () => {
  const progress = (savedAt: string) => ({
    cells: [["A", "#"], [null, "C"]], savedAt, pencilCells: [], hintsUsed: 0, elapsedSeconds: 30,
  });
  const state = derivePuzzleState([
    puzzle("Vechi", 2), puzzle("Nou", 2), puzzle("Liber", 7),
  ], player, new Map([
    ["Vechi", progress("2026-03-01")], ["Nou", progress("2026-03-02")],
  ]));
  const container = document.createElement("section");
  const open = jest.fn();
  renderHighlights(container, state, open);
  const first = container.querySelector("button")!;
  expect(first.textContent).toContain("Continuă");
  expect(first.textContent).toContain("2 din 3");
  expect(container.textContent).not.toContain("Începe aici");
  first.click();
  expect(open).toHaveBeenCalledWith("Nou");
});

test("Bucharest midnight rotates a common daily grid, never a locked or duplicate pick", () => {
  const puzzles = [puzzle("Mic", 7), puzzle("Nord", 8), puzzle("Sud", 8), puzzle("Est", 8), puzzle("Blocat", 8, 0.1)];
  const container = document.createElement("section");
  function daily(when: string, reverse = false) {
    const state = derivePuzzleState(reverse ? [...puzzles].reverse() : puzzles, player, new Map());
    renderHighlights(container, state, jest.fn(), new Date(when));
    const picks = container.querySelectorAll("button");
    expect(picks).toHaveLength(2);
    expect(picks[1].textContent).toContain("Rebusul zilei");
    expect(picks[1].textContent).not.toMatch(/Mic|Blocat/);
    return picks[1].textContent;
  }
  const today = daily("2026-07-01T20:59:00Z");
  expect(daily("2026-07-01T12:00:00Z", true)).toBe(today);
  expect(daily("2026-07-01T21:00:00Z")).not.toBe(today);
  renderHighlights(container, derivePuzzleState([puzzles[0]], player, new Map()), jest.fn());
  expect(container.querySelectorAll("button")).toHaveLength(1);
});

test("featured games are not repeated in the default list and a solved daily stays solved", () => {
  const games = [puzzle("Mic", 7), puzzle("Lung", 12)];
  const container = document.createElement("section");
  const featured = renderHighlights(container, derivePuzzleState(games, player, new Map()), jest.fn());
  expect(featured).toEqual(new Set(["Mic", "Lung"]));
  const solved = {
    ...player, puzzlesSolved: [{
      puzzleId: "Lung", completedAt: "2026-03-01", gridSize: 12, difficulty: 3,
      timeSeconds: 30, hintsUsed: 0, pointsEarned: 100, pointsSpent: 0,
    }],
  };
  renderHighlights(container, derivePuzzleState(games, solved, new Map()), jest.fn());
  expect(container.textContent).toContain("Rebusul zilei · Rezolvat");
  expect(container.textContent).not.toContain("Începe aici");
});

test("equal scores and timestamps never promote a locked puzzle, even in reverse API order", () => {
  const games = ["D", "C", "B", "A"].map(id => puzzle(id, 7));
  const state = derivePuzzleState(games, player, new Map());
  const container = document.createElement("section");
  const featured = renderHighlights(container, state, jest.fn(), new Date("2026-01-01"));
  expect(state.visibleAvailable.map(p => p.id)).toEqual(["A", "B", "C"]);
  expect(featured.has("D")).toBe(false);
});

test("a daily game in progress has one resume action, not two cards", () => {
  const games = [puzzle("Mic", 7), puzzle("Lung", 12)];
  const container = document.createElement("section");
  const progress = { cells: [["A"]], savedAt: "2026-03-01", pencilCells: [], hintsUsed: 0, elapsedSeconds: 30 };
  const state = derivePuzzleState(games, player, new Map([["Lung", progress]]));
  renderHighlights(container, state, jest.fn());
  expect(container.querySelectorAll("button")).toHaveLength(1);
  expect(container.textContent).toContain("Continuă · Rebusul zilei");
});

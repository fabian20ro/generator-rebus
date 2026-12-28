/** @jest-environment jsdom */
import { renderDefinitionBar } from "./definition-bar";
import { createGridState } from "../grid/grid-renderer";
import { observeClue, saveFeedback, readFeedback } from "./feedback";

const clue = { id: "c", definition: "Locuință", start_row: 0, start_col: 1,
  direction: "V" as const, length: 2, clue_number: 2 };

test("counts only revealed cells on this answer, never solved-view hydration", () => {
  const grid = createGridState(2, [[true,true],[true,true]], [clue]);
  grid.revealed = [[true,false],[false,true]];
  expect(observeClue(grid, clue)).toEqual({ revealedCells: 1, length: 2 });
  grid.isSolvedView = true;
  expect(observeClue(grid, clue)).toBeNull();
});

const target = { puzzleId: "p", revision: "v1", clueId: "c" };
const rating = { difficulty: "hard" as const, issue: null, observation: null };

beforeEach(() => {
  localStorage.clear();
  document.body.replaceChildren();
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.dispatchEvent(new Event("close")); };
});

test("one editable, removable vote per clue revision; whitelist export fields", () => {
  saveFeedback(target, rating);
  const updated = { ...rating, difficulty: null, issue: "incorrect" as const, answer: "secret" };
  saveFeedback(target, updated);
  expect(readFeedback()).toEqual([{ ...target, difficulty: null, issue: "incorrect", observation: null }]);
  const repaired = { ...target, revision: "v2" };
  saveFeedback(repaired, rating);
  saveFeedback(target, null);
  expect(readFeedback()).toEqual([{ ...repaired, ...rating }]);
});

test("active definition opens a local vote; editing in review retains observed help", () => {
  const grid = createGridState(2, [[true,true],[true,true]], [clue]);
  grid.activeRow = 0;
  grid.activeCol = 1;
  grid.activeDirection = "V";
  const bar = document.createElement("div");
  renderDefinitionBar(bar, grid, { puzzleId: "p", revision: "v1" });
  const open = () => {
    bar.querySelector("button")!.click();
    return document.querySelector("dialog")!;
  };
  const dialog = open();
  expect(dialog.textContent).toContain(clue.definition);
  dialog.querySelector<HTMLSelectElement>("select")!.value = "hard";
  dialog.querySelector<HTMLButtonElement>("[type=submit]")!.click();
  grid.isSolvedView = true;
  const review = open();
  expect(review.querySelector("select")!.value).toBe("hard");
  review.querySelector("select")!.value = "easy";
  review.querySelector<HTMLButtonElement>("[type=submit]")!.click();
  expect(readFeedback()).toEqual([{ ...target, difficulty: "easy", issue: null,
    observation: { length: 2, revealedCells: 0 } }]);
});

test("only explicit send shares this vote; failures preserve it locally and success prevents repeat", async () => {
  const grid = createGridState(2, [[true,true],[true,true]], [clue]);
  grid.activeRow = 0;
  grid.activeCol = 1;
  grid.activeDirection = "V";
  grid.revealed[0][1] = true;
  const bar = document.createElement("div");
  const send = jest.fn().mockRejectedValueOnce(new Error()).mockResolvedValue(undefined);
  const open = () => {
    renderDefinitionBar(bar, grid, { puzzleId: "p", revision: "v1" }, send);
    bar.querySelector("button")!.click();
    return document.querySelector("dialog")!;
  };
  const dialog = open();
  dialog.querySelector("select")!.value = "hard";
  dialog.querySelector<HTMLButtonElement>("[type=submit]")!.click();
  expect(send).not.toHaveBeenCalled();
  saveFeedback(target, null);
  const review = open();
  review.querySelector("select")!.value = "hard";
  const button = review.querySelector<HTMLButtonElement>("[name=share]")!;
  button.click();
  button.click();
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(send.mock.calls).toEqual([[{ ...target, difficulty: "hard", issue: null, revealed: true }]]);
  expect(review.querySelector("[role=alert]")!.textContent).toContain("local");
  expect(review.querySelector<HTMLButtonElement>("[name=download]")!.hidden).toBe(false);
  expect(readFeedback()[0].difficulty).toBe("hard");
  button.click();
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(open().querySelector<HTMLButtonElement>("[name=share]")!.hidden).toBe(true);
});

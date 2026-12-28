/** @jest-environment jsdom */

import { showTutorialIfNeeded } from "./tutorial";

beforeEach(() => {
  localStorage.clear();
  document.body.innerHTML = '<div id="app"></div>';
});

test("walks through four steps and remembers dismissal", () => {
  showTutorialIfNeeded();
  for (let step = 1; step <= 4; step++) {
    const dialog = document.querySelector('[role="dialog"]')!;
    expect(dialog).not.toBeNull();
    expect(dialog.textContent).toContain(`${step} / 4`);
    const action = dialog.querySelector<HTMLButtonElement>(".tutorial-btn:not(.btn-secondary)")!;
    expect(action.textContent).toBe(step === 4 ? "Închide" : "Următorul");
    expect(document.activeElement).toBe(action);
    action.click();
  }
  showTutorialIfNeeded();
  expect(document.querySelector('[role="dialog"]')).toBeNull();
});

test("Escape returns control to the catalog", () => {
  const app = document.getElementById("app")!;
  showTutorialIfNeeded();
  expect(app.inert).toBe(true);
  document.activeElement!.dispatchEvent(new KeyboardEvent("keydown", {
    key: "Escape", bubbles: true,
  }));
  expect(app.inert).toBe(false);
  expect(document.querySelector('[role="dialog"]')).toBeNull();
});

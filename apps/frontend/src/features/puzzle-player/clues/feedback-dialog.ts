import { showToast } from "../../../shared/ui/toast";
import type { Clue } from "../../../shared/types/puzzle";
import type { GridState } from "../grid/grid-renderer";
import { observeClue, readFeedback, sameTarget, saveFeedback, type SendVote, type Rating, type Target } from "./feedback";

export function showFeedback(target: Target, clue: Clue, grid: GridState, send?: SendVote) {
  const dialog = document.createElement("dialog");
  dialog.className = "clue-feedback";
  dialog.setAttribute("aria-labelledby", "feedback-heading");
  dialog.innerHTML = `
    <form>
      <h2 id="feedback-heading">Cum ți s-a părut definiția?</h2>
      <q></q>
      <label>Dificultate
        <select name="difficulty">
          <option value="">Nu evaluez</option>
          <option value="easy">Ușoară</option>
          <option value="medium">Potrivită</option>
          <option value="hard">Grea</option>
        </select>
      </label>
      <label>Ai observat o problemă?
        <select name="issue">
          <option value="">Nu semnalez nimic</option>
          <option value="unclear">Formulare neclară</option>
          <option value="incorrect">Sens greșit</option>
          <option value="typo">Greșeală de scriere</option>
        </select>
      </label>
      <small></small>
      <div role="alert"></div>
      <button class="btn" type="submit">Salvează pe dispozitiv</button>
      <small id="sharing" hidden></small>
      <button type="button" name="share" aria-describedby="sharing" hidden>Salvează și trimite anonim</button>
      <button type="button" name="removeVote">Șterge evaluarea locală</button>
      <button type="button" name="download">Exportă toate evaluările (JSON)</button>
      <button type="button" name="cancel">Închide</button>
    </form>`;
  dialog.querySelector("q")!.textContent = clue.definition;
  const form = dialog.querySelector("form")!;
  const difficulty = form.querySelector<HTMLSelectElement>("[name=difficulty]")!;
  const issue = form.querySelector<HTMLSelectElement>("[name=issue]")!;
  const error = form.querySelector("[role=alert]")!;
  const remove = form.querySelector<HTMLButtonElement>("[name=removeVote]")!;
  const download = form.querySelector<HTMLButtonElement>("[name=download]")!;
  document.body.append(dialog);
  dialog.onclose = () => dialog.remove();
  form.querySelector<HTMLButtonElement>("[name=cancel]")!.onclick = () => dialog.close();
  dialog.showModal();
  try {
    let votes = readFeedback();
    const previous = votes.find(row => sameTarget(row, target));
    difficulty.value = previous?.difficulty ?? "";
    issue.value = previous?.issue ?? "";
    remove.hidden = !previous;
    download.hidden = !votes.length;
    const observation = observeClue(grid, clue) ?? previous?.observation ?? null;
    dialog.querySelector("small")!.textContent =
      "Nimic nu se trimite automat. " +
      (observation ? `Litere dezvăluite, inclusiv la intersecții: ${observation.revealedCells}/${observation.length}.` : "");
    download.onclick = () => {
      const link = document.createElement("a");
      link.download = "evaluari-rebus.json";
      link.href = URL.createObjectURL(new Blob([JSON.stringify({ version: 1, votes })], { type: "application/json" }));
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    function commit(value: Rating | null) {
      try {
        saveFeedback(target, value);
        dialog.close();
        showToast(value ? "Evaluare salvată local. Redeschide pentru export." : "Evaluare ștearsă.");
      } catch {
        error.textContent = "Nu am putut salva modificarea pe dispozitiv.";
      }
    }
    remove.onclick = () => commit(null);
    const sharing = dialog.querySelector<HTMLElement>("#sharing")!;
    const share = form.querySelector<HTMLButtonElement>("[name=share]")!;
    const key = "rebus:sent:" + JSON.stringify([target.puzzleId, target.revision, target.clueId]);
    if (send) {
      sharing.hidden = false;
      share.hidden = !!localStorage.getItem(key);
      sharing.textContent = share.hidden
        ? "Ai trimis deja evaluarea. Modificările sunt doar locale."
        : "Opțional: trimite doar votul de aici, identificatorii grilei și definiției, versiunea și dacă au fost dezvăluite litere. Votul intră în statistici și nu poate fi retras.";
    }
    function selected(): Rating | undefined {
      if (!difficulty.value && !issue.value) {
        error.textContent = "Alege o dificultate sau semnalează o problemă.";
        return;
      }
      return {
        difficulty: (difficulty.value || null) as Rating["difficulty"],
        issue: (issue.value || null) as Rating["issue"],
        observation,
      };
    }
    form.onsubmit = event => {
      event.preventDefault();
      const value = selected();
      if (value) commit(value);
    };
    share.onclick = async () => {
      const value = selected();
      if (!send || !value || share.hidden || share.disabled) return;
      try {
        if (localStorage.getItem(key)) {
          share.hidden = true;
          error.textContent = "Evaluarea a fost deja trimisă.";
          return;
        }
        saveFeedback(target, value);
        votes = readFeedback();
        download.hidden = remove.hidden = false;
      } catch {
        error.textContent = "Salvarea locală a eșuat. Nu am trimis evaluarea.";
        return;
      }
      const controls = form.querySelectorAll<HTMLButtonElement | HTMLSelectElement>("button, select");
      controls.forEach(control => control.disabled = true);
      dialog.oncancel = event => event.preventDefault();
      error.textContent = "Se trimite…";
      try {
        await send({
          puzzleId: target.puzzleId, revision: target.revision, clueId: target.clueId,
          difficulty: value.difficulty, issue: value.issue,
          revealed: observation ? observation.revealedCells > 0 : null,
        });
      } catch {
        error.textContent = "Salvat local. Trimiterea nu a fost confirmată.";
        return;
      } finally {
        controls.forEach(control => control.disabled = false);
        dialog.oncancel = null;
      }
      try {
        localStorage.setItem(key, "1");
      } catch {
        showToast("Vot primit, dar nu am putut marca trimiterea local.", "warning");
        dialog.close();
        return;
      }
      dialog.close();
      showToast("Mulțumim! Votul a fost inclus în statistici.");
    };
  } catch {
    form.querySelectorAll("button:not([name=cancel]),select").forEach(control => control.setAttribute("disabled", ""));
    error.textContent = "Evaluările locale nu sunt disponibile.";
  }
}

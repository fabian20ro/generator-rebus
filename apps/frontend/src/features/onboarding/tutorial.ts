/**
 * Tutorial / onboarding overlay for first-time users.
 * Shows 4 steps explaining the game, then sets a localStorage flag.
 */

const TUTORIAL_KEY = "rebus_tutorial_seen";

interface TutorialStep {
  title: string;
  description: string;
}

const steps: TutorialStep[] = [
  {
    title: "Bine ai venit la Rebus!",
    description: "Alege o grilă și completează cuvintele folosind definițiile. Literele de la intersecții te ajută să găsești răspunsurile.",
  },
  {
    title: "Alege dimensiunea",
    description: "Pentru început, încearcă o grilă de 7×7. Dacă iei o pauză, poți continua pe același dispozitiv.",
  },
  {
    title: "Completează grila",
    description: "Apasă pe o căsuță și scrie răspunsul. Schimbă direcția cu butonul cu săgeți sau cu tasta Enter.",
  },
  {
    title: "Folosește indiciile",
    description: "Poți verifica răspunsurile sau dezvălui o literă ori un cuvânt. Costul în puncte apare pe fiecare buton.",
  },
];

export function showTutorialIfNeeded(): void {
  try {
    if (localStorage.getItem(TUTORIAL_KEY)) return;
  } catch {
    return; // localStorage unavailable
  }

  const app = document.getElementById("app");
  if (app) app.inert = true;
  let currentStep = 0;

  const overlay = document.createElement("div");
  overlay.className = "tutorial-overlay";

  function render(): void {
    const step = steps[currentStep];
    const isLast = currentStep === steps.length - 1;

    overlay.innerHTML = `
      <div class="tutorial-card" role="dialog" aria-modal="true" aria-labelledby="tutorial-title">
        <div class="tutorial-step">${currentStep + 1} / ${steps.length}</div>
        <h2 id="tutorial-title" class="tutorial-title">${step.title}</h2>
        <p class="tutorial-description">${step.description}</p>
        <div class="tutorial-actions">
          ${
            isLast
              ? `<button class="btn tutorial-btn" data-action="close">Închide</button>`
              : `<button class="btn btn-secondary tutorial-btn" data-action="close">Închide</button>
                 <button class="btn tutorial-btn" data-action="next">Următorul</button>`
          }
        </div>
      </div>
    `;
    overlay.querySelector<HTMLButtonElement>(".tutorial-btn:not(.btn-secondary)")!.focus();
  }

  function closeTutorial(): void {
    overlay.remove();
    if (app) app.inert = false;
    try {
      localStorage.setItem(TUTORIAL_KEY, "1");
    } catch {
      // ignore
    }
  }

  overlay.addEventListener("click", (e) => {
    const btn = (e.target as HTMLElement).closest("[data-action]") as HTMLElement | null;
    if (!btn) return;
    const action = btn.dataset.action;
    if (action === "close") {
      closeTutorial();
    } else if (action === "next") {
      currentStep++;
      render();
    }
  });

  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeTutorial();
  });
  document.body.appendChild(overlay);
  render();
}

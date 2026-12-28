import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export function summarize(files) {
  const groups = new Map();
  for (const file of files) {
    if (file.version !== 1 || !Array.isArray(file.votes)) throw Error("Invalid feedback file");
    const seen = new Set();
    for (const { puzzleId, revision, clueId, difficulty, issue, observation } of file.votes) {
      if (![puzzleId, revision, clueId].every(value => typeof value === "string" && value.trim()) ||
          ![null, "easy", "medium", "hard"].includes(difficulty) ||
          ![null, "incorrect", "unclear", "typo"].includes(issue) ||
          (!difficulty && !issue)) throw Error("Invalid feedback vote");
      if (observation !== null) {
        const { length, revealedCells } = observation;
        if (!Number.isSafeInteger(length) || length < 1 || !Number.isSafeInteger(revealedCells) ||
            revealedCells < 0 || revealedCells > length) throw Error("Invalid reveal count");
      }
      const key = JSON.stringify([puzzleId, revision, clueId]);
      if (seen.has(key)) throw Error("Duplicate vote in file");
      seen.add(key);
      const group = groups.get(key) ?? {
        puzzleId, revision, clueId, votes: 0,
        easy: 0, medium: 0, hard: 0, incorrect: 0, unclear: 0, typo: 0,
        observed: 0, withReveal: 0,
      };
      group.votes++;
      if (difficulty) group[difficulty]++;
      if (issue) group[issue]++;
      if (observation) {
        group.observed++;
        if (observation.revealedCells > 0) group.withReveal++;
      }
      groups.set(key, group);
    }
  }
  return Array.from(groups.values(), group => {
    const rated = group.easy + group.medium + group.hard;
    return {
      ...group,
      hardRate: rated ? group.hard / rated : null,
      revealRate: group.observed ? group.withReveal / group.observed : null,
    };
  });
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const paths = process.argv.slice(2);
  if (!paths.length) throw Error("Usage: node feedback-report.mjs <export.json> ...");
  if (new Set(paths).size !== paths.length) throw Error("Repeated feedback file");
  const files = paths.map(path => JSON.parse(readFileSync(path, "utf8")));
  console.log(JSON.stringify(summarize(files), null, 2));
}

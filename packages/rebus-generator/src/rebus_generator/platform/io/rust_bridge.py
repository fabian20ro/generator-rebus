"""Rust phase-1 bridge for crossword generation."""

import json
import random
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from rebus_generator.domain.answer_supply import augment_word_rows_for_answer_supply
from rebus_generator.platform.io.markdown_io import write_filled_grid
from rebus_generator.domain.quality import QualityReport
from rebus_generator.platform.io.runtime_logging import audit, log
from rebus_generator.domain.crossing_selection import select_grid
from rebus_generator.platform.io.loc6 import prepare_words
from rebus_generator.domain.slot_extractor import duplicate_answer

@dataclass
class Candidate:
    score: float
    report: QualityReport
    template: list[list[bool]]
    markdown: str
    metadata: dict[str, list[dict]] = field(default_factory=dict)
    stats: dict[str, object] = field(default_factory=dict)


REPO_ROOT = Path(__file__).resolve().parents[6]
RUST_ENGINE_BINARY = (
    REPO_ROOT / "engines" / "crossword-engine" / "target" / "release" / "crossword_phase1"
)
RUST_ENGINE_DEBUG_BINARY = (
    REPO_ROOT / "engines" / "crossword-engine" / "target" / "debug" / "crossword_phase1"
)
RUST_PROFILE_BINARY = (
    REPO_ROOT / "engines" / "crossword-engine" / "target" / "release" / "crossword_dictionary_profile"
)
RUST_PROFILE_DEBUG_BINARY = (
    REPO_ROOT / "engines" / "crossword-engine" / "target" / "debug" / "crossword_dictionary_profile"
)


def _load_words(words_path: Path) -> list[dict]:
    path = prepare_words(words_path)
    rows = json.loads(path.read_bytes())
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"Expected nonempty dictionary: {path}")
    seen = {}
    for row in rows:
        key = row["normalized"]
        if not key or seen.setdefault(key, row) != row:
            raise ValueError(f"Incompatible variants for {key}")
    return list(seen.values())


def _metadata_by_word(raw_words: list[dict]) -> dict[str, list[dict]]:
    metadata: dict[str, list[dict]] = {}
    for word in raw_words:
        normalized = word.get("normalized", "")
        if not normalized:
            continue
        metadata.setdefault(normalized, []).append(word)
    return metadata


def _normalize_metadata_pool(
    metadata: dict[str, dict] | dict[str, list[dict]] | None,
) -> dict[str, list[dict]]:
    if not metadata:
        return {}
    normalized: dict[str, list[dict]] = {}
    for word, value in metadata.items():
        if isinstance(value, list):
            normalized[word] = [dict(entry) for entry in value]
        else:
            normalized[word] = [dict(value)]
    return normalized


def _merge_metadata_pools(*pools: dict[str, list[dict]]) -> dict[str, list[dict]]:
    merged: dict[str, list[dict]] = {}
    for pool in pools:
        for word, entries in pool.items():
            merged.setdefault(word, [])
            seen = {
                (
                    entry.get("original", ""),
                    entry.get("word_type", ""),
                    entry.get("source", ""),
                )
                for entry in merged[word]
            }
            for entry in entries:
                key = (
                    entry.get("original", ""),
                    entry.get("word_type", ""),
                    entry.get("source", ""),
                )
                if key in seen:
                    continue
                seen.add(key)
                merged[word].append(dict(entry))
    return merged


def _materialize_augmented_words(words_path: Path, raw_words: list[dict]) -> tuple[Path, list[dict]]:
    if raw_words and raw_words[0].get("source") == "loc6":
        return prepare_words(words_path), raw_words
    augmented = augment_word_rows_for_answer_supply(raw_words)
    if len(augmented) == len(raw_words) and all(
        float(row.get("clue_support_score") or 0.0) <= 0.0 for row in augmented
    ):
        return words_path, raw_words
    output_path = words_path.with_name(f"{words_path.stem}.answer_supply.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(augmented, ensure_ascii=False, indent=2)
    if not output_path.exists() or output_path.read_text(encoding="utf-8") != payload:
        output_path.write_text(payload, encoding="utf-8")
    return output_path, augmented


def _dictionary_profile_path(words_path: Path) -> Path:
    return words_path.with_name(f"{words_path.stem}.profile.json")


def _rust_binary_path() -> Path:
    if RUST_ENGINE_BINARY.exists():
        return RUST_ENGINE_BINARY
    if RUST_ENGINE_DEBUG_BINARY.exists():
        return RUST_ENGINE_DEBUG_BINARY
    raise RuntimeError(
        "Rust phase-1 binary missing. Run `run_all.sh` or "
        "`cargo build --release --manifest-path engines/crossword-engine/Cargo.toml` first."
    )


def _rust_profile_binary_path() -> Path:
    if RUST_PROFILE_BINARY.exists():
        return RUST_PROFILE_BINARY
    if RUST_PROFILE_DEBUG_BINARY.exists():
        return RUST_PROFILE_DEBUG_BINARY
    raise RuntimeError(
        "Rust dictionary-profile binary missing. Run `run_all.sh` or "
        "`cargo build --release --manifest-path engines/crossword-engine/Cargo.toml` first."
    )


def rebuild_dictionary_profile(words_path: Path) -> Path:
    words_path = prepare_words(words_path)
    if not words_path.is_file():
        raise FileNotFoundError(words_path)
    output_path = _dictionary_profile_path(words_path)
    result = subprocess.run(
        [
            str(_rust_profile_binary_path()),
            "--words",
            str(words_path),
            "--output",
            str(output_path),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stderr:
        log(result.stderr.rstrip("\n"))
    if result.returncode != 0:
        raise RuntimeError(
            f"Rust dictionary profile build failed with exit {result.returncode}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    return output_path


def _quality_report_from_payload(payload: dict) -> QualityReport:
    return QualityReport(
        score=float(payload.get("score", 0.0)),
        word_count=int(payload.get("word_count", 0)),
        average_length=float(payload.get("average_length", 0.0)),
        middle_window_average_length=float(payload.get("middle_window_average_length", 0.0)),
        average_rarity=float(payload.get("average_rarity", 0.0)),
        two_letter_words=int(payload.get("two_letter_words", 0)),
        three_letter_words=int(payload.get("three_letter_words", 0)),
        high_rarity_words=int(payload.get("high_rarity_words", 0)),
        uncommon_letter_words=int(payload.get("uncommon_letter_words", 0)),
        friendly_words=int(payload.get("friendly_words", 0)),
        max_rarity=int(payload.get("max_rarity", 0)),
        average_definability=float(payload.get("average_definability", 0.0)),
    )


def _render_markdown_from_rust_payload(
    title: str,
    template: list[list[bool]],
    filled_grid_payload: list[list[str | None]],
    slots_payload: list[dict],
    words_payload: list[dict],
) -> str:
    if duplicate := duplicate_answer(w["normalized"] for w in words_payload):
        raise ValueError(f"duplicate grid answer: {duplicate}")
    size = len(template)
    grid_out: list[list[str | None]] = []
    for row_index in range(size):
        rendered_row: list[str | None] = []
        for col_index in range(size):
            if not template[row_index][col_index]:
                rendered_row.append(None)
            else:
                rendered_row.append(filled_grid_payload[row_index][col_index])
        grid_out.append(rendered_row)

    h_words: list[list[str]] = [[] for _ in range(size)]
    h_originals: list[list[str]] = [[] for _ in range(size)]
    v_words: list[list[str]] = [[] for _ in range(size)]
    v_originals: list[list[str]] = [[] for _ in range(size)]
    word_by_slot = {int(word["slot_id"]): word for word in words_payload}
    for slot in slots_payload:
        slot_id = int(slot["id"])
        word = word_by_slot[slot_id]
        original = word.get("original") or word.get("normalized", "")
        if slot["direction"] == "H":
            h_words[int(slot["start_row"])].append(word["normalized"])
            h_originals[int(slot["start_row"])].append(original)
        else:
            v_words[int(slot["start_col"])].append(word["normalized"])
            v_originals[int(slot["start_col"])].append(original)

    return write_filled_grid(
        size, grid_out, h_words, v_words, h_originals, v_originals, title=title
    )


def _best_candidate_rust(
    size: int,
    title: str,
    *,
    words_path: Path,
    metadata: dict[str, list[dict]],
    loc_rows: dict[str, list[dict]] | None,
    rng: random.Random,
    preparation_attempts: int = 1,
    step_time_budget_ms: int | None = None,
) -> Candidate:
    def generate(seed):
        return _run_phase_one(
            size, title, words_path, seed, preparation_attempts, step_time_budget_ms
        )

    seed = rng.randint(1, 10_000_000)
    if loc_rows:
        payload = select_grid(
            size, seed, generate, lambda key: loc_rows[key][0]["rarity_level"]
        )
    else:
        payload = generate(seed)
    stats = payload["stats"]
    if decision := stats.get("crossing_selection"):
        audit("phase1.crossing_selection", payload=decision)
        log(f"  Crossings {json.dumps(decision)}")
    report = payload["report"]
    log(
        f"  Rust phase-1 {size}x{size}: score={report.score:.1f} "
        f"two={report.two_letter_words} three={report.three_letter_words} "
        f"elapsed_ms={int(stats.get('elapsed_ms', 0) or 0)} "
        f"nodes={int(stats.get('solver_nodes', 0) or 0)} "
        f"solved={int(stats.get('solved_candidates', 0) or 0)}"
    )
    return Candidate(
        score=report.score,
        report=report,
        template=payload["template"],
        markdown=payload["markdown"],
        metadata=_normalize_metadata_pool(metadata),
        stats=stats,
    )


def _run_phase_one(
    size, title, words_path, seed, preparation_attempts, step_time_budget_ms
):
    command = [
        str(_rust_binary_path()),
        "--size",
        str(size),
        "--words",
        str(words_path),
        "--seed",
        str(seed),
        "--preparation-attempts",
        str(max(1, preparation_attempts)),
    ]
    if step_time_budget_ms is not None:
        command.extend(["--step-time-budget-ms", str(max(1, int(step_time_budget_ms)))])
    result = subprocess.run(
        command,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stderr:
        log(result.stderr.rstrip("\n"))
    if result.returncode != 0:
        raise RuntimeError(
            f"Rust phase-1 failed for {size}x{size} with exit {result.returncode}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Rust phase-1 returned invalid JSON: {exc}") from exc

    template = [[bool(cell) for cell in row] for row in payload["template"]]
    report = _quality_report_from_payload(payload["quality"])
    markdown = _render_markdown_from_rust_payload(
        title,
        template,
        payload["filled_grid"],
        payload["slots"],
        payload["words"],
    )
    return dict(
        payload,
        template=template,
        report=report,
        markdown=markdown,
        stats=dict(payload.get("stats", {})),
    )


def _best_candidate(
    size: int,
    title: str,
    raw_words: list[dict],
    rng: random.Random,
    seen_template_fingerprints: set[str] | None = None,
    *,
    words_path: Path | None = None,
    word_metadata: dict[str, dict] | dict[str, list[dict]] | None = None,
    preparation_attempts: int = 1,
    step_time_budget_ms: int | None = None,
) -> Candidate:
    if words_path is None:
        raise ValueError("Rust phase-1 requires `words_path`.")
    rust_words_path, augmented_words = _materialize_augmented_words(
        words_path, raw_words
    )
    supplied_metadata = _normalize_metadata_pool(word_metadata)
    augmented_metadata = _metadata_by_word(augmented_words)
    candidate = _best_candidate_rust(
        size,
        title,
        words_path=rust_words_path,
        loc_rows=augmented_metadata
        if raw_words and raw_words[0].get("source") == "loc6"
        else None,
        metadata=_merge_metadata_pools(supplied_metadata, augmented_metadata)
        or augmented_metadata,
        rng=rng,
        preparation_attempts=preparation_attempts,
        step_time_budget_ms=step_time_budget_ms,
    )
    if seen_template_fingerprints is not None and size == 7:
        seen_template_fingerprints.add(_template_fingerprint(candidate.template))
    return candidate




def _template_fingerprint(template: list[list[bool]]) -> str:
    return "|".join("".join("." if cell else "#" for cell in row) for row in template)

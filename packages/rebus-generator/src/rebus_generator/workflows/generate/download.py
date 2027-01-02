"""Phase 1: Download words from Supabase and prepare for grid filling."""

from __future__ import annotations
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from rebus_generator.platform.persistence.supabase_ops import (
    create_rebus_client as create_client,
)
from rebus_generator.platform.config import SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
from rebus_generator.domain.diacritics import normalize
from rebus_generator.platform.io.runtime_logging import log


def run(input_file: str, output_file: str, **kwargs) -> None:
    """Download all words from Supabase, normalize, deduplicate, save as JSON."""
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        log("Error: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")
        sys.exit(1)

    log(f"Connecting to Supabase: {SUPABASE_URL[:30]}...")
    client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

    log("Downloading words...")
    all_words = []
    cursor = 0
    total = None
    while total is None or len(all_words) < total:
        response = (
            client.table("loc_words")
            .select(
                "id,word,type,gender,rarity_level",
                count="exact" if total is None else None,
            )
            .gt("id", cursor)
            .order("id")
            .limit(1000)
            .execute()
        )
        if total is None:
            total = response.count
        if (
            not total
            or not response.data
            or len(all_words) + len(response.data) > total
        ):
            raise ValueError("Incomplete or inconsistent LOC download")
        for row in response.data:
            if type(row["id"]) is not int or row["id"] <= cursor:
                raise ValueError("Expected increasing LOC IDs")
            cursor = row["id"]
        all_words.extend(response.data)

    unique_words = unambiguous_words(all_words)
    if not unique_words:
        raise ValueError("Empty LOC vocabulary")
    target = Path(output_file)
    with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        staged.write_text(
            json.dumps(unique_words, ensure_ascii=False), encoding="utf-8"
        )
        staged.replace(target)
    finally:
        staged.unlink(missing_ok=True)
    log(f"Saved {len(unique_words)} keys from {total} LOC IDs to {output_file}")


def unambiguous_words(all_words):
    seen = {}
    ids = {}
    conflicts = set()
    for row in all_words:
        original = row["word"]
        pos, gender, level = row["type"], row["gender"], row["rarity_level"]
        if (
            not isinstance(original, str)
            or not original.strip()
            or type(level) is not int
            or not 1 <= level <= 5
            or (
                gender not in ("M", "F", "N")
                if pos == "N"
                else pos not in ("A", "V") or gender not in (None, "")
            )
        ):
            raise ValueError(f"Invalid LOC labels for ID {row['id']}")
        normalized = normalize(original)
        if len(normalized) < 2:
            continue
        # Skip words with non-alpha characters
        if not normalized.isalpha():
            continue
        candidate = {
            "normalized": normalized,
            "original": original,
            "length": len(normalized),
            "rarity_level": level,
            "word_type": pos,
            "gender": gender or "",
            "source": "loc6",
            "sense_verified": False,
        }
        ids.setdefault(normalized, []).append(row["id"])
        if seen.setdefault(normalized, candidate) != candidate:
            conflicts.add(normalized)
    log(f"Excluded {len(conflicts)} conflicting normalized keys")
    unique_words = [
        dict(row, loc_ids=sorted(ids[key]))
        for key, row in seen.items()
        if key not in conflicts
    ]

    # Sort by length for easier inspection
    unique_words.sort(key=lambda w: (w["length"], w["normalized"]))

    # Length distribution
    length_dist: dict[int, int] = {}
    for w in unique_words:
        length_dist[w["length"]] = length_dist.get(w["length"], 0) + 1
    log("Length distribution:")
    for length in sorted(length_dist):
        log(f"  {length} letters: {length_dist[length]} words")

    return unique_words

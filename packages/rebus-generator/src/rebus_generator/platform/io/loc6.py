"""Join the existing LOC consumer export to its active IDs, offline."""

import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from rebus_generator.domain.diacritics import normalize

CACHE = Path(__file__).resolve().parents[6] / "build" / "loc6-input"


def verified_files(folder: Path) -> dict[str, bytes]:
    manifest = (folder.parent / "SHA256SUMS").read_text().splitlines()
    files = {}
    for name in ("source.csv", "words.json", "conflicts.json"):
        data = (folder / name).read_bytes()
        expected = f"{hashlib.sha256(data).hexdigest()}  {folder.name}/{name}"
        if manifest.count(expected) != 1:
            raise ValueError(f"SHA256 mismatch for {folder.name}/{name}")
        files[name] = data
    return files


def _join(files):
    rows = json.loads(files["words.json"])
    conflicts = json.loads(files["conflicts.json"])
    if not isinstance(rows, list) or not rows or not isinstance(conflicts, dict):
        raise ValueError("Invalid LOC export")
    index = {}
    for row in rows:
        key = row["normalized"]
        if (
            not key.isalpha()
            or len(key) < 2
            or key in index
            or key in conflicts
            or len(key) != row["length"]
            or type(row["rarity_level"]) is not int
            or row["word_type"] not in ("N", "A", "V")
        ):
            raise ValueError(f"Invalid or duplicate LOC key {key}")
        index[key] = row
        row.update(source="loc6", loc_ids=[], added_ids=[], sense_verified=False)
    reader = csv.reader(io.StringIO(files["source.csv"].decode()))
    if next(reader, None) != ["id", "word", "type", "gender", "rarity_level", "added"]:
        raise ValueError("Invalid LOC source header")
    seen = set()
    for ident, word, pos, gender, rarity, added in reader:
        ident = int(ident)
        if (
            ident <= 0
            or ident in seen
            or not word.strip()
            or (
                gender not in ("M", "F", "N")
                if pos == "N"
                else gender != "" or pos not in ("V", "A")
            )
            or added not in ("t", "f")
            or rarity not in ("1", "2", "3", "4", "5")
        ):
            raise ValueError(f"Invalid LOC source ID or labels {ident}")
        seen.add(ident)
        key = normalize(word)
        if len(key) < 2 or not key.isalpha() or key in conflicts:
            continue
        row = index.get(key)
        if not row or (
            row["original"],
            row["word_type"],
            row.setdefault("gender", gender),
            row["rarity_level"],
        ) != (word, pos, gender, int(rarity)):
            raise ValueError(f"Incompatible LOC identity for {key}")
        row["loc_ids"].append(ident)
        if added == "t":
            row["added_ids"].append(ident)
    for row in rows:
        if not row["loc_ids"]:
            raise ValueError(f"Missing active ID for {row['normalized']}")
        row["loc_ids"].sort()
        row["added_ids"].sort()
    return rows


def prepare_words(path: Path, cache: Path = CACHE) -> Path:
    """Stage verified handoffs locally. Ordinary word files keep their path."""
    folder = path.parent
    if not (
        (folder / "source.csv").exists()
        or (folder / "conflicts.json").exists()
        or (folder.parent / "SHA256SUMS").exists()
    ):
        return path
    if path.name != "words.json":
        raise ValueError("Expected LOC words.json")
    rows = _join(verified_files(folder))
    data = json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()
    target = cache / hashlib.sha256(data).hexdigest() / "words.json"
    if target.exists():
        if target.read_bytes() != data:
            raise ValueError("Corrupt LOC cache")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(target)
    return target

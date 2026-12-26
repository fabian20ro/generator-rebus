"""Run from repo root. Only aggregate outputs may leave build/."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from rebus_generator.platform.io.loc6 import verified_files

NAMES = ("migration", "baseline", "nemotron")


def run(root, binary, count, budget):
    subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=root, check=True)
    inputs = {name: verified_files(root / name)["words.json"] for name in NAMES}
    keys = [[row["normalized"] for row in json.loads(data)] for data in inputs.values()]
    if keys[0] != keys[1] or keys[1] != keys[2] or len(set(keys[0])) != len(keys[0]):
        raise ValueError("Mismatched or duplicate keys")
    digest = hashlib.sha256(binary.read_bytes())
    digest.update(str((budget, count, 1)).encode())
    for data in inputs.values():
        digest.update(data)
    out = Path("build/loc6") / digest.hexdigest()
    print(out, flush=True)
    for name, data in inputs.items():
        folder = out / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "words.json").write_bytes(data)
        if (folder / "words.profile.json").exists():
            raise ValueError("Unexpected dictionary profile")
    for seed in range(41, 41 + count):
        for size in (7, 9, 11):
            for i in range(3):
                name = NAMES[(i + seed) % 3]
                folder = out / name
                dest = folder / f"{size}-{seed}.json"
                if dest.exists():
                    continue
                start = time.monotonic()
                result = subprocess.run(
                    [
                        binary,
                        "--size",
                        str(size),
                        "--seed",
                        str(seed),
                        "--words",
                        folder / "words.json",
                        "--step-time-budget-ms",
                        str(budget),
                        "--preparation-attempts",
                        "1",
                    ],
                    env=dict(os.environ, RAYON_NUM_THREADS="1"),
                    capture_output=True,
                    text=True,
                )
                payload = dict(
                    seconds=time.monotonic() - start,
                    code=result.returncode,
                    log=result.stderr,
                    grid=json.loads(result.stdout) if result.returncode == 0 else None,
                )
                dest.with_suffix(".tmp").write_text(json.dumps(payload))
                dest.with_suffix(".tmp").replace(dest)
        print(seed, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--binary",
        type=Path,
        default=Path("engines/crossword-engine/target/release/crossword_phase1"),
    )
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--budget", type=int, default=150)
    args = parser.parse_args()
    run(args.root, args.binary, args.count, args.budget)

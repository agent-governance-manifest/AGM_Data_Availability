"""Record and recheck the protected inputs of the five-arm experiment."""

import argparse
import csv
from hashlib import sha256

from common import ROOT, SOURCE, git, read_json, write_json

RECORD = ROOT / "hardened_protected_inputs.json"
FROZEN_INPUTS = ("trajectories_ground_truth.json", "synthetic_12.json",
                 "real_pr_18.json", "path_mapping_rules.json")
COMMITS = ("c781a2f", "baf711c", "6939a66", "1314e0e")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def snapshot():
    manuscript = ROOT.parent / "manuscript"
    phase_zero = read_json(ROOT.parent / "phase0_verification.json")
    vault = ROOT.parents[2] / "02_数据"
    payloads = {}
    for folder, expected in phase_zero["protected_release_snapshots"].items():
        manifest = vault / folder / "FILE_MANIFEST.csv"
        manifest_hash = digest(manifest)
        if manifest_hash != expected["manifest_sha256"]:
            raise ValueError(f"Changed historical manifest: {folder}")
        with manifest.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        if len(rows) != expected["payload"]:
            raise ValueError(f"Unexpected historical payload count: {folder}")
        for row in rows:
            path = manifest.parent / row["public_path"]
            if path.stat().st_size != int(row["size_bytes"]) or digest(path) != row["sha256"]:
                raise ValueError(f"Historical payload changed: {path}")
        payloads[folder] = {"manifest_sha256": manifest_hash, "files_verified": len(rows)}
    texts = {p.relative_to(manuscript).as_posix(): digest(p) for p in sorted(manuscript.rglob("*"))
             if p.suffix in {".tex", ".bib"}}
    if len(texts) != 8:
        raise ValueError("Expected eight protected manuscript files")
    return {
        "manuscript": texts,
        "historical_payloads": payloads,
        "benchmark_inputs": {filename: digest(ROOT / filename) for filename in FROZEN_INPUTS},
        "original_engine_commits": dict(zip(COMMITS, git(SOURCE, "rev-parse", *COMMITS).decode().split())),
        "original_engine_head": git(SOURCE, "rev-parse", "HEAD").decode().strip(),
        "original_engine_worktree_status": git(SOURCE, "status", "--porcelain=v1").decode().splitlines(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    actual = snapshot()
    if args.capture and not RECORD.exists():
        write_json(RECORD, actual)
    elif actual != read_json(RECORD):
        raise SystemExit("Protected inputs or the original worktree differ from the recorded baseline.")
    print("Verified four frozen benchmark inputs, four commit objects, eight manuscript files and both historical payloads.")

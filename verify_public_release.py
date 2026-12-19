"""Verify the JSS publication payload offline."""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    lines = (ROOT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    expected = {}
    for line in lines:
        digest, name = line.split("  ", 1)
        target = (ROOT / name).resolve()
        if ROOT not in target.parents or name in expected:
            raise SystemExit(f"Invalid manifest entry: {name}")
        expected[name] = digest
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Hash mismatch: {name}")
    print(f"Verified {len(expected)} release files.")


if __name__ == "__main__":
    main()

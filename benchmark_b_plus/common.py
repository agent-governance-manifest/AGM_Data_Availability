"""Shared corpus, fixture and freeze handling. No dependency on the AGM engine."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if (ROOT / ".deps").is_dir():
    sys.path.insert(0, str(ROOT / ".deps"))

import yaml

FREEZE = "6939a6602652acc1493658e0fc93125824df7cb0"
SOURCE = ROOT.parents[2] / "03_制品" / "02_vNext" / "agent-governance-manifest-main"
SEED = 693906
PROFILE = "autonomous_agent"
ASSURANCE = "standard"
TIMESTAMP = "2026-06-15T00:00:00Z"
POLICY_EDIT = {"rule": "configuration-high", "add": "O-TEST-EXPLANATION"}
ANCHOR_PREFERENCE = ("auth-security", "core", "config", "governance", "ci-workflow", "tests", "docs")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def yaml_read(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def git(source, *args):
    return subprocess.check_output(["git", "-C", str(source), *args])


def export_frozen(source, destination, commit=FREEZE):
    if commit == FREEZE and git(source, "rev-parse", "HEAD").decode().strip() != FREEZE:
        raise ValueError(f"Source HEAD must be {FREEZE}")
    if git(source, "rev-parse", f"{commit}^{{commit}}").decode().strip() != commit:
        raise ValueError("Use the full commit SHA for a frozen export")
    blobs = {}
    for entry in git(source, "ls-tree", "-r", "-z", commit, "src", ".agm", "skills").split(b"\0"):
        if entry:
            metadata, name = entry.decode().split("\t", 1)
            blobs[name] = metadata.split()[2]
    packed = subprocess.run(["git", "-C", str(source), "cat-file", "--batch"],
                            input="".join(blob + "\n" for blob in blobs.values()).encode(),
                            capture_output=True, check=True).stdout
    offset = 0
    for name, expected in blobs.items():
        end = packed.index(b"\n", offset)
        actual, kind, length = packed[offset:end].decode().split()
        data = packed[end + 1:end + 1 + int(length)]
        offset = end + 2 + int(length)
        if actual != expected or kind != "blob" or hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != expected:
            raise ValueError(f"Frozen blob mismatch for {name}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {"commit": commit, "source_tree": git(source, "rev-parse", f"{commit}:src").decode().strip(),
            "policy_tree": git(source, "rev-parse", f"{commit}:.agm").decode().strip()}


def stable_hash(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def mapping():
    return read_json(ROOT / "path_mapping_rules.json")


def project(original, rules):
    original = original.replace("\\", "/")
    parts = original.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"Invalid relative filename {original!r}")
    encoded = hashlib.sha256(original.encode()).hexdigest()[:24]
    rule = next(rule for rule in rules["rules"] if re.search(rule["regex"], original, re.I))
    return rule["surface"], rule["project"].format(path=encoded)


def synthetic_surface(path):
    if path.startswith(("docs/", "README")):
        return "docs"
    if path.startswith("tests/"):
        return "tests"
    if path.startswith(".agm/") or path.startswith("src/agm/"):
        return "governance"
    if path in {"demo_app/config.py", "requirements.txt"}:
        return "config"
    if path.endswith("/auth.py"):
        return "auth-security"
    if path.startswith(".github/workflows/"):
        return "ci-workflow"
    return "core"


def edit_policy(project_root):
    path = project_root / ".agm/policies/risk_rules.yml"
    policy = yaml_read(path)
    rule = next(rule for rule in policy["risk_rules"] if rule["id"] == POLICY_EDIT["rule"])
    rule["obligation_ids"].append(POLICY_EDIT["add"])
    path.write_text(yaml.safe_dump(policy, sort_keys=False), encoding="utf-8")
    manifest = project_root / ".agm/manifest.yml"
    declaration = yaml_read(manifest)
    declaration["vnext"]["migration_policy"] = "must_follow_current"
    manifest.write_text(yaml.safe_dump(declaration, sort_keys=False), encoding="utf-8")


def trajectories(holdout=None):
    rules = mapping()
    if holdout is None:
        groups = (("synthetic_12", read_json(ROOT / "synthetic_12.json")),
                  ("real_pr_18", read_json(ROOT / "real_pr_18.json")["pull_requests"]))
    else:
        groups = (("holdout_real_6", holdout["pull_requests"]), ("holdout_synthetic_2", holdout["synthetic"]))
    corpus = []
    for group, records in groups:
        for record in records:
            rounds = []
            cumulative = set()
            projections = {}
            for number, event in enumerate(record["rounds"], 1):
                added = set()
                for change in event["files"]:
                    path = change["path"]
                    if "previous_path" in change:
                        old = change["previous_path"]
                        added.add(old)
                    added.add(path)
                for path in sorted(added):
                    projections[path] = project(path, rules) if "repo" in record else (synthetic_surface(path), path)
                cumulative.update(added)
                inactive = set(event.get("inactive_after", []))
                if not inactive <= added | cumulative:
                    raise ValueError("A path leaving the cumulative contribution was never observed")
                cumulative.difference_update(inactive)
                rounds.append(dict(event, number=number, delta=sorted(added), active=sorted(cumulative),
                                   files_by_surface={p: projections[p] for p in sorted(cumulative | added)}))
            corpus.append(dict(record, subset=group, rounds=rounds))
    return corpus


def projected(paths, event):
    return sorted({event["files_by_surface"][p][1] for p in paths})


def review_anchor(first):
    return min(first["active"], key=lambda p: (ANCHOR_PREFERENCE.index(first["files_by_surface"][p][0]), p))

"""Collect sanitized public PR commit metadata using archived PRs as sampling frame."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import argparse
import re
import subprocess

from common import ROOT, mapping, project, read_json, write_json

REPOSITORIES = ("django/django", "eslint/eslint", "astral-sh/uv")
ARCHIVE = ROOT.parents[2] / "02_数据/03_研究工作归档/Data Availability/github-data"
ARCHIVE = ARCHIVE / "oss_ai_governance_data/data/raw/github"
CUTOFF = "2026-06-15T02:11:13Z"
LIMIT = 24
STRATA = (
    ("sensitive", lambda s: bool(s & {"auth-security", "governance"})),
    ("automation", lambda s: "ci-workflow" in s),
    ("configuration", lambda s: "config" in s),
    ("code_and_tests", lambda s: {"core", "tests"} <= s),
    ("documentation", lambda s: "docs" in s),
    ("focused", lambda s: len(s) == 1),
)


def archived_candidates(raw, repo, rules):
    candidates = []
    counts = Counter()
    for folder in sorted((raw / repo.replace("/", "__") / "pulls").glob("pr_*")):
        info, commits, files = (read_json(folder / name) for name in
                                ("pr.json", "commits.json", "files.json"))
        counts["archived_rows"] += 1
        if not isinstance(info, dict) or not isinstance(commits, list) or not isinstance(files, list):
            continue
        counts["commit_list_embedded_files"] += sum("files" in c for c in commits)
        if not (info.get("merged_at") and info.get("created_at", "") <= CUTOFF
                and 2 <= len(commits) == info.get("commits") <= 4
                and 1 <= len(files) == info.get("changed_files") <= LIMIT):
            continue
        if not all(len(c["parents"]) == 1 and (i == 0 or c["parents"][0]["sha"] == commits[i - 1]["sha"])
                   for i, c in enumerate(commits)):
            continue
        paths = {p for f in files for p in (f["filename"], f.get("previous_filename")) if p}
        surfaces = {project(p, rules)[0] for p in paths}
        candidates.append((info["number"], commits, paths, surfaces))
    counts["eligible_archived_candidates"] = len(candidates)
    return candidates, counts


def api(endpoint, jq):
    import json
    output = subprocess.run(["gh", "api", "--method", "GET", endpoint, "--jq", jq],
                            encoding="utf-8", capture_output=True, check=True).stdout
    return json.loads(output)


def details(repo, number, archived, paths):
    live = api(f"repos/{repo}/pulls/{number}/commits?per_page=100",
               '[.[] | {sha, parents: [.parents[].sha]}]')
    if [c["sha"] for c in archived] != [c["sha"] for c in live]:
        return None
    jq = '{sha, parents: [.parents[].sha], files: [.files[] | {path: .filename, status, previous_path: .previous_filename}]}'
    with ThreadPoolExecutor(max_workers=4) as pool:
        commits = list(pool.map(lambda c: api(f"repos/{repo}/commits/{c['sha']}?per_page=100", jq), live))
    if any(a["sha"] != b["sha"] or a["parents"] != b["parents"] for a, b in zip(live, commits)):
        return None
    if any(not 1 <= len(c["files"]) < 100 for c in commits):
        return None
    touched = {p for c in commits for f in c["files"] for p in (f["path"], f["previous_path"]) if p}
    if touched != paths:
        return None
    current = api(f"repos/{repo}/pulls/{number}/files?per_page=100",
                  '[.[] | [.filename, .previous_filename]]')
    if touched != {p for f in current for p in f if p}:
        return None
    for commit in commits:
        if not re.fullmatch(r"[a-f0-9]{40}", commit["sha"]):
            raise ValueError("Unexpected commit SHA")
        commit["parent"] = commit.pop("parents")[0]
        for f in commit["files"]:
            if f["previous_path"] is None:
                del f["previous_path"]
        commit["files"].sort(key=lambda f: f["path"])
    return commits


def ranked_candidates(candidates, stratum, qualifies):
    preferred = [item for item in candidates if qualifies(item[3])] or candidates
    ranked = sorted(preferred, key=lambda c: (
        -int(stratum == "sensitive" and {"auth-security", "config"} <= c[3]),
        -len(c[3]), -c[0]))
    # A stratum can be sparse, so exhaust it before using a general fallback.
    return ranked + sorted((c for c in candidates if c not in preferred),
                           key=lambda c: (-len(c[3]), -c[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, default=ROOT / "real_pr_18.json")
    args = parser.parse_args()
    rules = mapping()
    output = []
    audit = {}
    for repo in REPOSITORIES:
        candidates, counts = archived_candidates(args.archive, repo, rules)
        used = set()
        rejected = set()
        audit[repo] = dict(counts)
        for stratum, qualifies in STRATA:
            for number, commits, paths, surfaces in ranked_candidates(candidates, stratum, qualifies):
                if number in used or number in rejected:
                    continue
                rounds = details(repo, number, commits, paths)
                if rounds is None:
                    rejected.add(number)
                    continue
                used.add(number)
                print(repo, number, stratum, len(rounds), ",".join(sorted(surfaces)), flush=True)
                output.append({"id": f"R{len(output) + 1:02}", "repo": repo, "pr": number,
                               "stratum": stratum, "stratum_match": qualifies(surfaces),
                               "pr_paths": sorted(paths), "surfaces": sorted(surfaces), "rounds": rounds})
                break
            else:
                raise ValueError(f"Exhausted archived candidates for {repo} / {stratum}")
        audit[repo]["rejected_after_api_validation"] = sorted(rejected)
    write_json(args.output, {"cutoff_created_at_utc": CUTOFF, "collected_at_utc": datetime.now(timezone.utc).isoformat(),
                            "candidate_audit": audit, "pull_requests": output,
                            "source": "GitHub REST GET PR commits, commit details by SHA, PR files"})


if __name__ == "__main__":
    main()

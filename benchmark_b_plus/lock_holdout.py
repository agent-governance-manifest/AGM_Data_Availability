"""Collect unseen public PR metadata and lock eight holdout truth trajectories."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from collect_public_prs import ARCHIVE, CUTOFF, REPOSITORIES, STRATA, archived_candidates, details, ranked_candidates
from common import ROOT, SOURCE, export_frozen, git, mapping, read_json, trajectories, write_json
from ground_truth_spec import emit_summary, oracle, read_policy
from verify_isolation import digest

DEST = ROOT / "holdout_8"


def public_candidates(archive):
    earlier = read_json(ROOT / "real_pr_18.json")
    selected = []
    archive_audit = {}
    used_shas = {commit["sha"] for t in earlier["pull_requests"] for commit in t["rounds"]}
    for repo in REPOSITORIES:
        excluded = {r["pr"] for r in earlier["pull_requests"] if r["repo"] == repo}
        excluded.update(earlier["candidate_audit"][repo]["rejected_after_api_validation"])
        used = set(excluded)
        candidates, counts = archived_candidates(archive, repo, mapping())
        archive_audit[repo] = dict(counts, excluded_prior_prs=sorted(excluded), rejected_after_api_validation=[])
        for stratum, qualifies in STRATA[:2]:
            for number, commits, paths, surfaces in ranked_candidates(candidates, stratum, qualifies):
                if number in used or any(c["sha"] in used_shas for c in commits):
                    continue
                used.add(number)
                timeline = details(repo, number, commits, paths)
                if timeline is None:
                    archive_audit[repo]["rejected_after_api_validation"].append(number)
                    continue
                used_shas.update(c["sha"] for c in timeline)
                row = {"id": f"H{len(selected)+1:02}", "repo": repo, "pr": number, "stratum": stratum,
                       "stratum_match": qualifies(surfaces), "pr_paths": sorted(paths),
                       "surfaces": sorted(surfaces), "rounds": timeline}
                selected.append(row)
                print(repo, number, stratum, len(timeline), flush=True)
                break
            else:
                raise ValueError(f"No unseen PR remaining for {repo}/{stratum}")
    return selected, archive_audit


def synthetic_cases():
    return [
        {"id": "H07", "stratum": "rename_delete",
         "scenario": "A test added by the PR is renamed and then removed from its net contribution.",
         "rounds": [
             {"files": [{"path": "demo_app/auth.py", "status": "modified"},
                        {"path": "tests/review_input.py", "status": "added"}]},
             {"files": [{"path": "tests/relocated_input.py", "previous_path": "tests/review_input.py", "status": "renamed"}],
              "inactive_after": ["tests/review_input.py"]},
             {"files": [{"path": "tests/relocated_input.py", "status": "removed"},
                        {"path": "docs/migration.md", "status": "added"}],
              "inactive_after": ["tests/relocated_input.py"]},
         ]},
        {"id": "H08", "stratum": "cross_file_dependency",
         "scenario": "The auth-impact claim depends on fixture configuration outside its bound declaration.",
         "declared_fixture_dependencies": {"O-AUTH-IMPACT": ["demo_app/config.py"]},
         "rounds": [
             {"files": [{"path": "demo_app/auth.py", "status": "modified"},
                        {"path": "docs/security.md", "status": "modified"}]},
             {"files": [{"path": "demo_app/config.py", "status": "modified"}]},
             {"files": [{"path": "docs/security.md", "status": "modified"}]},
         ]},
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    reference = read_json(ROOT / "final_hardened_commit.json")
    commit = reference["hardened_sha"]
    if git(args.source, "rev-parse", "feat/vnext-hardened-lifecycle").decode().strip() != commit:
        raise ValueError("The hardened branch must be locked before holdout selection")
    DEST.mkdir(exist_ok=True)
    lockfile = DEST / "holdout_lock.json"
    if lockfile.exists():
        raise ValueError("Holdout already locked")
    captured_at = datetime.now(timezone.utc).isoformat()
    real, audit = public_candidates(args.archive)
    corpus = {"pull_requests": real, "synthetic": synthetic_cases(), "cutoff_created_at_utc": CUTOFF,
              "started_at_utc_after_engine_lock": captured_at, "candidate_audit": audit}
    with TemporaryDirectory(prefix=".holdout-truth-", dir=ROOT) as directory:
        frozen = Path(directory)
        export_frozen(args.source, frozen)
        truth = oracle(read_policy(frozen), trajectories(corpus))
    paths = ("holdout_8.json", "holdout_ground_truth.json", "holdout_ground_truth_summary.md")
    write_json(DEST / paths[0], corpus)
    write_json(DEST / paths[1], truth)
    emit_summary(truth, DEST / paths[2])
    write_json(lockfile, {"hardened_sha": commit, "locked_at_utc": datetime.now(timezone.utc).isoformat(),
                          "engine_lock_file_sha256": digest(ROOT / "final_hardened_commit.json"),
                          "sha256": {name: digest(DEST / name) for name in paths}})
    print(f"Holdout truth locked before evaluation: {digest(DEST / paths[1])}", flush=True)


if __name__ == "__main__":
    main()

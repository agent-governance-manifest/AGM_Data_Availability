"""Check corpus, oracle, arm parity, score arithmetic and optional offline replay."""

from collections import Counter
import argparse
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from common import ROOT, SOURCE, mapping, project, read_json, trajectories
from run_benchmark import (ABLATION, BASELINE, FULL, HARDENED, HOLDOUT, METRICS, OUTPUT, SIMPLE,
                           score, tables)
from verify_isolation import RECORD, snapshot


class CorpusAndOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.truth = read_json(ROOT / "trajectories_ground_truth.json")
        cls.data = {t["id"]: t for t in trajectories()}

    def test_counts_and_commit_chains(self):
        self.assertEqual(Counter(t["subset"] for t in self.data.values()), {"synthetic_12": 12, "real_pr_18": 18})
        for t in self.data.values():
            self.assertIn(len(t["rounds"]), (2, 3, 4))
            if t["subset"] == "real_pr_18":
                self.assertEqual([x["sha"] for x in t["rounds"][:-1]], [x["parent"] for x in t["rounds"][1:]])
                self.assertEqual(t["rounds"][-1]["active"], t["pr_paths"])
        self.assertEqual(sum(len(t["rounds"]) for t in self.data.values()), 82)

    def test_mapping_precedence_and_aliases(self):
        rules = mapping()
        examples = {"AGENTS.md": "governance", ".github/workflows/security.yml": "ci-workflow",
                    "tests/auth/test_user.py": "tests", "docs/settings.toml": "docs",
                    "django/contrib/auth/middleware.py": "auth-security", "pyproject.toml": "config",
                    "src/render.py": "core"}
        for name, surface in examples.items():
            self.assertEqual(project(name, rules)[0], surface)
        self.assertEqual(project("package.json", rules), project("pkg/package.json", rules))
        self.assertNotEqual(project("src/main.js", rules), project("src/Main.js", rules))

    def test_oracle_independent_hand_labels(self):
        self.assertNotIn("O-INDEPENDENT-REVIEW", self.truth["S01"]["rounds"][0]["blocking_obligations"])
        self.assertIn("O-INDEPENDENT-REVIEW", self.truth["S01"]["rounds"][1]["blocking_obligations"])
        self.assertIn("O-INDEPENDENT-REVIEW", self.truth["S02"]["rounds"][0]["blocking_obligations"])
        repaired = self.truth["S03"]["rounds"][1]["prior_evidence"]
        self.assertEqual({k for k, v in repaired.items() if v["decision"] == "invalidate"}, {"O-SUMMARY"})
        delta = self.truth["S05"]["rounds"][1]
        self.assertEqual(delta["delta"], ["demo_app/tasks.py"])
        self.assertEqual(delta["prior_evidence"]["O-ARTIFACT"]["decision"], "invalidate")
        self.assertEqual(delta["prior_evidence"]["O-CHANGED-FILES"]["decision"], "retain")
        policy = self.truth["S06"]["rounds"][1]
        self.assertEqual({x["decision"] for x in policy["prior_evidence"].values()}, {"invalidate"})
        self.assertIn("O-TEST-EXPLANATION", policy["blocking_obligations"])
        self.assertEqual(self.truth["S09"]["rounds"][1]["prior_attestations"]["H1"]["decision"], "invalidate")
        self.assertTrue(any("O-INDEPENDENT-REVIEW" in x["blocking_obligations"]
                            for t in self.truth.values() if t["subset"] == "real_pr_18" for x in t["rounds"]))


class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = read_json(OUTPUT / "benchmark_round_observations.json")
        cls.rows = result["rows"]
        cls.closures = result["closures"]
        cls.by_key = {(x["trajectory"], x["round"], x["system"]): x for x in cls.rows}

    def row(self, name, number, arm=FULL):
        return self.by_key[name, number, arm]

    def test_native_case_scope_and_mandatory_policy_migration(self):
        interaction = self.row("S01", 2)
        self.assertIn("O-INDEPENDENT-REVIEW", interaction["effects"]["missed"])
        self.assertIn("O-INDEPENDENT-REVIEW", interaction["observed"]["fresh_compile_blocking"])
        self.assertNotIn("O-INDEPENDENT-REVIEW", self.row("S01", 2, HARDENED)["effects"]["missed"])
        migration = self.row("S06", 2)
        self.assertTrue(migration["observed"]["migration"]["must_migrate"])
        self.assertIn("O-TEST-EXPLANATION", migration["effects"]["missed"])
        hardened = self.row("S06", 2, HARDENED)
        self.assertIn("mandatory_policy_migration", hardened["observed"]["guard"])
        self.assertFalse(hardened["effects"]["stale_evidence"])
        self.assertFalse(hardened["effects"]["missed"])
        self.assertTrue(all(self.closures[key][FULL]["receipt"] for key in self.closures))

    def test_guards_and_actual_not_receipt_status(self):
        self.assertIn("not authorized", self.row("S07", 1)["observed"]["guard"]["contributor_verify"])
        self.assertEqual(set(self.row("S02", 1)["observed"]["guard"]), {"independent_role", "independent_actor"})
        self.assertIn("empty_scope", self.row("S10", 2)["observed"]["guard"])
        self.assertIn("O-AUTH-IMPACT", self.row("S09", 2)["effects"]["stale_evidence"])
        self.assertIn("H1", self.row("S08", 2)["effects"]["stale_attestations"])
        self.assertTrue(self.row("S11", 3)["observed"]["resurrected_evidence_ids"])
        self.assertFalse(self.row("S08", 2, HARDENED)["effects"]["stale_attestations"])
        self.assertFalse(self.row("S09", 2, HARDENED)["effects"]["stale_evidence"])
        self.assertFalse(self.row("S11", 3, HARDENED)["observed"]["resurrected_evidence_ids"])

    def test_baseline_and_ablation_are_nontrivial(self):
        b1 = self.row("S05", 2, BASELINE)
        self.assertIn("O-ARTIFACT", b1["observed"]["ci_jobs"])
        self.assertNotIn("O-ARTIFACT", b1["effects"]["stale_evidence"])
        self.assertNotIn("O-INDEPENDENT-REVIEW", self.row("S02", 1, BASELINE)["observed"]["blocking"])
        self.assertIn("O-INDEPENDENT-REVIEW", self.row("S02", 1, ABLATION)["observed"]["blocking"])
        b3 = self.row("S01", 2, SIMPLE)
        self.assertIn("O-SUMMARY", b3["effects"]["stale_evidence"])
        self.assertIn("O-INDEPENDENT-REVIEW", b3["observed"]["blocking"])
        for record in self.rows:
            if record["system"] == ABLATION:
                self.assertFalse(record["observed"]["pre_evidence"])
                self.assertFalse(record["observed"]["pre_attestations"])

    def test_csvs_derive_from_the_round_observations(self):
        for filename, expected in zip(("benchmark_results_summary.csv", "benchmark_results_by_trajectory.csv"),
                                      tables(self.rows), strict=True):
            with (OUTPUT / filename).open(encoding="utf-8-sig", newline="") as path:
                actual = list(csv.DictReader(path))
            normalized = [{k: str(v) if v is not None else "" for k, v in row.items()} for row in expected]
            self.assertEqual(actual, normalized)

    def test_score_compares_records_and_uses_eligible_denominator(self):
        expected = {"blocking_obligations": ["O-A", "O-B"],
                    "prior_evidence": {"O-A": {"decision": "invalidate"}, "O-B": {"decision": "retain"}},
                    "prior_attestations": {"H1": {"decision": "retain"}}}
        observed = {"blocking": ["O-A"], "pre_evidence": {"O-A": ["a"], "O-B": ["new-b"]},
                    "pre_attestations": {"H1": "h"}, "end_attestations": {"H1": "new-h"}}
        previous = {"end_evidence": {"O-A": "a", "O-B": "b"}, "end_attestations": {"H1": "h"}}
        metrics, _ = score(expected, observed, previous, {"O-A", "O-B"}, {"H1"})
        self.assertEqual([metrics[k] for k in METRICS[:5]], [[1, 1], [1, 2], [1, 1], [0, 0], [1, 1]])

    def test_precision_counts_unsound_older_evidence_generations(self):
        s11 = self.row("S11", 3)
        recorded = s11["retained_evidence_generations"]
        self.assertIn("fixture-r1-O-AUTH-IMPACT", recorded["unsound"]["O-AUTH-IMPACT"])
        self.assertIn("fixture-r1-O-AGENT-SCOPE", recorded["safe"]["O-AGENT-SCOPE"])
        numerator, denominator = s11["counts"]["generation_retention_precision"]
        self.assertGreater(denominator - numerator, s11["counts"]["stale_evidence_reuse_rate"][0])

    def test_unchanged_comparators_reproduce_original_round_metrics(self):
        original = read_json(ROOT / "benchmark_round_observations.json")["rows"]
        for row in original:
            if row["system"] not in {BASELINE, "agm_vnext_full"}:
                continue
            arm = FULL if row["system"] == "agm_vnext_full" else row["system"]
            current = self.row(row["trajectory"], row["round"], arm)
            self.assertEqual({key: current["counts"][key] for key in row["counts"]}, row["counts"])
            old = dict(row["observed"])
            if "native_resubmit_assessment_before_ablation" in old:
                old["native_resubmit_assessment"] = old.pop("native_resubmit_assessment_before_ablation")
            self.assertEqual(current["observed"], old)
        self.assertEqual(len(self.rows), 410)
        self.assertEqual(sum(row["historical_resurrection_count"] for row in self.rows
                             if row["system"] == FULL), 37)
        self.assertFalse(any(row["historical_resurrection_count"] for row in self.rows
                             if row["system"] != FULL))

    def test_matrix_arithmetic_and_strict_arm_parity(self):
        with (OUTPUT / "evidence_confusion_matrix.csv").open(encoding="utf-8-sig", newline="") as path:
            matrix = list(csv.DictReader(path))
        for row in matrix:
            tp, fn, fp, tn = (int(row[k]) for k in ("TP", "FN", "FP", "TN"))
            self.assertEqual(int(row["total_prior_evidence"]), tp + fn + fp + tn)
            self.assertEqual(int(row["safe_retainable"]), tp + fn)
            self.assertEqual(int(row["should_invalidate"]), fp + tn)
            for ratio, numerator, denominator in (("safe_retention_recall", tp, tp + fn),
                                                   ("retention_precision", tp, tp + fp),
                                                   ("stale_evidence_reuse_rate", fp, fp + tn)):
                self.assertEqual(row[ratio], f"{numerator/denominator:.9f}" if denominator else "")
        for row in self.rows:
            if row["system"] == HARDENED:
                for mode in (ABLATION, SIMPLE):
                    peer = self.row(row["trajectory"], row["round"], mode)
                    for field in ("blocking", "contribution_fingerprint", "policy_snapshot_fingerprint",
                                  "case_changed_files", "pre_independent_status", "guard"):
                        self.assertEqual(peer["observed"][field], row["observed"][field])

    def test_holdout_selection_and_truth_lock(self):
        from verify_isolation import digest
        lock = read_json(HOLDOUT / "holdout_lock.json")
        self.assertEqual(lock["hardened_sha"], read_json(OUTPUT / "benchmark_run_metadata.json")["hardened"]["commit"])
        self.assertEqual(lock["sha256"], {n: digest(HOLDOUT / n) for n in lock["sha256"]})
        old = read_json(ROOT / "real_pr_18.json")["pull_requests"]
        unseen = read_json(HOLDOUT / "holdout_8.json")["pull_requests"]
        self.assertEqual(len(unseen), 6)
        self.assertFalse({(t["repo"], t["pr"]) for t in old} & {(t["repo"], t["pr"]) for t in unseen})
        self.assertFalse({c["sha"] for t in old for c in t["rounds"]} & {c["sha"] for t in unseen for c in t["rounds"]})
        truth = read_json(HOLDOUT / "holdout_ground_truth.json")
        self.assertNotIn("tests/review_input.py", truth["H07"]["rounds"][1]["cumulative"])
        self.assertEqual(truth["H08"]["rounds"][1]["prior_evidence"]["O-AUTH-IMPACT"]["decision"], "invalidate")

    def test_protected_workspace_still_matches_initial_hashes(self):
        self.assertEqual(snapshot(), read_json(RECORD))


def repeat(source, dataset, reference_output):
    expected = read_json(reference_output / "benchmark_run_metadata.json")
    with TemporaryDirectory(prefix=".repeat-", dir=ROOT) as destination:
        target = Path(destination)
        subprocess.run([sys.executable, "-B", str(ROOT / "run_benchmark.py"), "--source", str(source), "--dataset", dataset,
                        "--output", str(target)], check=True)
        actual = read_json(target / "benchmark_run_metadata.json")
        for key in ("fixture_hash", "truth_hash", "functional_hash", "freeze", "hardened",
                    "frozen_input_sha256"):
            if actual[key] != expected[key]:
                raise AssertionError(f"Offline repeat differs in {key}: {actual[key]} != {expected[key]}")
        for filename in ("benchmark_round_functional.json", "benchmark_metrics_functional.json"):
            if (target / filename).read_bytes() != (reference_output / filename).read_bytes():
                raise AssertionError(f"Offline repeat differs byte-for-byte in {filename}")
    if snapshot() != read_json(RECORD):
        raise AssertionError("Offline replay changed protected inputs")
    print("Five-arm functional observations and aggregate metrics are byte-identical after offline replay.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
    if args.repeat:
        repeat(args.source, "regression_30", OUTPUT)
        repeat(args.source, "holdout_8", HOLDOUT / "results")

"""Replay two minimal retention variants against the locked five-arm evidence."""

from __future__ import annotations

import argparse
import ast
from contextlib import contextmanager
import csv
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from audit_evidence_history import round_history
from benchmark_systems import CI_CONTROLS, NativeArm, Workspace
from common import ROOT, SEED, SOURCE, TIMESTAMP, edit_policy, export_frozen, git, read_json, review_anchor, trajectories, write_json
from run_benchmark import HARDENED, SIMPLE, EngineSnapshot, aggregate, score, score_evidence_generations, write_csv
from verify_isolation import digest

COV = "b3_cov"
INV = "b3_cov_inv"
ARMS = (SIMPLE, COV, INV, HARDENED)
LABELS = dict(zip(ARMS, ("B3", "B3+cov", "B3+cov+inv", "AGM-Hardened"), strict=True))
MATRIX_HASH = "a097763998f7c0882af6a30442580302c64ba5ddbd0bc1dae516608b9fc17a99"
DATASETS = (
    ("regression_30", "strict_five_arm", "trajectories_ground_truth.json", ("all", "synthetic_12", "real_pr_18")),
    ("holdout_8", "holdout_8/results", "holdout_8/holdout_ground_truth.json",
     ("all", "holdout_synthetic_2", "holdout_real_6")),
)
METRICS = ("safe_retention_recall", "retention_precision", "stale_evidence_reuse_rate",
           "generation_retention_precision", "incorrect_attestation_retention_rate",
           "unnecessary_human_reattestation_rate")


def check_inputs(source):
    manifest = read_json(ROOT / "final_hardened_commit.json")
    holdout_lock = read_json(ROOT / "holdout_8/holdout_lock.json")
    sha = manifest["hardened_sha"]
    assert git(source, "rev-parse", f"{sha}^{{commit}}").decode().strip() == sha == holdout_lock["hardened_sha"]
    assert digest(ROOT / "strict_evidence_confusion_matrix.csv") == MATRIX_HASH
    assert digest(ROOT / "final_hardened_commit.json") == holdout_lock["engine_lock_file_sha256"]
    for name, expected in manifest["harness_source_sha256"].items():
        assert digest(ROOT / name) == expected
    for name, expected in holdout_lock["sha256"].items():
        assert digest(ROOT / "holdout_8" / name) == expected
    for name, expected in read_json(ROOT / "strict_five_arm/benchmark_run_metadata.json")["frozen_input_sha256"].items():
        assert digest(ROOT / name) == expected
    return {"commit": sha, "main_matrix_sha256": MATRIX_HASH,
            "holdout_lock_sha256": digest(ROOT / "holdout_8/holdout_lock.json")}


def coverage_for(key, obligation, latest):
    if key in {"O-SUMMARY", "O-CHANGED-FILES"}:
        return set(latest)
    if key in CI_CONTROLS:
        return {p for p in latest if not p.startswith(("docs/", "README"))}
    return set(obligation.affected_scope)


def decide(mode, key, old, required, touched, old_inventory, new_inventory):
    if mode == INV and key == "O-CHANGED-FILES":
        return old_inventory != new_inventory, "inventory_changed" if old_inventory != new_inventory else "inventory_unchanged"
    if required - old:
        return True, "coverage_expanded"
    if old & touched:
        return True, "declared_path_touched"
    return False, "declared_paths_disjoint_and_coverage_complete"


@contextmanager
def variant(engine, mode, trace):
    """Replace only the one B3 predicate in a temporary in-memory function."""
    from agm.vnext import service
    from agm.vnext.revision import evidence_impacted

    original = service.GovernanceService.resubmit
    source = (engine / "src/agm/vnext/service.py").read_text(encoding="utf-8")
    definition = next(node for node in ast.walk(ast.parse(source))
                      if isinstance(node, ast.FunctionDef) and node.name == "resubmit")
    old_predicate = ast.parse("bool({normalize_path(path) for path in item.affected_scope} & touched)", mode="eval").body
    replacement = ast.parse("cov_predicate(item, touched, latest_paths, previous_paths, current_obligations, affected_ids, changed_obligations)", mode="eval").body
    matches = [node for node in ast.walk(definition)
               if isinstance(node, ast.Assign) and ast.dump(node.value) == ast.dump(old_predicate)]
    if len(matches) != 1:
        raise RuntimeError("The locked B3 predicate changed")
    matches[0].value = ast.copy_location(replacement, matches[0].value)

    def predicate(item, touched, latest, previous, obligations, reported, changed):
        old = {service.normalize_path(p) for p in item.affected_scope}
        decision = False
        for key in item.obligation_ids:
            current = obligations.get(key)
            needed = coverage_for(key, current, latest) if current is not None else set()
            reject, reason = decide(mode, key, old, needed, touched, previous, latest)
            trace[item.id, key] = {
                "prior_declared_paths": sorted(old), "current_required_paths": sorted(needed),
                "uncovered_paths": sorted(needed - old), "touched_declared_paths": sorted(touched & old),
                "variant_rule": reason, "declared_repair": key in reported,
                "semantic_rule_impact": evidence_impacted(
                    item, touched=touched, inventory_changed=latest != previous,
                    changed_obligations=changed, obligations=obligations),
                "compiled_scope_or_definition_changed": key in changed,
            }
            decision |= reject
        return decision

    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
                              definition], type_ignores=[])
    scope = vars(service) | {"cov_predicate": predicate}
    exec(compile(ast.fix_missing_locations(module), "<f237a7d sensitivity adapter>", "exec"), scope)
    service.GovernanceService.resubmit = scope["resubmit"]
    try:
        yield
    finally:
        service.GovernanceService.resubmit = original


def residual_cause(diag, hardened_kept):
    if not diag:
        return "Common guard or record availability. See per-round native assessment."
    if hardened_kept:
        if diag["variant_rule"] == "declared_path_touched":
            return "B3+cov treats a file-content edit as invalidating the inventory. Hardened checks the inventory itself."
        return "B3+cov checks the expanded fixture dependency footprint. Hardened evaluates the compiled scope and its repair selection."
    if diag["declared_repair"]:
        return "Hardened includes an explicit repair-scope extension outside the literal path intersection."
    if diag["compiled_scope_or_definition_changed"]:
        return "Hardened checks compiled scope or source changes, including contraction or source changes with no uncovered path."
    if diag["semantic_rule_impact"]:
        return "Hardened checks the compiled obligation scope in addition to the old declaration."
    return "Earlier generation decisions differed. Compare the old record IDs and native validity assessments."


def run_dataset(workspace, hardened, dataset, directory, truth_path):
    from agm.vnext.runtime import DemoExecutionContext, use_execution_context

    reference = read_json(ROOT / directory / "benchmark_round_observations.json")["rows"]
    observed = {(r["trajectory"], r["round"], r["system"]): r for r in reference}
    truth = read_json(ROOT / truth_path)
    corpus = trajectories(read_json(ROOT / "holdout_8/holdout_8.json") if dataset == "holdout_8" else None)
    residuals, rows = [], []
    for track in corpus:
        tid = track["id"]
        anchor = review_anchor(track["rounds"][0])
        arms, projects, contexts = {}, {}, {}
        for mode in (COV, INV):
            root = workspace / f"{tid}-{mode}"
            copytree(hardened / ".agm", root / ".agm")
            copytree(hardened / "skills", root / "skills")
            arms[mode] = NativeArm(root, track, track["rounds"][0]["files_by_surface"][anchor][1],
                                   retention_mode="path_intersection")
            projects[mode] = Workspace(root)
            contexts[mode] = DemoExecutionContext(f"{tid}-{mode}", TIMESTAMP, str(SEED).encode())
        previous = {}
        for event, expected in zip(track["rounds"], truth[tid]["rounds"], strict=True):
            number = event["number"]
            baseline = observed[tid, number, SIMPLE]
            hard = observed[tid, number, HARDENED]
            rows.extend((baseline, hard))
            cohort = set(expected["prior_evidence"]) - set(baseline["effects"]["excluded_unsupported_prior_evidence"])
            old_ref = [observed[tid, number - 1, arm]["observed"] for arm in (SIMPLE, HARDENED)] if number > 1 else []
            signed = set(expected["prior_attestations"]).intersection(*(r["end_attestations"] for r in old_ref))
            for mode in (COV, INV):
                trace = {}
                projects[mode].materialize(event)
                if event.get("policy_edit"):
                    edit_policy(projects[mode].root)
                with use_execution_context(contexts[mode]), variant(hardened, mode, trace):
                    state, elapsed = arms[mode].round(event, baseline["report_input"])
                for field in ("blocking", "fresh_compile_blocking", "policy_snapshot_fingerprint",
                              "pre_independent_status", "contribution_fingerprint", "guard"):
                    assert state[field] == hard["observed"][field], (tid, number, mode, field)
                prior = previous.get(mode)
                if prior is not None:
                    assert cohort <= prior["end_evidence"].keys()
                    assert signed <= prior["end_attestations"].keys()
                counts, effects = score(expected, state, prior, cohort, signed)
                assert all(counts[k][1] == baseline["counts"][k][1] for k in (
                    "stale_evidence_reuse_rate", "safe_retention_recall",
                    "incorrect_attestation_retention_rate", "unnecessary_human_reattestation_rate"))
                row = dict(baseline, system=mode, observed=state, effects=effects, counts=counts,
                           governance_computation_overhead_ms=elapsed)
                row["evidence_history"] = round_history(truth, row)
                row["historical_resurrection_count"] = sum(
                    e["first_unsound_round"] is not None and e["reactivated"] for e in row["evidence_history"])
                rows.append(row)
                if prior is not None:
                    for key in sorted(cohort):
                        current_record = prior["end_evidence"][key]
                        hard_record = old_ref[1]["end_evidence"][key]
                        kept = current_record in state["pre_evidence"].get(key, [])
                        hard_kept = hard_record in hard["observed"]["pre_evidence"].get(key, [])
                        if kept != hard_kept:
                            diag = trace.get((current_record, key), {})
                            residuals.append({
                                "dataset": dataset, "trajectory": tid, "round": number, "variant": mode,
                                "obligation": key, "truth": expected["prior_evidence"][key]["decision"],
                                "variant_retained": kept, "hardened_retained": hard_kept,
                                "root_cause": residual_cause(diag, hard_kept), "trace": diag,
                            })
                previous[mode] = state
        for mode in (COV, INV):
            with use_execution_context(contexts[mode]):
                assert arms[mode].close() == {"state": "closed", "receipt": True}
        print(f"{dataset} {tid}: {len(track['rounds'])} rounds x 2", flush=True)
    score_evidence_generations(rows, truth)
    return rows, residuals


def summarize(csv_rows, differences):
    lines = ["# B3 coverage sensitivity", "",
             "Values are proportions. ‘—’ means no denominator. History is counted per evidence record × later round.", "",
             "Two variants execute the exact locked service, with only the B3 retention predicate replaced in memory. "
             "The coverage footprint is each current compiled obligation scope, the cumulative inventory for summary/inventory, "
             "and the executable fixture inputs for test command and artifact. The inventory variant overrides only O-CHANGED-FILES. "
             "The algorithm never reads truth labels. B3 and Hardened observations are taken from the locked runs.", "",
             "## Same-cohort comparison", "",
             "| Dataset / subset | Arm | Total = safe + invalid | TP / FN / FP / TN | Recall / Precision / FPR | Generation precision | History | Signoff wrong / unnecessary |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in csv_rows:
        ratio = lambda key: f"{float(row[key]):.2%}" if row[key] else "—"
        matrix = " / ".join(str(row[k]) for k in ("TP", "FN", "FP", "TN"))
        sizes = f"{row['total_prior_evidence']} = {row['safe_retainable']} + {row['should_invalidate']}"
        lines.append(f"| {row['dataset']} / {row['group']} | {LABELS[row['system']]} | {sizes} | {matrix} | "
                     f"{' / '.join(map(ratio, METRICS[:3]))} | {ratio(METRICS[3])} | "
                     f"{row['historical_resurrection_count']} | {' / '.join(map(ratio, METRICS[4:]))} |")
    lines += ["", "## Adjacent decisions that differ from Hardened", "",
              "The trace records the actual previous record's declared paths, the recompiled required paths, "
              "and the common semantic engine's repair-scope and compiled-scope flags.", "",
              "| Dataset | Trajectory / round | Variant | Obligation | Truth | Variant / Hardened | Cause |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in differences:
        result = "/".join("retain" if row[key] else "invalidate" for key in ("variant_retained", "hardened_retained"))
        lines.append(f"| {row['dataset']} | {row['trajectory']} / {row['round']} | {LABELS[row['variant']]} | "
                     f"{row['obligation']} | {row['truth']} | {result} | {row['root_cause']} |")
    (HERE / "b3_cov_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    before = check_inputs(args.source)
    assert decide(COV, "O-SUMMARY", {"a"}, {"a", "b"}, {"b"}, {"a"}, {"a", "b"})[0]
    assert not decide(INV, "O-CHANGED-FILES", {"a"}, {"a"}, {"a"}, {"a"}, {"a"})[0]
    reference = {(r["dataset"], r["group"], r["system"]): r for r in
                 csv.DictReader((ROOT / "strict_evidence_confusion_matrix.csv").read_text(encoding="utf-8-sig").splitlines())}
    keys = ("total_prior_evidence", "safe_retainable", "should_invalidate", "TP", "FN", "FP", "TN",
            "historical_resurrection_count", "historical_resurrection_unique_records")
    matrix, differences = [], []
    with TemporaryDirectory(prefix=".cov-", dir=HERE) as directory:
        workspace = Path(directory)
        hardened = workspace / "engine"
        export_frozen(args.source, hardened, before["commit"])
        with EngineSnapshot(hardened).active():
            for dataset, result_dir, truth_path, groups in DATASETS:
                base = workspace / dataset
                base.mkdir()
                observations, delta = run_dataset(base, hardened, dataset, result_dir, truth_path)
                assert len(observations) == 4 * (82 if dataset == "regression_30" else 22)
                differences.extend(delta)
                for group in groups:
                    for arm in ARMS:
                        result = aggregate([r for r in observations if r["system"] == arm and
                                            (group == "all" or r["subset"] == group)])
                        matched = reference[dataset, group, arm if arm in (SIMPLE, HARDENED) else SIMPLE]
                        for key in keys if arm in (SIMPLE, HARDENED) else keys[:3]:
                            assert str(result[key]) == matched[key], (dataset, group, arm, key)
                        assert result["TP"] + result["FN"] + result["FP"] + result["TN"] == result["total_prior_evidence"]
                        columns = list(keys)
                        for metric in METRICS:
                            columns.extend((metric, metric + "_numerator", metric + "_denominator"))
                        matrix.append({"dataset": dataset, "group": group, "system": arm} |
                                      {key: result[key] for key in columns})
    assert check_inputs(args.source) == before
    write_csv(HERE / "b3_cov_confusion_matrix.csv", matrix)
    write_json(HERE / "b3_cov_residual_trace.json", differences)
    write_json(HERE / "b3_cov_verification.json", before | {"output_cells": len(matrix), "native_rounds": 208,
               "reference_rounds": 208, "residual_records": len(differences)})
    summarize(matrix, differences)


if __name__ == "__main__":
    main()

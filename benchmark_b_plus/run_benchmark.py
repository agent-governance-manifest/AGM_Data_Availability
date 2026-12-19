"""Offline, 30-trajectory B+ evaluator and metrics exporter."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
import math
from pathlib import Path
import platform
import random
import re
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from shutil import copytree
from time import perf_counter_ns

from audit_evidence_history import round_history
from benchmark_systems import NativeArm, PlatformArm, Workspace, path_policy, report_input
from common import (FREEZE, ROOT, SEED, SOURCE, TIMESTAMP, edit_policy, export_frozen, git,
                    projected, read_json, review_anchor, stable_hash, trajectories, write_json)
from verify_isolation import FROZEN_INPUTS, RECORD, digest

BASELINE = "realistic_platform_ci_checklist"
ABLATION = "agm_hardened_no_retention"
SIMPLE = "agm_hardened_path_intersection"
FULL = "agm_6939a66_pre_hardening"
HARDENED = "agm_vnext_hardened"
SYSTEMS = (BASELINE, ABLATION, SIMPLE, FULL, HARDENED)
HARDENED_MODES = {ABLATION: "none", SIMPLE: "path_intersection", HARDENED: "semantic"}
NATIVE = (*HARDENED_MODES, FULL)
OUTPUT = ROOT / "strict_five_arm"
HOLDOUT = ROOT / "holdout_8"
COMMIT_RECORD = ROOT / "final_hardened_commit.json"
METRICS = ("stale_evidence_reuse_rate", "missed_blocking_obligations_rate",
           "unnecessary_revalidation_rate", "incorrect_attestation_retention_rate",
           "unnecessary_human_reattestation_rate", "safe_retention_recall", "retention_precision",
           "generation_safe_retention_recall", "generation_retention_precision")
ARM_LABELS = dict(zip(SYSTEMS, ("B1", "B2", "B3", "AGM-6939a66", "AGM-Hardened"), strict=True))


def score(expected, observed, previous, common_evidence, common_attestations):
    missing = sorted(set(expected["blocking_obligations"]) - set(observed["blocking"]))
    extra = sorted(set(observed["blocking"]) - set(expected["blocking_obligations"]))
    counts = {metric: [0, 0] for metric in METRICS}
    counts[METRICS[1]] = [len(missing), len(expected["blocking_obligations"])]
    effects = {"missed": missing, "extra": extra, "stale_evidence": [], "unnecessary_evidence": [],
               "stale_attestations": [], "unnecessary_attestations": [],
               "excluded_unsupported_prior_evidence": sorted(set(expected["prior_evidence"]) - common_evidence)}
    if previous is None:
        return counts, effects
    for key in sorted(common_evidence):
        label = expected["prior_evidence"][key]["decision"]
        prior_id = previous["end_evidence"][key]
        actual = observed["pre_evidence"].get(key, [])
        retained = prior_id in (actual if isinstance(actual, list) else [actual])
        if label in {"invalidate", "retired"}:
            counts[METRICS[0]][1] += 1
            if retained:
                counts[METRICS[0]][0] += 1
                effects["stale_evidence"].append(key)
        elif label == "retain":
            counts[METRICS[2]][1] += 1
            if not retained:
                counts[METRICS[2]][0] += 1
                effects["unnecessary_evidence"].append(key)
    for key in sorted(common_attestations):
        label = expected["prior_attestations"][key]["decision"]
        prior_id = previous["end_attestations"][key]
        if label in {"invalidate", "retired"}:
            counts[METRICS[3]][1] += 1
            if observed["pre_attestations"].get(key) == prior_id:
                counts[METRICS[3]][0] += 1
                effects["stale_attestations"].append(key)
        elif label == "retain":
            counts[METRICS[4]][1] += 1
            if observed["end_attestations"].get(key) != prior_id:
                counts[METRICS[4]][0] += 1
                effects["unnecessary_attestations"].append(key)
    tp = counts[METRICS[2]][1] - counts[METRICS[2]][0]
    fp = counts[METRICS[0]][0]
    counts["safe_retention_recall"] = [tp, counts[METRICS[2]][1]]
    counts["retention_precision"] = [tp, tp + fp]
    return counts, effects


def score_evidence_generations(rows, truth):
    """Use every accepted prior record for precision, including reactivated generations."""
    last = {}
    for row in rows:
        case_rounds = truth[row["trajectory"]]["rounds"]
        number = row["round"]
        expected = case_rounds[number - 1]
        key = (row["trajectory"], row["system"])
        prev = last.get(key, {})
        safe, unsound = defaultdict(list), defaultdict(list)
        for obligation, records in row["observed"]["pre_evidence"].items():
            for identifier in ([records] if isinstance(records, str) else records):
                issuance = re.fullmatch(r"(?:fixture|B1|B3)-r(\d+)-(O-[A-Z-]+)", identifier)
                if issuance is None or issuance[2] != obligation or not 0 < int(issuance[1]) < number:
                    raise ValueError(f"Unknown retained binding at {key} r{number}: {identifier}")
                origin = int(issuance[1])
                sound = (
                    obligation in case_rounds[origin - 1]["current_evidence"]
                    and all(event["prior_evidence"].get(obligation, {}).get("decision") == "retain"
                            for event in case_rounds[origin:number])
                )
                (safe if sound else unsound)[obligation].append(identifier)

        comparable_safe = {
            obligation for obligation, old in expected["prior_evidence"].items()
            if old["decision"] == "retain"
            and obligation not in row["effects"]["excluded_unsupported_prior_evidence"]
        }
        recalled = sum(prev.get(obligation) in safe.get(obligation, []) for obligation in comparable_safe)
        safe_count = sum(map(len, safe.values()))
        row["counts"]["generation_safe_retention_recall"] = [recalled, len(comparable_safe)]
        row["counts"]["generation_retention_precision"] = [
            safe_count, safe_count + sum(map(len, unsound.values()))
        ]
        row["retained_evidence_generations"] = {"safe": dict(safe), "unsound": dict(unsound)}
        last[key] = row["observed"]["end_evidence"]


class EngineSnapshot:
    """Activate one verified Python package at a time and cache its own modules."""

    def __init__(self, root):
        self.root = root
        self.path = str(root / "src")
        self.modules = {}

    @contextmanager
    def active(self):
        def remove_agm():
            selected = {}
            for name in list(sys.modules):
                if name == "agm" or name.startswith("agm."):
                    selected[name] = sys.modules.pop(name)
            return selected

        original = remove_agm()
        sys.modules.update(self.modules)
        sys.path.insert(0, self.path)
        try:
            from agm.vnext import service
            if not Path(service.__file__).is_relative_to(self.root):
                raise RuntimeError("Resolved AGM import is outside the verified source snapshot")
            yield
        finally:
            self.modules = remove_agm()
            sys.modules.update(original)
            sys.path.remove(self.path)


def evaluate(workspace, frozen, hardened, corpus, truth):
    frozen_engine = EngineSnapshot(frozen)
    hardened_engine = EngineSnapshot(hardened)
    engines = {name: hardened_engine for name in HARDENED_MODES} | {FULL: frozen_engine}
    randomizer = random.Random(SEED)
    rows = []
    closures = {}
    initial_policy = path_policy(frozen)
    for t in corpus:
        anchor = review_anchor(t["rounds"][0])
        workspaces = {}
        arms = {}
        contexts = {}
        for idx, name in enumerate(SYSTEMS, 1):
            root = workspace / f"{t['id']}-{idx}"
            policy_root = hardened if name in HARDENED_MODES else frozen
            copytree(policy_root / ".agm", root / ".agm")
            copytree(policy_root / "skills", root / "skills")
            workspaces[name] = Workspace(root)
            if name == BASELINE:
                arms[name] = PlatformArm(root)
            else:
                with engines[name].active():
                    from agm.vnext.runtime import DemoExecutionContext, use_execution_context
                    namespace = "agm_vnext_full" if name == FULL else name
                    contexts[name] = (use_execution_context,
                                      DemoExecutionContext(f"{t['id']}-{namespace}", TIMESTAMP, str(SEED).encode()))
                arms[name] = NativeArm(root, t, t["rounds"][0]["files_by_surface"][anchor][1],
                                       retention_mode=HARDENED_MODES.get(name))
        previous = {}
        previous_event = None
        for event, expected in zip(t["rounds"], truth[t["id"]]["rounds"], strict=True):
            outputs = {}
            elapsed = {}
            report = report_input(event, previous_event, initial_policy) if previous_event else None
            ordering = list(SYSTEMS)
            randomizer.shuffle(ordering)
            for name in ordering:
                workspaces[name].materialize(event)
                if event.get("policy_edit"):
                    edit_policy(workspaces[name].root)
                if name in NATIVE:
                    activate, runtime = contexts[name]
                    with engines[name].active(), activate(runtime):
                        from agm.vnext.models import VNextError

                        started = perf_counter_ns()
                        try:
                            outputs[name], elapsed[name] = arms[name].round(event, report)
                        except VNextError as error:
                            if len(corpus) != 8:
                                raise
                            outputs[name] = arms[name].failed_round(error)
                            elapsed[name] = (perf_counter_ns() - started) / 1e6
                else:
                    outputs[name], elapsed[name] = arms[name].round(event)
            if previous:
                common_evidence = set(expected["prior_evidence"]).intersection(
                    *(item["end_evidence"] for item in previous.values()))
                common_attestations = set(expected["prior_attestations"]).intersection(
                    *(item["end_attestations"] for item in previous.values()))
            else:
                common_evidence, common_attestations = set(), set()
            for name in SYSTEMS:
                counts, effects = score(expected, outputs[name], previous.get(name),
                                        common_evidence, common_attestations)
                row = {
                    "trajectory": t["id"], "system": name, "subset": t["subset"], "stratum": t["stratum"],
                    "repo": t.get("repo"), "pr": t.get("pr"), "round": event["number"], "sha": event.get("sha"),
                    "surface_delta": sorted({event["files_by_surface"][p][0] for p in event["delta"]}),
                    "report_input": report, "truth_blocking": expected["blocking_obligations"],
                    "counts": counts, "effects": effects, "observed": outputs[name],
                    "oracle_safe_evidence_opportunities": sum(
                        item["decision"] == "retain" for item in expected["prior_evidence"].values()
                    ),
                    "oracle_total_prior_evidence": len(expected["prior_evidence"]),
                    "governance_computation_overhead_ms": elapsed[name],
                }
                row["evidence_history"] = round_history(truth, row)
                row["historical_resurrection_count"] = sum(
                    item["first_unsound_round"] is not None and item["reactivated"]
                    for item in row["evidence_history"]
                )
                rows.append(row)
            previous, previous_event = outputs, event
        closures[t["id"]] = {BASELINE: {"state": "model_closed_offline", "receipt": False}}
        for name in NATIVE:
            activate, runtime = contexts[name]
            with engines[name].active(), activate(runtime):
                from agm.vnext.models import VNextError
                try:
                    closures[t["id"]][name] = arms[name].close()
                except VNextError as error:
                    if len(corpus) != 8:
                        raise
                    closures[t["id"]][name] = {"state": "close_failed", "receipt": False, "error": str(error)}
        print(f"{t['id']}: {len(t['rounds'])} rounds x {len(SYSTEMS)}", flush=True)
    return rows, closures


def aggregate(rows):
    distribution = [x["governance_computation_overhead_ms"] for x in rows]
    result = {
        "trajectories": len({x["trajectory"] for x in rows}), "rounds": len(rows),
        "revision_rounds_after_initial": sum(row["round"] > 1 for row in rows),
        "safe_retention_opportunity_rounds": sum(row["counts"]["safe_retention_recall"][1] > 0 for row in rows),
        "safe_evidence_opportunities": sum(row["counts"]["safe_retention_recall"][1] for row in rows),
        "oracle_safe_evidence_opportunities": sum(row["oracle_safe_evidence_opportunities"] for row in rows),
        "historical_resurrection_count": sum(row["historical_resurrection_count"] for row in rows),
        "historical_resurrection_unique_records": len({
            (row["trajectory"], item["evidence_id"]) for row in rows for item in row["evidence_history"]
            if item["first_unsound_round"] is not None and item["reactivated"]
        }),
        "engine_failure_rounds": sum("engine_error" in row["observed"] for row in rows),
    }
    for metric in METRICS:
        numerator = sum(row["counts"][metric][0] for row in rows)
        denominator = sum(row["counts"][metric][1] for row in rows)
        result[metric] = f"{numerator / denominator:.9f}" if denominator else ""
        result[f"{metric}_numerator"] = numerator
        result[f"{metric}_denominator"] = denominator
    tp, safe = (result[f"safe_retention_recall_{suffix}"] for suffix in ("numerator", "denominator"))
    fp, invalid = (result[f"stale_evidence_reuse_rate_{suffix}"] for suffix in ("numerator", "denominator"))
    result.update(total_prior_evidence=safe + invalid, safe_retainable=safe, should_invalidate=invalid,
                  TP=tp, FN=safe-tp, FP=fp, TN=invalid-fp,
                  oracle_total_prior_evidence=sum(row["oracle_total_prior_evidence"] for row in rows))
    result["prior_evidence_excluded"] = result["oracle_total_prior_evidence"] - result["total_prior_evidence"]
    result["governance_computation_overhead_ms_median"] = f"{statistics.median(distribution):.6f}"
    result["governance_computation_overhead_ms_p95"] = f"{sorted(distribution)[math.ceil(.95 * len(distribution)) - 1]:.6f}"
    return result


def tables(rows):
    summaries, details = [], []
    groups = defaultdict(list)
    per_trajectory = defaultdict(list)
    for row in rows:
        name = row["system"]
        groups["all", "all", name].append(row)
        groups["subset", row["subset"], name].append(row)
        groups["scenario", f"{row['subset']}/{row['stratum']}", name].append(row)
        if row["repo"]:
            groups["repo", row["repo"], name].append(row)
        per_trajectory[row["trajectory"], name].append(row)
    for (layer, group, system), values in groups.items():
        summaries.append({"layer": layer, "group": group, "system": system, **aggregate(values)})
    for (tid, system), values in per_trajectory.items():
        row = values[0]
        details.append({"trajectory": tid, "subset": row["subset"], "stratum": row["stratum"],
                        "repo": row["repo"], "pr": row["pr"], "system": system, **aggregate(values)})
    return summaries, details


def write_csv(path, values):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        sink = csv.DictWriter(handle, fieldnames=values[0])
        sink.writeheader()
        sink.writerows(values)


def write_metrics_markdown(path, summaries):
    lines = ["# B+ 五臂指标", "",
             "比率以百分比和分子/分母显示。空分母显示「—」。耗时单位为毫秒。", ""]
    is_holdout = any(item["group"] == "holdout_real_6" for item in summaries)
    groups = (("all", "留出 8 条"), ("holdout_synthetic_2", "构造留出 2 条"),
              ("holdout_real_6", "真实 PR 留出 6 条")) if is_holdout else (
              ("all", "全部回归 30 条"), ("synthetic_12", "构造 12 条"), ("real_pr_18", "真实 PR 18 条"))
    for group, label in groups:
        lines.extend([f"## {label}", "",
                      "| 系统 | 总轮次 | 首轮后修订 | 有安全证据可留的轮次 | 安全证据机会数 | 证据错放 | 义务漏检 | 多余重验 | 签认错留 | 多余重签 | 安全保留召回率 | 保留精确率 | 历史复活 | 中位数 / P95 |",
                      "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
        grouped = {item["system"]: item for item in summaries if item["group"] == group}
        for arm in SYSTEMS:
            item = grouped[arm]
            cells = [ARM_LABELS[arm], item["rounds"], item["revision_rounds_after_initial"],
                     item["safe_retention_opportunity_rounds"], item["safe_evidence_opportunities"]]
            for metric in METRICS[:7]:
                value = item[metric]
                num, den = (item[f"{metric}_{suffix}"] for suffix in ("numerator", "denominator"))
                cells.append(f"{float(value):.2%} ({num}/{den})" if den else "—")
            cells.extend([item["historical_resurrection_count"],
                          f"{float(item['governance_computation_overhead_ms_median']):.2f} / "
                          f"{float(item['governance_computation_overhead_ms_p95']):.2f}"])
            lines.append("| " + " | ".join(map(str, cells)) + " |")
        lines.append("")
    lines.extend(["## 证据保留 2×2", "",
                  "机会单位为上一轮各臂共同具备的一个证据控制，历史复活按证据记录 × 后续轮次统计。", "",
                  "| 子集 | 系统 | 真值机会 | 排除 | 总机会 | 可保留 | 应失效 | TP | FN | FP | TN |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for group, label in groups:
        for item in summaries:
            if item["group"] == group:
                cells = [label, ARM_LABELS[item["system"]]] + [item[k] for k in (
                    "oracle_total_prior_evidence", "prior_evidence_excluded", "total_prior_evidence",
                    "safe_retainable", "should_invalidate", "TP", "FN", "FP", "TN")]
                lines.append("| " + " | ".join(map(str, cells)) + " |")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def integrity_check(rows, closures, corpus, truth):
    holdout = len(corpus) == 8
    assert Counter(t["subset"] for t in corpus) == (
        {"holdout_synthetic_2": 2, "holdout_real_6": 6} if holdout else {"synthetic_12": 12, "real_pr_18": 18})
    quota = 2 if holdout else 6
    assert Counter(t["repo"] for t in corpus if "repo" in t) == {
        "django/django": quota, "eslint/eslint": quota, "astral-sh/uv": quota}
    total_rounds = sum(len(t["rounds"]) for t in corpus)
    assert len(rows) == total_rounds * len(SYSTEMS)
    by_input = defaultdict(dict)
    for row in rows:
        by_input[row["trajectory"], row["round"]][row["system"]] = row
    for t in corpus:
        assert 2 <= len(t["rounds"]) <= 4
        if "repo" in t:
            assert all(x["sha"] == y["parent"] for x, y in zip(t["rounds"], t["rounds"][1:]))
            assert t["rounds"][-1]["active"] == t["pr_paths"]
        for event, expected in zip(t["rounds"], truth[t["id"]]["rounds"], strict=True):
            arms = by_input[t["id"], event["number"]]
            assert set(arms) == set(SYSTEMS)
            native = [arms[key]["observed"] for key in NATIVE]
            hardened = arms[HARDENED]["observed"]
            if not holdout:
                assert all(o["fresh_compile_blocking"] == expected["blocking_obligations"] for o in native)
                assert all(o["state"] == "ready_for_human_decision" for o in native)
                assert hardened["case_changed_files"] == projected(event["active"], event)
                for field in ("blocking", "contribution_fingerprint", "policy_snapshot_fingerprint", "pre_independent_status"):
                    assert all(arms[key]["observed"][field] == hardened[field] for key in HARDENED_MODES)
            assert not arms[ABLATION]["observed"]["pre_evidence"] and not arms[ABLATION]["observed"]["pre_attestations"]
            assert not arms[BASELINE]["observed"]["pre_attestations"]
            for metric in METRICS:
                if metric not in {"retention_precision", "generation_retention_precision"}:
                    assert len({row["counts"][metric][1] for row in arms.values()}) == 1
                assert all(0 <= row["counts"][metric][0] <= row["counts"][metric][1] for row in arms.values())
        if not holdout:
            assert all(closures[t["id"]][name] == {"state": "closed", "receipt": True} for name in NATIVE)
    return total_rounds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--hardened-sha")
    parser.add_argument("--dataset", choices=("regression_30", "holdout_8"), default="regression_30")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--rescore-recorded", action="store_true",
                        help="Recompute reports from measured observations without rerunning wall-clock timings.")
    args = parser.parse_args()
    args.output = args.output or (HOLDOUT / "results" if args.dataset == "holdout_8" else OUTPUT)
    if args.output.resolve() in {ROOT, ROOT / "five_arm", HOLDOUT}:
        parser.error("Use a separate output directory to preserve existing results and lock files")
    hardened_sha = args.hardened_sha or read_json(COMMIT_RECORD)["hardened_sha"]
    ancestor = git(args.source, "merge-base", FREEZE, hardened_sha).decode().strip()
    if ancestor != FREEZE or hardened_sha != read_json(COMMIT_RECORD)["hardened_sha"]:
        raise ValueError("Use the locked hardened commit descended from the frozen commit")
    protected = read_json(RECORD)["benchmark_inputs"]
    if {name: digest(ROOT / name) for name in FROZEN_INPUTS} != protected:
        raise ValueError("A frozen benchmark input changed")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.dataset == "holdout_8":
        lock = read_json(HOLDOUT / "holdout_lock.json")
        if lock["hardened_sha"] != hardened_sha or any(
            digest(HOLDOUT / filename) != expected for filename, expected in lock["sha256"].items()
        ) or digest(COMMIT_RECORD) != lock["engine_lock_file_sha256"]:
            raise ValueError("Holdout data or engine differs from the preregistered lock")
        corpus = trajectories(read_json(HOLDOUT / "holdout_8.json"))
        truth = read_json(HOLDOUT / "holdout_ground_truth.json")
    else:
        corpus = trajectories()
        truth = read_json(ROOT / "trajectories_ground_truth.json")
    if args.rescore_recorded:
        recorded = read_json(args.output / "benchmark_run_metadata.json")
        if (recorded["freeze"]["commit"] != FREEZE or recorded["hardened"]["commit"] != hardened_sha
                or recorded["fixture_hash"] != stable_hash(corpus) or recorded["truth_hash"] != stable_hash(truth)):
            raise ValueError("Measured observations do not match these commits and frozen inputs")
        freeze_info, hardened_info = recorded["freeze"], recorded["hardened"]
        measured = read_json(args.output / "benchmark_round_observations.json")
        rows, closures = measured["rows"], measured["closures"]
    else:
        with TemporaryDirectory(prefix=".run-", dir=ROOT) as directory:
            workspace = Path(directory)
            frozen = workspace / "frozen"
            hardened = workspace / "hardened"
            freeze_info = export_frozen(args.source, frozen)
            hardened_info = export_frozen(args.source, hardened, hardened_sha)
            rows, closures = evaluate(workspace, frozen, hardened, corpus, truth)
    score_evidence_generations(rows, truth)
    total_rounds = integrity_check(rows, closures, corpus, truth)
    summaries, details = tables(rows)
    deterministic = [{key: value for key, value in row.items() if key != "governance_computation_overhead_ms"} for row in rows]
    git_version = subprocess.check_output(["git", "--version"], text=True).strip()
    functional = {"rows": deterministic, "closures": closures}
    metadata = {
        "freeze": freeze_info, "hardened": hardened_info, "seed": SEED,
        "dataset": args.dataset, "retention_modes": HARDENED_MODES,
        "trajectories": len(corpus), "rounds_per_system": total_rounds,
        "timed_rounds": len(rows), "python": platform.python_version(), "os": platform.platform(),
        "git": git_version, "functional_hash": stable_hash(functional),
        "truth_hash": stable_hash(truth), "fixture_hash": stable_hash(corpus), "frozen_input_sha256": protected,
    }
    if {name: digest(ROOT / name) for name in FROZEN_INPUTS} != protected:
        raise ValueError("A frozen benchmark input changed during evaluation")
    write_csv(args.output / "benchmark_results_summary.csv", summaries)
    write_csv(args.output / "benchmark_results_by_trajectory.csv", details)
    matrix_fields = ("group", "system", "oracle_total_prior_evidence", "prior_evidence_excluded",
                     "total_prior_evidence", "safe_retainable", "should_invalidate", "TP", "FN", "FP", "TN",
                     "safe_retention_recall", "retention_precision", "stale_evidence_reuse_rate",
                     "historical_resurrection_count", "historical_resurrection_unique_records",
                     "engine_failure_rounds")
    write_csv(args.output / "evidence_confusion_matrix.csv",
              [{field: row[field] for field in matrix_fields} for row in summaries if row["layer"] in {"all", "subset"}])
    write_metrics_markdown(args.output / "five_arm_metrics.md", summaries)
    write_json(args.output / "benchmark_metrics_functional.json", {
        table: [{key: value for key, value in row.items() if not key.startswith("governance_computation_overhead_ms")}
                for row in values]
        for table, values in (("summary", summaries), ("by_trajectory", details))
    })
    write_json(args.output / "benchmark_round_observations.json", {"rows": rows, "closures": closures})
    write_json(args.output / "benchmark_round_functional.json", functional)
    write_json(args.output / "benchmark_run_metadata.json", metadata)
    print(f"Verified {len(corpus)} trajectories, {total_rounds} rounds per system.")
    print(f"Deterministic functional hash: {metadata['functional_hash']}")


if __name__ == "__main__":
    main()

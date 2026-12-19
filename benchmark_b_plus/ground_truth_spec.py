"""Reference labels from declarative policy and observed path changes only."""

from __future__ import annotations

import argparse
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path
from tempfile import TemporaryDirectory

from common import (ASSURANCE, PROFILE, ROOT, SOURCE, POLICY_EDIT, export_frozen,
                    review_anchor, trajectories, write_json, yaml_read)

ENTRYPOINTS = (".agm/**", "AGENTS.md", "CLAUDE.md")
CI_IDS = {"O-TEST-COMMAND", "O-ARTIFACT"}
EXECUTABLE_SURFACES = {"tests", "core", "config", "auth-security", "ci-workflow", "governance"}


def profile_obligations(document, selected):
    profiles = {profile["id"]: profile for profile in document}
    result = set()
    while selected:
        entry = profiles[selected]
        result.update(entry.get("obligation_ids", []))
        selected = entry.get("extends")
    return result


def read_policy(root):
    policy = root / ".agm"
    return {
        "risk": yaml_read(policy / "policies/risk_rules.yml"),
        "interaction": yaml_read(policy / "policies/interaction_rules.yml")["interaction_rules"],
        "definitions": {entry["id"]: entry for entry in
                        yaml_read(policy / "policies/evidence_profiles.yml")["obligations"]},
        "profiles": profile_obligations(yaml_read(policy / "profiles/autonomy_profiles.yml")["autonomy_profiles"], PROFILE)
        | profile_obligations(yaml_read(policy / "profiles/assurance_profiles.yml")["assurance_profiles"], ASSURANCE),
    }


def compile_reference(policy, event, epoch):
    risk = policy["risk"]
    matched = defaultdict(set)
    definitions = {rule["id"]: rule for rule in risk["risk_rules"]}
    fallback = risk["fallback"]
    definitions[fallback["rule_id"]] = fallback
    for original in event["active"]:
        _, virtual = event["files_by_surface"][original]
        selected = set()
        for key, rule in definitions.items():
            selectors = rule.get("selectors", {})
            patterns = tuple(selectors.get("paths", []))
            if selectors.get("governance_entrypoint"):
                patterns += ENTRYPOINTS
            if any(fnmatchcase(virtual.casefold(), pattern.casefold()) for pattern in patterns):
                selected.add(key)
        for key in selected or {fallback["rule_id"]}:
            matched[key].add(original)
    obligations = defaultdict(lambda: {"sources": set(), "policy_scope": set(), "interaction": False})

    def collect(source, ids, scope, *, interaction=False):
        for key in ids:
            obligations[key]["sources"].add(source)
            obligations[key]["policy_scope"].update(scope)
            obligations[key]["interaction"] |= interaction

    for key, scope in matched.items():
        ids = set(definitions[key]["obligation_ids"])
        if epoch and key == POLICY_EDIT["rule"]:
            ids.add(POLICY_EDIT["add"])
        collect(key, ids, scope)
    for rule in policy["interaction"]:
        if set(rule["all_rule_ids"]) <= matched.keys():
            collect(rule["id"], rule["obligation_ids"],
                    set().union(*(matched[key] for key in rule["all_rule_ids"])), interaction=True)
    collect("profile", policy["profiles"], [])
    return {key: dict(policy["definitions"][key], **record) for key, record in sorted(obligations.items())
            if policy["definitions"][key]["blocking"]}


def evidence_scope(key, record, event):
    if key in {"O-SUMMARY", "O-CHANGED-FILES"}:
        return set(event["active"])
    if key == "O-AGENT-SCOPE":
        return set()  # The declaration describes the fixed fixture's action parameters.
    if key in CI_IDS:
        return {p for p in event["active"] if event["files_by_surface"][p][0] in EXECUTABLE_SURFACES}
    return record["policy_scope"]


def evidence_decision(key, old, new, delta, epoch_changed):
    if new is None:
        return "retired", "obligation no longer applies"
    if epoch_changed:
        return "invalidate", "policy binding changed"
    if old["scope"] != new["scope"]:
        return "invalidate", "expected evidence coverage changed"
    if key != "O-CHANGED-FILES" and set(old["scope"]) & delta:
        return "invalidate", "the commit touched a file inside the previous binding dependency set"
    return "retain", "binding coverage and covered content or inventory remain sound"


def oracle(policy, corpus):
    result = {}
    for trajectory in corpus:
        previous_evidence = {}
        previous_attestations = {}
        anchor = review_anchor(trajectory["rounds"][0])
        epoch = False
        labels = []
        for event in trajectory["rounds"]:
            policy_changed = event.get("policy_edit", False)
            epoch = epoch or policy_changed
            records = compile_reference(policy, event, epoch)
            supplemental = trajectory.get("declared_fixture_dependencies", {})
            evidence = {key: {"scope": sorted(evidence_scope(key, entry, event) | set(supplemental.get(key, [])))}
                        for key, entry in records.items() if entry["type"] == "evidence"}
            attestations = {"H1": {"scope": [anchor], "obligation": "O-HUMAN-ATTEST"}} if "O-HUMAN-ATTEST" in records else {}
            delta = set(event["delta"])
            e_labels = {}
            for key, old in sorted(previous_evidence.items()):
                decision, reason = evidence_decision(key, old, evidence.get(key), delta, policy_changed)
                e_labels[key] = {"decision": decision, "old_scope": old["scope"], "reason": reason}
            a_labels = {}
            for key, old in sorted(previous_attestations.items()):
                if key not in attestations or anchor not in event["active"]:
                    decision, reason = "retired", "the signed scope no longer applies"
                elif policy_changed:
                    decision, reason = "invalidate", "policy binding changed"
                elif set(old["scope"]) & delta:
                    decision, reason = "invalidate", "the commit touched the explicitly reviewed file"
                else:
                    decision, reason = "retain", "the reviewed file and policy are unchanged"
                a_labels[key] = {"decision": decision, "old_scope": old["scope"], "reason": reason}
            labels.append({
                "round": event["number"], "delta": event["delta"], "cumulative": event["active"],
                "same_policy_as_previous": not policy_changed, "blocking_obligations": sorted(records),
                "obligation_details": {key: {"policy_scope": sorted(entry["policy_scope"]),
                                             "sources": sorted(entry["sources"]), "type": entry["type"],
                                             "interaction": entry["interaction"]}
                                       for key, entry in records.items()},
                "current_evidence": evidence, "current_attestations": attestations,
                "prior_evidence": e_labels, "prior_attestations": a_labels,
            })
            previous_evidence, previous_attestations = evidence, attestations
        result[trajectory["id"]] = {"subset": trajectory["subset"], "rounds": labels}
    return result


def emit_summary(data, output):
    rows = ["# B+ 逐轮真值抽查表", "",
            "义务列省略 `O-` 前缀。签认 H1 的原始文件、全部签发范围、规则来源与逐项判断依据见 JSON。",
            "首轮没有前序对象。保留指旧对象可沿用，仍需识别新义务。", "",
            "| 轨迹/修订 | 实际改动文件数 | 阻塞义务 | 旧证据失效 | 旧证据可留 | 旧签认失效 / 可留 |",
            "| --- | ---: | --- | --- | --- | --- |"]
    for tid, data_row in data.items():
        for event in data_row["rounds"]:
            def select(field, label):
                return ", ".join(k.removeprefix("O-") for k, v in event[field].items() if v["decision"] == label) or "–"
            obligations = ", ".join(a.removeprefix("O-") for a in event["blocking_obligations"])
            signed = f"{select('prior_attestations', 'invalidate')} / {select('prior_attestations', 'retain')}"
            rows.append(f"| {tid}/{event['round']} | {len(event['delta'])} | {obligations} | "
                        f"{select('prior_evidence', 'invalidate')} | {select('prior_evidence', 'retain')} | {signed} |")
    output.write_text("\n".join(rows) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    with TemporaryDirectory(prefix=".oracle-", dir=ROOT) as directory:
        path = Path(directory)
        export_frozen(args.source, path)
        result = oracle(read_policy(path), trajectories())
    write_json(ROOT / "trajectories_ground_truth.json", result)
    emit_summary(result, ROOT / "ground_truth_summary.md")


if __name__ == "__main__":
    main()

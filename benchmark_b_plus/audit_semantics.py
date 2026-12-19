"""Minimal local probes for the three frozen-source audit questions."""

import argparse
from itertools import combinations
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from benchmark_systems import (CONTRIBUTOR, CONTRIBUTOR_ROLE, MAINTAINER, NOTICE,
                               new_evidence, restore_case, valid_attestations, verify_fixture)
from common import FREEZE, PROFILE, ROOT, SEED, SOURCE, TIMESTAMP, export_frozen, write_json, yaml_read


def pairs(root):
    risk = yaml_read(root / ".agm/policies/risk_rules.yml")
    interactions = yaml_read(root / ".agm/policies/interaction_rules.yml")["interaction_rules"]
    rules = [(item["id"], set(item["obligation_ids"]), item.get("obligation_overrides", {}))
             for item in risk["risk_rules"] + interactions]
    rules.append((risk["fallback"]["rule_id"], set(risk["fallback"]["obligation_ids"]), {}))
    merged = [{"rule_a": a[0], "rule_b": b[0], "ids": sorted(a[1] & b[1]),
               "role_overrides_a": a[2], "role_overrides_b": b[2]}
              for a, b in combinations(rules, 2) if a[1] & b[1]]
    return merged


def run(root):
    from agm.vnext.models import VNextError
    from agm.vnext.runtime import DemoExecutionContext, use_execution_context
    from agm.vnext.service import GovernanceService

    service = GovernanceService(root)
    with use_execution_context(DemoExecutionContext("minimal-audit", TIMESTAMP, str(SEED).encode())):
        intake_results = {}
        for mode in ("ordinary", "declared_agent_mediated"):
            paths = ["unknown/runtime.py"]
            simulated = service.simulate(paths, requested_mode=mode)
            case, intake = service.open_case(paths, requested_mode=mode, actor=CONTRIBUTOR,
                                             actor_role=CONTRIBUTOR_ROLE, base_commit=FREEZE,
                                             autonomy_profile="human_direct")
            intake_results[mode] = {
                "risk": simulated["overall_risk_level"], "rule": simulated["matched_rules"][0]["rule_id"],
                "rule_case_required": simulated["matched_rules"][0]["case_required"],
                "intake": intake.__dict__, "compiled_by_simulate": [x["obligation_id"] for x in simulated["compiled_obligations"]],
                "case_persisted": case is not None, "case_state": case.state if case else None,
                "persisted_blocking": sorted(x.obligation_id for x in case.unresolved_blocking_obligations()) if case else [],
            }

        case, _ = service.open_case([".agm/replay/audit.yml"], actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE,
                                    requested_mode="declared_agent_mediated", base_commit=FREEZE,
                                    autonomy_profile="human_direct")
        entries = new_evidence(root, case, 1, {x.obligation_id for x in case.obligations})
        service.add_evidence_batch(case.id, actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE, entries=entries)
        service.prepare_case(case.id, actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE)
        allowed_metadata = case.obligation("O-POLICY-IMPACT").verifier_roles
        verification = verify_fixture(service, case.id, "maintainer_verifier", MAINTAINER, ["O-POLICY-IMPACT"])
        role_result = {"obligation": "O-POLICY-IMPACT", "verifier_roles": allowed_metadata,
                       "tested_role": verification.role, "verification_outcome": verification.outcome}

        auth, tasks = "demo_app/auth.py", "demo_app/tasks.py"
        retention = {}
        variants = {
            "default_incomplete_scope": (None, ["O-TEST-EXPLANATION"], auth, True),
            "non_material_local_scope": ("non_material", ["O-AUTH-IMPACT"], auth, True),
            "material_matching_scope": ("material", ["O-AUTH-IMPACT"], auth, True),
            "unrelated_new_file_without_diff_marker": ("unrelated", ["O-SUMMARY"], "docs/new-file.md", False),
            "empty_scope": (None, [], auth, True),
        }
        for index, (name, (classification, affected, touch, send_diff)) in enumerate(variants.items(), 1):
            case, _ = service.open_case([auth, tasks], actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE,
                                        requested_mode="declared_agent_mediated", base_commit=FREEZE,
                                        autonomy_profile=PROFILE)
            case, _ = restore_case(service, case, auth, 1)
            target = root / touch
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"fixture revision {index}\n", encoding="utf-8")
            service.request_repair(case.id, actor=MAINTAINER, role="maintainer", message=NOTICE,
                                   affected_obligation_ids=affected or ["O-AUTH-IMPACT"])
            args = {"change_classification": classification} if classification is not None else {}
            if send_diff:
                args["diff_material"] = f"fixture event {index}"
            try:
                revised = service.resubmit(case.id, actor=CONTRIBUTOR, role=CONTRIBUTOR_ROLE,
                                           summary=NOTICE, affected_obligation_ids=affected, **args)
            except VNextError as error:
                if name != "empty_scope":
                    raise
                retention[name] = {"rejected": str(error)}
                continue
            observed = next(e for e in revised.evidence if "O-AUTH-IMPACT" in e.obligation_ids)
            retention[name] = {
                "changed_file": touch, "affected_obligations": affected,
                "fingerprint_changed": revised.contribution_fingerprint != case.contribution_fingerprint,
                "old_auth_evidence": observed.validity_state,
                "old_auth_evidence_retained_override": bool(observed.retained_for_contribution_fingerprint),
                "old_auth_attestation_active": bool(valid_attestations(revised)),
                "effective_classification": revised.repair_requests[-1].attempts[-1]["change_classification"],
            }
    assert not intake_results["ordinary"]["case_persisted"]
    assert len(intake_results["declared_agent_mediated"]["persisted_blocking"]) == 6
    assert role_result["tested_role"] not in role_result["verifier_roles"]
    assert retention["default_incomplete_scope"]["old_auth_evidence"] == "valid"
    assert retention["non_material_local_scope"]["old_auth_attestation_active"]
    assert retention["material_matching_scope"]["old_auth_evidence"] == "stale"
    assert not retention["material_matching_scope"]["old_auth_attestation_active"]
    assert not retention["unrelated_new_file_without_diff_marker"]["fingerprint_changed"]
    assert "rejected" in retention["empty_scope"]
    rule_pairs = pairs(root)
    assert len(rule_pairs) == 29
    assert not any(row["role_overrides_a"] or row["role_overrides_b"] for row in rule_pairs)
    return {"freeze": FREEZE, "intake": intake_results, "roles": role_result,
            "same_obligation_rule_pairs": rule_pairs, "resubmission": retention}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    options = parser.parse_args()
    with TemporaryDirectory(prefix=".audit-", dir=ROOT) as directory:
        root = Path(directory)
        export_frozen(options.source, root)
        sys.path.insert(0, str(root / "src"))
        result = run(root)
    write_json(ROOT / "semantic_audit_probes.json", result)
    print("Frozen semantic probes passed.")


if __name__ == "__main__":
    main()

"""The platform model and frozen-service adapters, separate from the oracle."""

from __future__ import annotations

from collections import defaultdict
from fnmatch import fnmatch
from pathlib import Path
import re
from time import perf_counter_ns

from common import ASSURANCE, FREEZE, PROFILE, ROOT, TIMESTAMP, projected, stable_hash, yaml_read

CONTRIBUTOR = "fixture-contributor"
HUMAN = "fixture-accountable-human"
MAINTAINER = "fixture-independent-maintainer"
NOTICE = "Synthetic governance fixture for offline benchmark replay."
CONTRIBUTOR_ROLE = "contributor"
CI_CONTROLS = {"O-ARTIFACT", "O-TEST-COMMAND"}
ACTIVE = {"valid", "verified"}


class Workspace:
    def __init__(self, root):
        self.root = root
        self.members = defaultdict(dict)

    def materialize(self, event):
        dirty = set()
        for change in event["files"]:
            path = change["path"]
            operations = [(path, change["status"])]
            if change.get("previous_path"):
                operations.append((change["previous_path"], "removed"))
            for original, status in operations:
                virtual = event["files_by_surface"][original][1]
                self.members[virtual][original] = (event["number"], status)
                dirty.add(virtual)
        for virtual in sorted(dirty):
            target = self.root / virtual
            if virtual.startswith(".agm/") and target.is_file() and not virtual.startswith(".agm/replay/"):
                raise ValueError(f"Contribution fixture cannot overwrite policy source {virtual}")
            members = {name: marker for name, marker in self.members[virtual].items() if marker[1] != "removed"}
            if not members:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(stable_hash(members) + "\n", encoding="utf-8")


def path_policy(root):
    """Shared per-path policy input given to B1 and the repair reporter."""
    manifest = yaml_read(root / ".agm/manifest.yml")
    refs = manifest["vnext"]["policy_references"]
    risk = yaml_read(root / refs["risk_rules"])
    evidence = {item["id"]: item for item in yaml_read(root / refs["evidence_profiles"])["obligations"]}
    profile_ids = set()
    for kind, selected in (("autonomy", PROFILE), ("assurance", ASSURANCE)):
        records = yaml_read(root / refs[f"{kind}_profiles"])[f"{kind}_profiles"]
        table = {item["id"]: item for item in records}
        while selected:
            item = table[selected]
            profile_ids.update(item["obligation_ids"])
            selected = item.get("extends")
    return risk, evidence, profile_ids


def rules_for_path(risk, path):
    direct = []
    for rule in risk["risk_rules"]:
        selectors = rule["selectors"]
        patterns = list(selectors.get("paths", []))
        if selectors.get("governance_entrypoint"):
            patterns.extend((".agm/**", "AGENTS.md", "CLAUDE.md"))
        if any(fnmatch(path, pattern) for pattern in patterns):
            direct.append(rule)
    return direct or [risk["fallback"]]


def for_path(risk, path):
    return {key for entry in rules_for_path(risk, path) for key in entry["obligation_ids"]}


def report_input(event, previous, original_policy):
    authored = event.get("report")
    if authored is not None:
        return dict(authored)
    risk, _, _ = original_policy  # Reporter uses the declared reference path labels.
    ids = set().union(*(for_path(risk, path) for path in projected(event["delta"], event)))
    if event["active"] == previous["active"]:
        ids.discard("O-CHANGED-FILES")
    if any(event["files_by_surface"][p][0] != "docs" for p in event["delta"]):
        ids |= CI_CONTROLS
    return {"class": "material", "ids": sorted(ids)}


class PlatformArm:
    """Path-filtered CI, carried PR-body checklist, and approvals dismissed each push."""

    def __init__(self, root):
        self.root = root
        self.checklist = {}
        self.ci = {}
        self.approval = {}
        template = (ROOT / "B1_PR_CHECKLIST.md").read_text(encoding="utf-8")
        self.template_controls = set(re.findall(r"^- \[ \] `(O-[A-Z-]+)`", template, re.MULTILINE))

    def round(self, event):
        start = perf_counter_ns()
        risk, definitions, blocking = path_policy(self.root)
        path_risk = {}
        for path in projected(event["active"], event):
            matched = rules_for_path(risk, path)
            path_risk[path] = {rule.get("id", rule.get("rule_id")): rule["risk_level"] for rule in matched}
            blocking.update(key for rule in matched for key in rule["obligation_ids"])
        blocking = {key for key in blocking if definitions[key]["blocking"]}
        evidence = {key for key in blocking if definitions[key]["type"] == "evidence"}
        if not (evidence - CI_CONTROLS) <= self.template_controls:
            raise ValueError("An applicable platform checklist control is missing from the template")
        # Path jobs are required on the current head for the cumulative PR paths.
        self.ci = {}
        self.approval = {}
        prior = {key: self.checklist[key] for key in sorted(evidence & self.checklist.keys())}
        for key in sorted(evidence - prior.keys()):
            target = self.ci if key in CI_CONTROLS else self.checklist
            target[key] = f"B1-r{event['number']}-{key}"
        if "O-HUMAN-ATTEST" in blocking:
            self.approval = {"H1": f"B1-r{event['number']}-approval"}
        observed = {
            "blocking": sorted(blocking), "pre_evidence": prior, "pre_attestations": {},
            "end_evidence": prior | {key: self.ci.get(key, self.checklist.get(key))
                                     for key in sorted(evidence - prior.keys())},
            "end_attestations": dict(self.approval), "state": "platform_checks_and_approval_complete",
            "ci_jobs": sorted(self.ci), "checklist_items": sorted(evidence - CI_CONTROLS),
            "per_path_risk": path_risk,
        }
        return observed, (perf_counter_ns() - start) / 1e6


def valid_evidence(case):
    result = defaultdict(list)
    for item in case.evidence:
        if item.validity_state in ACTIVE:
            for key in item.obligation_ids:
                result[key].append(item.id)
    return dict(result)


def valid_attestations(case):
    from agm.vnext.evidence import evidence_set_fingerprint

    current_evidence = evidence_set_fingerprint(case.evidence)
    return {"H1": item.id for item in case.attestations
            if item.status == "confirmed" and item.policy_fingerprint == case.policy_snapshot.policy_fingerprint
            and ((item.contribution_fingerprint == case.contribution_fingerprint
                  and item.evidence_set_fingerprint == current_evidence)
                 or (item.retained_for_contribution_fingerprint == case.contribution_fingerprint
                     and item.retention_reason))}


def new_evidence(root: Path, case, round_number, missing):
    entries = []
    for item in case.obligations:
        key = item.obligation_id
        if item.type != "evidence" or key not in missing:
            continue
        # Use canonical contribution coverage for summary and inventory; the action
        # declaration is fixed across the replay. CI evidence depends on executable inputs.
        scope = list(case.changed_files) if key in {"O-SUMMARY", "O-CHANGED-FILES"} else None
        if key in CI_CONTROLS:
            scope = [p for p in case.changed_files if not p.startswith(("docs/", "README"))]
        if key == "O-AGENT-SCOPE":
            scope = ["tag:fixed-fixture-action-scope"]
        entry = {"obligation_ids": [key], "evidence_type": item.evidence_type,
                 "value": f"Controlled replay fixture record for {item.evidence_type}.",
                 "affected_scope": scope, "evidence_id": f"fixture-r{round_number}-{key}",
                 "source_tool": "bplus-offline-fixture", "observed_at": TIMESTAMP}
        if key in CI_CONTROLS:
            entry["command"] = "bplus fixture input check (modeled)"
            entry["environment"] = "local deterministic synthetic fixture"
        if key == "O-ARTIFACT":
            artifact = f"fixture-artifacts/r{round_number}.txt"
            target = root / artifact
            target.parent.mkdir(exist_ok=True)
            target.write_text(f"{NOTICE} Evidence generation {round_number}.\n", encoding="utf-8")
            entry["artifact_path_value"] = artifact
        entries.append(entry)
    return entries


def verify_fixture(service, case_id, role="maintainer", actor=MAINTAINER, obligation_ids=None):
    return service.verify(case_id, actor=actor, role=role, reason=NOTICE,
                          obligation_ids=obligation_ids)


def restore_case(service, case, anchor, round_number, guard=None):
    """Supply fixture records only for controls that the arm requires again."""
    from agm.vnext.models import VNextError

    guards = {}
    missing = {item.obligation_id for item in case.obligations} - valid_evidence(case).keys()
    entries = new_evidence(service.root, case, round_number, missing)
    if entries:
        service.add_evidence_batch(case.id, actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE,
                                   entries=entries)
    case = service.prepare_case(case.id, actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE)
    if case.state == "awaiting_human_attestation":
        service.attest(case.id, actor=HUMAN, role="accountable_human", reviewed_scope=[anchor],
                       statement="Fixture signoff is limited to the declared reviewed file.")
    probes = {
        "contributor": [("contributor_verify", CONTRIBUTOR_ROLE, CONTRIBUTOR, None)],
        "independent": [
            ("independent_role", "maintainer_verifier", MAINTAINER, ["O-INDEPENDENT-REVIEW"]),
            ("independent_actor", "maintainer", CONTRIBUTOR, ["O-INDEPENDENT-REVIEW"]),
        ],
    }
    for key, role, actor, ids in probes.get(guard, ()):
        try:
            verify_fixture(service, case.id, role, actor, ids)
        except VNextError as error:
            guards[key] = str(error)
        else:
            raise AssertionError(f"Expected frozen role guard for {key}")
    verify_fixture(service, case.id)
    return service.storage.load_case(case.id), guards


class NativeArm:
    def __init__(self, root, trajectory, anchor, *, retention_mode=None):
        self.root = root
        self.trajectory = trajectory
        self.anchor = anchor
        self.retention_mode = retention_mode
        self.case = None
        self.policy_epoch = False
        self.generations = set()

    def round(self, event, report):
        from agm.vnext.models import VNextError
        from agm.vnext.service import GovernanceService

        start = perf_counter_ns()
        options = {"retention_mode": self.retention_mode} if self.retention_mode is not None else {}
        service = GovernanceService(self.root, **options)
        number = event["number"]
        paths = projected(event["active"], event)
        diff = event.get("sha") or stable_hash([self.trajectory["id"], number, event["files"]])
        guarded = {}
        native_assessment = None
        if self.case is None:
            case, intake = service.open_case(paths, requested_mode="declared_agent_mediated",
                                             actor=CONTRIBUTOR, actor_role=CONTRIBUTOR_ROLE,
                                             base_commit=event.get("parent", FREEZE), diff_material=diff,
                                             autonomy_profile=PROFILE, assurance_profile=ASSURANCE)
            if case is None or not intake.case_required:
                raise AssertionError(f"Expected a managed case for {self.trajectory['id']}")
        else:
            all_ids = sorted(o.obligation_id for o in self.case.obligations if o.blocking)
            affected = all_ids if report.get("all") else sorted(set(all_ids) & set(report["ids"]))
            affected = affected or ["O-CHANGED-FILES"]
            service.request_repair(self.case.id, actor=MAINTAINER, role="maintainer", message=NOTICE,
                                   affected_obligation_ids=affected)
            options = {"actor": CONTRIBUTOR, "role": CONTRIBUTOR_ROLE, "summary": NOTICE, "diff_material": diff}
            if "class" in report:
                options["change_classification"] = report["class"]
            if self.retention_mode is not None:
                options.update(changed_files=paths, touched_files=projected(event["delta"], event))
                if event.get("policy_edit"):
                    try:
                        service.resubmit(self.case.id, affected_obligation_ids=affected, **options)
                    except VNextError as error:
                        if "requires explicit migration" not in str(error):
                            raise
                        guarded["mandatory_policy_migration"] = str(error)
                    else:
                        raise AssertionError("Stale policy unexpectedly admitted the revision")
                    service.migrate_policy(self.case.id, actor=MAINTAINER, role="maintainer",
                                           reason="Explicit migration of the offline fixture.")
            if event.get("reject_empty_first"):
                try:
                    service.resubmit(self.case.id, affected_obligation_ids=[], **options)
                except VNextError as error:
                    guarded["empty_scope"] = str(error)
                else:
                    raise AssertionError("Expected input guard for empty repair scope")
            case = service.resubmit(self.case.id, affected_obligation_ids=affected, **options)
            if self.case.contribution_fingerprint == case.contribution_fingerprint:
                raise AssertionError("Each substantive fixture revision must alter the binding")
            native_assessment = case.repair_requests[-1].attempts[-1]["change_assessment"]

        pre = valid_evidence(case)
        pre_attestations = valid_attestations(case)
        pre_independent = {item.obligation_id: item.status for item in case.obligations
                           if item.type == "maintainer_verification"}
        active_ids = {key for ids in pre.values() for key in ids}
        previous_ids = {key for ids in valid_evidence(self.case).values() for key in ids} if self.case else set()
        self.case, guard = restore_case(service, case, self.anchor, number,
                                        guard=self.trajectory.get("guard") if number == 1 else None)
        elapsed = (perf_counter_ns() - start) / 1e6
        # Side diagnostics are outside the measured path and never update the case.
        fresh = service.simulate(paths, requested_mode="declared_agent_mediated",
                                 autonomy_profile=PROFILE, assurance_profile=ASSURANCE)
        self.policy_epoch |= event.get("policy_edit", False)
        migration = service.migration_check(case.id).to_dict() if self.policy_epoch else None
        output = {
            "blocking": sorted(item.obligation_id for item in case.obligations if item.blocking),
            "fresh_compile_blocking": sorted(item["obligation_id"] for item in fresh["compiled_obligations"] if item["blocking"]),
            "pre_evidence": pre, "pre_attestations": pre_attestations,
            "end_evidence": {key: ids[-1] for key, ids in valid_evidence(self.case).items()},
            "end_attestations": valid_attestations(self.case), "pre_independent_status": pre_independent,
            "state": self.case.state, "guard": guarded | guard, "migration": migration,
            "native_resubmit_assessment": native_assessment,
            "case_changed_files": sorted(case.changed_files),
            "revision_projected_files": paths, "contribution_fingerprint": case.contribution_fingerprint,
            "policy_snapshot_fingerprint": case.policy_snapshot.policy_fingerprint,
            "resurrected_evidence_ids": sorted((active_ids & self.generations) - previous_ids),
        }
        self.generations.update(item.id for item in self.case.evidence)
        return output, elapsed

    def close(self):
        from agm.vnext.service import GovernanceService

        if self.case is None:
            return {"state": "no_case", "receipt": False}
        service = GovernanceService(self.root)
        service.decide(self.case.id, actor=MAINTAINER, role="maintainer", decision="close", reason=NOTICE)
        case = service.storage.load_case(self.case.id)
        return {"state": case.state, "receipt": case.closure_receipt is not None}

    def failed_round(self, error):
        from agm.vnext.service import GovernanceService

        # A failed operation contributes no accepted bindings; keep the persisted blocker view.
        current = GovernanceService(self.root).storage.load_case(self.case.id) if self.case else None
        self.case = current
        return {"state": current.state if current else "no_case", "engine_error": str(error),
                "blocking": sorted(o.obligation_id for o in current.obligations if o.blocking) if current else [],
                "pre_evidence": {}, "end_evidence": {}, "pre_attestations": {}, "end_attestations": {}}

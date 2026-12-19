"""Trace older accepted records through the oracle's adjacent-revision labels."""

from collections import Counter
import re

from common import ROOT, read_json, write_json


def round_history(truth, row):
    observed = row["observed"]
    if "resurrected_evidence_ids" not in observed:
        return []
    records = truth[row["trajectory"]]["rounds"]
    history = []
    for key, identities in observed["pre_evidence"].items():
        for evidence_id in identities:
            issuance = re.fullmatch(r"fixture-r(\d+)-(O-[A-Z-]+)", evidence_id)
            if not issuance or key != issuance[2]:
                raise ValueError(f"Unrecognized fixture evidence {evidence_id}")
            origin = int(issuance[1])
            if origin >= row["round"] - 1:
                continue
            first_invalid = next((event for event in records[origin:row["round"]]
                                  if event["prior_evidence"].get(key, {}).get("decision") != "retain"), None)
            reactivated = evidence_id in observed["resurrected_evidence_ids"]
            if first_invalid is not None or reactivated:
                history.append({"trajectory": row["trajectory"], "subset": row["subset"], "round": row["round"],
                                "evidence_id": evidence_id, "issued_round": origin, "reactivated": reactivated,
                                "first_unsound_round": first_invalid["round"] if first_invalid else None,
                                "reason": first_invalid["prior_evidence"].get(key, {}).get(
                                    "reason", "the original control no longer applies") if first_invalid else None})
    return history


def analyze(truth, observations):
    history = [item for row in observations if row["system"] == "agm_vnext_full"
               for item in round_history(truth, row)]
    summary = {}
    for item in history:
        counter = summary.setdefault(item["subset"], Counter())
        if item["first_unsound_round"] is not None:
            counter["historically_stale_accepted"] += 1
        if item["reactivated"]:
            counter["stale_reactivated" if item["first_unsound_round"] is not None else "safe_reactivated"] += 1
    return {"unit": "one evidence record at one round", "summary": summary, "records": history}


if __name__ == "__main__":
    result = analyze(read_json(ROOT / "trajectories_ground_truth.json"),
                     read_json(ROOT / "benchmark_round_observations.json")["rows"])
    write_json(ROOT / "historical_evidence_audit.json", result)
    print(result["summary"])

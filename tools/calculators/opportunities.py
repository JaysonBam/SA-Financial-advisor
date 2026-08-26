"""Evidence-triggered opportunity prompts for independent adviser reasoning."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import person_state


def rows(root: Path, name: str) -> list[dict[str, str]]:
    path = root / "records" / "ledger" / name
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def latest_snapshot(root: Path) -> dict | None:
    paths = sorted((root / "records" / "snapshots").glob("SNAP-*.json"))
    return json.loads(paths[-1].read_text(encoding="utf-8-sig")) if paths else None


def scan(root: Path, snapshot_path: str | None = None) -> dict:
    profile = person_state.read_state(root, "profile")
    goals = person_state.read_state(root, "goals").get("goals", [])
    plan = person_state.read_state(root, "plan")
    documents = person_state.indexed_documents(root)
    if snapshot_path:
        resolved = (root / snapshot_path).resolve()
        snapshots_root = (root / "records" / "snapshots").resolve()
        if snapshots_root not in resolved.parents:
            raise ValueError("Snapshot path must stay inside records/snapshots")
        snapshot = json.loads(resolved.read_text(encoding="utf-8-sig"))
    else:
        snapshot = latest_snapshot(root)

    opportunities = []

    def add(identifier: str, area: str, trigger: str, question: str, evidence_ids: list[str], professional_review: bool = False) -> None:
        opportunities.append({"opportunity_id": identifier, "area": area, "trigger": trigger, "challenge_question": question, "evidence_ids": evidence_ids, "professional_review": professional_review})

    employment_evidence = [row["source_file_id"] for row in documents if "employment" in row.get("topics", "") or row.get("document_type") in {"employment_contract", "payslip"}]
    if (profile.get("employment", {}).get("status") or employment_evidence) and not rows(root, "employment-benefits.csv"):
        add("OPP-EMPLOYER-BENEFITS", "employment benefits", "Employment is known but no reconciled benefit records exist.", "Does the contract or benefits schedule contain retirement matching, medical subsidy, group risk, leave, share plans, or allowances that the current plan is not using?", employment_evidence)

    active_goals = [goal for goal in goals if goal.get("status") == "active"]
    if active_goals and plan.get("status") != "approved":
        add("OPP-UNFUNDED-GOALS", "goal allocation", "There are active goals but no approved allocation plan.", "Which minimum-success goal should receive the next available rand, and what should explicitly wait?", [])

    liabilities = rows(root, "liabilities.csv")
    if liabilities:
        add("OPP-DEBT-TRADEOFF", "debt", f"{len(liabilities)} liability records exist.", "Does a guaranteed debt-cost saving beat the after-tax, after-fee, risk-adjusted alternative use of cash, without breaking liquidity?", [row.get("source_file_id", "") for row in liabilities if row.get("source_file_id")])

    goal_text = " ".join(str(goal.get("title", "")) + " " + str(goal.get("purpose", "")) for goal in active_goals).lower()
    wrapper_rows = rows(root, "wrapper-contributions.csv")
    if any(term in goal_text for term in ("retire", "invest", "financial independence", "university")) and not wrapper_rows:
        add("OPP-WRAPPER-HISTORY", "tax wrappers", "Long-term goals exist but contribution history is not reconciled.", "Before allocating more, what are the verified TFSA lifetime/tax-year deposits and aggregate retirement contributions across every provider?", [])

    dependants = profile.get("dependants", [])
    if dependants and not rows(root, "insurance-policies.csv"):
        add("OPP-PROTECTION", "protection", "Dependants are recorded but no reconciled policy records exist.", "Would death, disability, severe illness, or lost income derail the protected goals, and which existing employer benefits reduce the gap?", [], True)

    properties = rows(root, "properties.csv")
    if properties:
        add("OPP-PROPERTY-ROLE", "property", f"{len(properties)} property records exist.", "Is each property earning its place after vacancy, maintenance, tax, concentration, financing, effort, liquidity, and the best alternative use of equity?", [row.get("source_file_id", "") for row in properties if row.get("source_file_id")], True)

    if snapshot and snapshot.get("metrics", {}).get("cash_after_goal_saving") is not None and snapshot["metrics"]["cash_after_goal_saving"] < 0:
        add("OPP-CASH-DEFICIT", "cash flow", "The selected snapshot shows negative cash after goal saving.", "Which commitments, contribution timing, income actions, or protected-spending trade-offs restore resilience without pretending the deficit is temporary?", snapshot.get("evidence_ids", []))

    if not documents:
        add("OPP-EVIDENCE-BASE", "evidence", "No financial documents are indexed.", "What is the smallest evidence set that would materially change the next decision?", [])

    return {
        "snapshot_id": snapshot.get("snapshot_id") if snapshot else None,
        "opportunities": opportunities[:8],
        "challenge_sequence": [
            "State the current proposal and the goal it serves.",
            "Construct the strongest genuinely different alternative, including defer or do nothing when relevant.",
            "Compare cash flow, opportunity cost, tax, fees, risk, liquidity, concentration, effort, lifestyle, and reversibility.",
            "Name the evidence or personal fact that would reverse the recommendation.",
        ],
        "warning": "These are evidence-triggered investigation prompts, not recommendations. Omission does not prove that an area is healthy.",
    }

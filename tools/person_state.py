"""Authoritative, approval-aware state for one private financial household.

State files use the JSON subset of YAML 1.2. They keep the approachable .yml
names without requiring a third-party YAML parser in the bundled runtime.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


STATE_FILES = {
    "profile": "profile.yml",
    "goals": "goals.yml",
    "plan": "active-plan.yml",
    "decisions": "decision-history.yml",
    "brief": "adviser-brief.yml",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def defaults() -> dict[str, dict[str, Any]]:
    return {
        "profile": {
            "profile_version": "1.0.0",
            "updated_at": None,
            "display_name": None,
            "currency": "ZAR",
            "jurisdiction": "ZA",
            "planning_mode": "balanced",
            "age": None,
            "tax_residency": None,
            "marital_regime": None,
            "dependants": [],
            "employment": {"status": None, "employer": None, "evidence_ids": []},
            "mission": None,
            "values": [],
            "protected_categories": [],
            "risk_attitude": None,
            "risk_capacity": None,
            "constraints": [],
            "evidence_ids": [],
        },
        "goals": {
            "schema_version": "1.0.0",
            "updated_at": None,
            "goals": [],
        },
        "plan": {
            "schema_version": "1.0.0",
            "status": "not_set",
            "version": None,
            "approved_at": None,
            "effective_from": None,
            "summary": None,
            "goal_ids": [],
            "budget_lines": [],
            "monthly_allocations": [],
            "assumptions": [],
            "review_triggers": [],
            "evidence_ids": [],
        },
        "decisions": {
            "schema_version": "1.0.0",
            "decisions": [],
        },
        "brief": {
            "schema_version": "1.0.0",
            "generated_at": None,
            "person": {},
            "active_goals": [],
            "approved_plan": None,
            "document_count": 0,
            "known_document_types": [],
            "evidence_gaps": ["No financial evidence has been indexed yet."],
        },
    }


def state_path(root: Path, section: str) -> Path:
    if section not in STATE_FILES:
        raise ValueError(f"Unknown state section: {section}")
    return root / "person" / STATE_FILES[section]


def write_json_yaml(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary_path.replace(path)


def read_state(root: Path, section: str) -> dict[str, Any]:
    path = state_path(root, section)
    if not path.exists():
        raise ValueError(f"Missing person state: {path.relative_to(root).as_posix()}; run state init")
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON-compatible YAML in {path.name}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"Expected an object in {path.name}")
    return payload


def initialize_state(root: Path) -> dict[str, Any]:
    created = []
    for section, payload in defaults().items():
        path = state_path(root, section)
        if not path.exists():
            write_json_yaml(path, payload)
            created.append(path.relative_to(root).as_posix())
    brief = refresh_brief(root)
    return {"created": created, "existing_files_preserved": len(STATE_FILES) - len(created), "brief": brief}


def indexed_documents(root: Path) -> list[dict[str, str]]:
    index = root / "records" / "document-index.csv"
    if not index.exists():
        return []
    with index.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def refresh_brief(root: Path) -> dict[str, Any]:
    profile = read_state(root, "profile")
    goals = read_state(root, "goals")
    plan = read_state(root, "plan")
    documents = indexed_documents(root)
    types = sorted({row["document_type"] for row in documents if row.get("document_type")})
    active_goals = [
        {
            "goal_id": goal.get("goal_id"),
            "title": goal.get("title"),
            "priority": goal.get("priority"),
            "target_date": goal.get("target_date"),
            "status": goal.get("status"),
        }
        for goal in goals.get("goals", [])
        if goal.get("status") in {"active", "paused", "draft"}
    ]
    gaps = []
    if not documents:
        gaps.append("No financial evidence has been indexed yet.")
    if profile.get("employment", {}).get("status") and "employment_contract" not in types and "payslip" not in types:
        gaps.append("Employment status is known but employment evidence has not been indexed.")
    brief = {
        "schema_version": "1.0.0",
        "generated_at": utc_now(),
        "person": {
            "display_name": profile.get("display_name"),
            "mission": profile.get("mission"),
            "planning_mode": profile.get("planning_mode"),
            "values": profile.get("values", []),
            "protected_categories": profile.get("protected_categories", []),
            "risk_attitude": profile.get("risk_attitude"),
            "risk_capacity": profile.get("risk_capacity"),
            "constraints": profile.get("constraints", []),
        },
        "active_goals": active_goals,
        "approved_plan": (
            {"version": plan.get("version"), "summary": plan.get("summary"), "effective_from": plan.get("effective_from")}
            if plan.get("status") == "approved"
            else None
        ),
        "document_count": len(documents),
        "known_document_types": types,
        "evidence_gaps": gaps,
    }
    write_json_yaml(state_path(root, "brief"), brief)
    return brief


def append_decision(root: Path, kind: str, summary: str, details: dict[str, Any]) -> dict[str, Any]:
    history = read_state(root, "decisions")
    decision = {
        "decision_id": f"DEC-{len(history.get('decisions', [])) + 1:05d}",
        "recorded_at": utc_now(),
        "kind": kind,
        "summary": summary,
        "details": details,
    }
    history.setdefault("decisions", []).append(decision)
    write_json_yaml(state_path(root, "decisions"), history)
    return decision


def _write_derived_csv(path: Path, preferred_fields: list[str], rows: list[dict[str, Any]]) -> None:
    fields = list(preferred_fields)
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as stream:
            existing = csv.DictReader(stream).fieldnames or []
        fields = list(existing) + [field for field in fields if field not in existing]
    for row in rows:
        fields.extend(field for field in row if field not in fields)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def sync_derived_ledger(root: Path) -> dict[str, int]:
    goals = read_state(root, "goals").get("goals", [])
    plan = read_state(root, "plan")
    ledger = root / "records" / "ledger"
    approved_at = plan.get("approved_at")

    goal_rows = []
    for goal in goals:
        goal_rows.append({**goal, "approved_at": goal.get("approved_at") or approved_at or "", "source_file_id": goal.get("source_file_id", "USER-APPROVED")})
    _write_derived_csv(
        ledger / "goals.csv",
        ["goal_id", "title", "purpose", "priority", "status", "target_amount_today", "target_date", "current_funding", "minimum_success", "flexible_date", "flexible_amount", "planning_mode", "source_file_id", "approved_at", "confidence"],
        goal_rows,
    )

    budget_rows = []
    if plan.get("status") == "approved":
        for index, line in enumerate(plan.get("budget_lines", []), 1):
            budget_rows.append({
                "budget_line_id": line.get("budget_line_id", f"BUD-{plan['version']}-{index:03d}"),
                "version": plan["version"],
                "effective_from": plan.get("effective_from", ""),
                "effective_to": line.get("effective_to", ""),
                "category": line.get("category", ""),
                "subcategory": line.get("subcategory", ""),
                "monthly_amount": line.get("monthly_amount", ""),
                "essentiality": line.get("essentiality", ""),
                "protected_spending": line.get("protected_spending", False),
                "owner": line.get("owner", ""),
                "approved_at": approved_at,
                "source_file_id": line.get("source_file_id", "USER-APPROVED"),
            })
    _write_derived_csv(
        ledger / "budget-lines.csv",
        ["budget_line_id", "version", "effective_from", "effective_to", "category", "subcategory", "monthly_amount", "essentiality", "protected_spending", "owner", "approved_at", "source_file_id"],
        budget_rows,
    )
    return {"goals": len(goal_rows), "approved_budget_lines": len(budget_rows)}


def update_profile(root: Path, changes: dict[str, Any]) -> dict[str, Any]:
    profile = read_state(root, "profile")
    protected = {"profile_version", "currency", "jurisdiction"}
    changed_protected = [key for key in protected if key in changes and changes[key] != profile.get(key)]
    if changed_protected:
        raise ValueError(f"Protected profile fields cannot be changed: {', '.join(sorted(changed_protected))}")
    if changes.get("planning_mode", profile.get("planning_mode")) not in {"comfort", "balanced", "accelerated", "custom"}:
        raise ValueError("planning_mode must be comfort, balanced, accelerated, or custom")
    profile.update(changes)
    profile["updated_at"] = utc_now()
    write_json_yaml(state_path(root, "profile"), profile)
    decision = append_decision(root, "profile_updated", "User-confirmed personal profile changes", {"fields": sorted(changes)})
    return {"decision_id": decision["decision_id"], "updated_fields": sorted(changes), "brief": refresh_brief(root)}


def set_goals(root: Path, goals: list[dict[str, Any]]) -> dict[str, Any]:
    identifiers = set()
    for goal in goals:
        missing = [field for field in ("goal_id", "title", "priority", "status") if field not in goal or goal[field] in (None, "")]
        if missing:
            raise ValueError(f"Goal requires {', '.join(missing)}")
        if goal["goal_id"] in identifiers:
            raise ValueError(f"Duplicate goal_id: {goal['goal_id']}")
        if goal["status"] not in {"draft", "active", "paused", "funded", "completed", "cancelled"}:
            raise ValueError(f"Unsupported goal status: {goal['status']}")
        identifiers.add(goal["goal_id"])
    payload = read_state(root, "goals")
    payload.update({"updated_at": utc_now(), "goals": goals})
    write_json_yaml(state_path(root, "goals"), payload)
    decision = append_decision(root, "goals_updated", "User-confirmed goals and priorities", {"goal_ids": sorted(identifiers)})
    mirror = sync_derived_ledger(root)
    return {"decision_id": decision["decision_id"], "derived_ledger": mirror, "brief": refresh_brief(root)}


def approve_plan(root: Path, proposal: dict[str, Any]) -> dict[str, Any]:
    current = read_state(root, "plan")
    known_goal_ids = {goal["goal_id"] for goal in read_state(root, "goals").get("goals", [])}
    unknown_goals = set(proposal.get("goal_ids", [])) - known_goal_ids
    if unknown_goals:
        raise ValueError(f"Approved plan references unknown goals: {', '.join(sorted(unknown_goals))}")
    for line in proposal.get("budget_lines", []):
        if not line.get("category") or line.get("monthly_amount") is None:
            raise ValueError("Each approved budget line requires a category and monthly_amount")
        if not isinstance(line["monthly_amount"], (int, float)) or line["monthly_amount"] < 0:
            raise ValueError("Approved budget amounts must be non-negative numbers")
    approved_at = utc_now()
    version = int(current.get("version") or 0) + 1
    plan = {**defaults()["plan"], **proposal, "status": "approved", "version": version, "approved_at": approved_at}
    if not plan.get("effective_from"):
        plan["effective_from"] = approved_at[:10]
    write_json_yaml(state_path(root, "plan"), plan)
    decision = append_decision(root, "plan_approved", plan.get("summary") or f"Approved financial plan version {version}", {"version": version, "goal_ids": plan.get("goal_ids", [])})
    mirror = sync_derived_ledger(root)
    return {"decision_id": decision["decision_id"], "version": version, "derived_ledger": mirror, "brief": refresh_brief(root)}

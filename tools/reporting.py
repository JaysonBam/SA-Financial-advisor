"""Build a compact, evidence-linked current financial status report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import person_state
from calculators import opportunities
from ingestion import snapshots


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _money(value: Any) -> str:
    if value is None or value == "":
        return "Unknown"
    return f"R{float(value):,.2f}"


def _plain(value: Any) -> str:
    return "Unknown" if value in (None, "", []) else str(value)


def _bullet(items: list[str], empty: str) -> list[str]:
    return [f"- {item}" for item in items] if items else [f"- {empty}"]


def render(root: Path, snapshot: dict[str, Any]) -> str:
    """Render one deterministic report from one immutable snapshot."""
    brief = person_state.read_state(root, "brief")
    plan = person_state.read_state(root, "plan")
    goals = person_state.read_state(root, "goals").get("goals", [])
    scan = opportunities.scan(root, f"records/snapshots/{snapshot['snapshot_id']}.json")
    metrics = snapshot.get("metrics", {})
    ledger_counts = snapshot.get("ledger_counts", {})
    active_goals = [goal for goal in goals if goal.get("status") in {"active", "paused", "draft"}]

    confirmed = [
        f"Snapshot: `{snapshot['snapshot_id']}` ({sum(ledger_counts.values())} canonical rows; {len(snapshot.get('evidence_ids', []))} indexed source documents).",
        f"Selected month: `{snapshot.get('period')}` with {metrics.get('transaction_count', 0)} reconciled transactions.",
    ]
    if plan.get("status") == "approved":
        confirmed.append(f"Approved plan: version {plan.get('version')} effective {_plain(plan.get('effective_from'))} — {_plain(plan.get('summary'))}.")
    else:
        confirmed.append("Approved plan: none.")

    unknowns = list(brief.get("evidence_gaps", []))
    unknowns.extend(metrics.get("warnings", [])[:2])
    if snapshot.get("unresolved_evidence"):
        unknowns.append("Evidence still requiring review: " + ", ".join(snapshot["unresolved_evidence"]))
    unknowns = list(dict.fromkeys(unknowns))

    goal_lines = []
    for goal in active_goals:
        goal_lines.append(
            f"**{goal.get('title', goal.get('goal_id', 'Untitled goal'))}** — status {_plain(goal.get('status'))}; "
            f"priority {_plain(goal.get('priority'))}; target {_money(goal.get('target_amount_today'))}; "
            f"target date {_plain(goal.get('target_date'))}."
        )

    opportunity_lines = []
    for item in scan.get("opportunities", []):
        evidence = ", ".join(item.get("evidence_ids", [])) or "no direct evidence ID yet"
        review = " Professional review trigger." if item.get("professional_review") else ""
        opportunity_lines.append(
            f"**{item['area'].title()}** — {item['trigger']} {item['challenge_question']} "
            f"Evidence: {evidence}.{review}"
        )

    next_actions = []
    if not snapshot.get("evidence_ids"):
        next_actions.append("Add the smallest decision-relevant evidence set to `records/inbox/`; start with statements, contracts, or schedules that could change the next decision.")
    if snapshot.get("unresolved_evidence"):
        next_actions.append("Review unresolved extractions before relying on totals or recommendations.")
    if not active_goals:
        next_actions.append("Discuss and confirm goals, priorities, flexibility, and protected spending before approving a plan.")
    if plan.get("status") != "approved" and active_goals:
        next_actions.append("Iterate on a proposal; only write it to the active plan after explicit approval.")
    if not next_actions:
        next_actions.append("Run the monthly review against the approved plan and investigate only material variances or opportunity prompts.")

    person = brief.get("person", {})
    lines = [
        "# Current financial status", "",
        f"**as_of:** {snapshot['as_of']}  ",
        f"**period:** {snapshot.get('period')}  ",
        f"**snapshot_id:** `{snapshot['snapshot_id']}`  ",
        "**purpose:** Private educational planning and record-keeping; not licensed financial, tax, legal, medical-scheme, or debt-counselling advice.", "",
        "## Person and direction", "",
        f"- Name: {_plain(person.get('display_name'))}",
        f"- Mission: {_plain(person.get('mission'))}",
        f"- Planning mode: {_plain(person.get('planning_mode'))}",
        f"- Values: {', '.join(person.get('values', [])) or 'Unknown'}",
        f"- Protected spending: {', '.join(person.get('protected_categories', [])) or 'Unknown'}", "",
        "## Confirmed state", "", *_bullet(confirmed, "No facts confirmed."), "",
        "| Measure | Confirmed value |", "|---|---:|",
        f"| Income | {_money(metrics.get('income'))} |",
        f"| Outflows excluding transfers | {_money(metrics.get('outflow_excluding_transfers'))} |",
        f"| Cash after goal saving | {_money(metrics.get('cash_after_goal_saving'))} |",
        f"| Known assets | {_money(metrics.get('known_assets'))} |",
        f"| Known liabilities | {_money(metrics.get('known_liabilities'))} |",
        f"| Known net worth | {_money(metrics.get('known_net_worth'))} |", "",
        "## Unknowns and evidence gaps", "", *_bullet(unknowns, "No material evidence gaps recorded for this snapshot."), "",
        "## Goals and approved plan", "", *_bullet(goal_lines, "No active, paused, or draft goals are recorded."), "",
        f"- Plan status: **{plan.get('status', 'unknown')}**",
        f"- Plan version: {_plain(plan.get('version'))}",
        f"- Review triggers: {', '.join(str(item) for item in plan.get('review_triggers', [])) or 'None recorded'}", "",
        "## Independent challenge screen", "",
        "These are investigation prompts triggered by the available evidence. They are not recommendations and do not prove that omitted areas are healthy.", "",
        *_bullet(opportunity_lines, "No evidence-triggered prompts were produced."), "",
        "## Next actions", "", *_bullet(next_actions, "No immediate action recorded."), "",
        "## Audit trail", "",
        f"- Evidence IDs: {', '.join(snapshot.get('evidence_ids', [])) or 'None'}",
        f"- Snapshot input SHA-256: `{snapshot.get('input_sha256', 'Unknown')}`",
        f"- Approved plan version used: {_plain(snapshot.get('approved_plan_version'))}",
        "- Historic reports are append-only. The current report is a rebuildable view of the latest selected snapshot.", "",
    ]
    return "\n".join(lines)


def generate(root: Path, as_of: str, period: str | None = None, snapshot_path: str | None = None) -> dict[str, Any]:
    """Build current.md and one append-only history report."""
    if snapshot_path:
        resolved = (root / snapshot_path).resolve()
        snapshot_root = (root / "records" / "snapshots").resolve()
        if snapshot_root not in resolved.parents:
            raise ValueError("Snapshot path must stay inside records/snapshots")
    else:
        created = snapshots.create_snapshot(root, as_of, period)
        resolved = root / created["path"]
    snapshot = _read_json(resolved)
    if snapshot["as_of"] != as_of:
        raise ValueError(f"Selected snapshot is as_of {snapshot['as_of']}, not {as_of}")

    person_state.refresh_brief(root)
    content = render(root, snapshot)
    reports = root / "reports"
    history = reports / "history" / snapshot["as_of"][:4] / snapshot["as_of"][5:7]
    reports.mkdir(parents=True, exist_ok=True)
    history.mkdir(parents=True, exist_ok=True)
    current = reports / "current.md"
    archive = history / f"financial-report-{snapshot['snapshot_id']}.md"
    reused = archive.exists()
    if reused and archive.read_text(encoding="utf-8-sig") != content:
        raise ValueError(f"Historic report collision: {archive.relative_to(root).as_posix()}")
    if not reused:
        archive.write_text(content, encoding="utf-8")
    temporary = current.with_suffix(".md.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(current)
    return {
        "as_of": snapshot["as_of"], "snapshot_id": snapshot["snapshot_id"],
        "current": current.relative_to(root).as_posix(),
        "history": archive.relative_to(root).as_posix(), "history_reused": reused,
    }

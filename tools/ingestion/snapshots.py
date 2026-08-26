"""Immutable, compact evidence snapshots for consistent financial analysis."""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
from argparse import Namespace
from datetime import date
from pathlib import Path

import person_state


def create_snapshot(root: Path, as_of: str, period: str | None = None) -> dict:
    effective_date = date.fromisoformat(as_of)
    month = period or effective_date.strftime("%Y-%m")
    ledger = root / "records" / "ledger"
    evidence = person_state.indexed_documents(root)
    table_counts = {}
    for path in sorted(ledger.glob("*.csv")):
        with path.open(newline="", encoding="utf-8-sig") as stream:
            table_counts[path.stem] = sum(1 for _ in csv.DictReader(stream))

    import finance_cli

    captured = io.StringIO()
    previous_root = finance_cli.ROOT
    try:
        finance_cli.ROOT = root
        with contextlib.redirect_stdout(captured):
            finance_cli.metrics(Namespace(period=month))
    finally:
        finance_cli.ROOT = previous_root
    metrics = json.loads(captured.getvalue())
    plan = person_state.read_state(root, "plan")
    material = {
        "as_of": as_of,
        "period": month,
        "evidence_ids": sorted(row["source_file_id"] for row in evidence),
        "evidence_hashes": sorted(row.get("sha256", "") for row in evidence),
        "ledger_counts": table_counts,
        "metrics": metrics,
        "approved_plan_version": plan.get("version") if plan.get("status") == "approved" else None,
        "unresolved_evidence": [row["source_file_id"] for row in evidence if row.get("extraction_status") == "needs_review" or row.get("reconciliation_status") == "needs_review"],
    }
    digest = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    snapshot_id = f"SNAP-{as_of.replace('-', '')}-{digest[:12].upper()}"
    result = {"snapshot_id": snapshot_id, "input_sha256": digest, **material}
    output = root / "records" / "snapshots" / f"{snapshot_id}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.exists():
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"snapshot_id": snapshot_id, "path": output.relative_to(root).as_posix(), "as_of": as_of, "period": month, "evidence_count": len(evidence), "ledger_counts": table_counts, "metrics": metrics, "unresolved_evidence": material["unresolved_evidence"]}

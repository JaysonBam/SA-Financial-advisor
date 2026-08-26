#!/usr/bin/env python3
"""Deterministic local helpers for the SA finance template.

These helpers inventory, extract supported documents, and calculate; they do not
provide regulated advice, submit returns, or alter archived original evidence.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import person_state  # noqa: E402
import reporting  # noqa: E402
import workspace_init  # noqa: E402
import council_admin  # noqa: E402
from ingestion import documents, snapshots  # noqa: E402
from retrieval import council, evidence, rules  # noqa: E402
from calculators import opportunities, planning  # noqa: E402
from finance_math import (  # noqa: E402
    debt_payoff_plan,
    deterministic_projection,
    future_value,
    loan_balance,
    loan_payment,
    required_contribution,
    stable_hash,
    stochastic_projection,
)

ROOT = Path(__file__).resolve().parents[1]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def index_documents(args: argparse.Namespace) -> int:
    scope = (ROOT / args.scope).resolve()
    permitted_roots = [(ROOT / "records" / "originals").resolve(), (ROOT / "records" / "inbox").resolve()]
    if not any(scope == permitted or permitted in scope.parents for permitted in permitted_roots):
        raise SystemExit("Scope must stay inside records/originals/ or records/inbox/")
    if not scope.exists():
        raise SystemExit(f"Scope does not exist: {scope}")

    output = ROOT / args.output
    prior = {}
    previous_fields: list[str] = []
    if output.exists():
        with output.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            previous_fields = list(reader.fieldnames or [])
            for row in reader:
                prior[row["relative_path"]] = row

    files = sorted(p for p in scope.rglob("*") if p.is_file() and p.name != ".gitkeep")
    rows_by_path = dict(prior)
    for path in files:
        digest = sha256(path)
        relative = rel(path)
        existing = prior.get(relative, {})
        source_id = existing.get("source_file_id") or f"DOC-{digest[:12].upper()}"
        rows_by_path[relative] = {
            **existing,
            "source_file_id": source_id,
            "relative_path": relative,
            "sha256": digest,
            "size_bytes": path.stat().st_size,
            "modified_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0).isoformat(),
            "indexed_at": utc_now(),
            "document_type": existing.get("document_type", ""),
            "period": existing.get("period", ""),
            "duplicate_of": "",
        }

    rows = [rows_by_path[key] for key in sorted(rows_by_path)]
    hashes: dict[str, str] = {}
    for row in rows:
        digest = row.get("sha256", "")
        row["duplicate_of"] = hashes.get(digest, "") if digest else ""
        if digest:
            hashes.setdefault(digest, row["source_file_id"])

    output.parent.mkdir(parents=True, exist_ok=True)
    required_fields = ["source_file_id", "relative_path", "sha256", "size_bytes", "modified_at", "indexed_at", "document_type", "period", "duplicate_of"]
    fields = required_fields + [field for field in previous_fields if field not in required_fields]
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    duplicates = sum(bool(r["duplicate_of"]) for r in rows)
    print(json.dumps({"indexed": len(rows), "refreshed_in_scope": len(files), "retained_from_other_scopes": len(rows) - len(files), "exact_duplicates_flagged": duplicates, "output": rel(output)}, indent=2))
    return 0


EXPECTED_HEADERS = {
    "accounts.csv": ["account_id", "institution", "account_type", "owner", "currency"],
    "transactions.csv": ["transaction_id", "account_id", "posted_date", "amount", "currency", "source_file_id"],
    "assets.csv": ["asset_id", "type", "owner", "value", "valuation_date", "currency"],
    "liabilities.csv": ["liability_id", "type", "lender", "balance", "rate"],
    "holdings.csv": ["holding_id", "account_id", "instrument_name", "asset_class", "market_value"],
    "balance-snapshots.csv": ["snapshot_id", "entity_type", "entity_id", "as_of", "balance", "currency", "source_file_id"],
    "wrapper-contributions.csv": ["contribution_id", "owner", "wrapper_type", "provider", "contribution_date", "tax_year", "eligible_contribution", "source_file_id"],
    "goals.csv": ["goal_id", "title", "priority", "target_amount_today", "target_date"],
    "budget-lines.csv": ["budget_line_id", "version", "effective_from", "category", "monthly_amount"],
    "net-worth-snapshots.csv": ["snapshot_id", "as_of", "assets_zar", "liabilities_zar", "net_worth_zar", "calculation_id"],
}


def initialize_command(_: argparse.Namespace) -> int:
    print(json.dumps(workspace_init.initialize_workspace(ROOT), indent=2, ensure_ascii=False))
    return 0


def validate_records(_: argparse.Namespace) -> int:
    errors, warnings = [], []
    ledger = ROOT / "records" / "ledger"
    for name, required in EXPECTED_HEADERS.items():
        path = ledger / name
        if not path.exists():
            errors.append(f"missing {rel(path)}")
            continue
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            missing = [field for field in required if field not in (reader.fieldnames or [])]
            if missing:
                errors.append(f"{name}: missing columns {missing}")
            ids = set()
            id_field = required[0]
            for line, row in enumerate(reader, 2):
                value = row.get(id_field, "").strip()
                if not value:
                    errors.append(f"{name}:{line}: missing {id_field}")
                elif value in ids:
                    errors.append(f"{name}:{line}: duplicate {id_field} {value}")
                ids.add(value)
                if name == "transactions.csv" and row.get("posted_date"):
                    try:
                        date.fromisoformat(row["posted_date"])
                        float(row["amount"])
                    except ValueError as exc:
                        errors.append(f"{name}:{line}: {exc}")
                if row.get("confidence"):
                    try:
                        conf = float(row["confidence"])
                        if not 0 <= conf <= 1:
                            raise ValueError("confidence outside 0..1")
                    except ValueError as exc:
                        errors.append(f"{name}:{line}: {exc}")
            if not ids:
                warnings.append(f"{name}: header only; not enough data for analysis")
    result = {"valid": not errors, "errors": errors, "warnings": warnings}
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


def read_rows(name: str) -> list[dict[str, str]]:
    path = ROOT / "records" / "ledger" / name
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def metrics(args: argparse.Namespace) -> int:
    prefix = args.period + "-"
    tx = [r for r in read_rows("transactions.csv") if r.get("posted_date", "").startswith(prefix)]
    totals = defaultdict(float)
    income = outflow = transfers = goal_saving = 0.0
    for row in tx:
        amount = float(row["amount"])
        essentiality = row.get("essentiality", "unknown") or "unknown"
        if essentiality == "exclude" or row.get("category") == "transfer":
            transfers += amount
            continue
        if amount > 0:
            income += amount
        else:
            outflow += -amount
            totals[row.get("category") or "uncategorized"] += -amount
            if essentiality == "goal":
                goal_saving += -amount

    asset_rows = read_rows("assets.csv")
    liability_rows = read_rows("liabilities.csv")
    assets = sum(float(r["value"]) for r in asset_rows) if asset_rows and all(r.get("value") not in (None, "") for r in asset_rows) else None
    liabilities = sum(float(r["balance"]) for r in liability_rows) if liability_rows and all(r.get("balance") not in (None, "") for r in liability_rows) else None
    has_transactions = bool(tx)
    result = {
        "period": args.period,
        "transaction_count": len(tx),
        "income": round(income, 2) if has_transactions else None,
        "outflow_excluding_transfers": round(outflow, 2) if has_transactions else None,
        "operating_surplus_before_goal_saving": round(income - (outflow - goal_saving), 2) if has_transactions else None,
        "cash_after_goal_saving": round(income - outflow, 2) if has_transactions else None,
        "goal_saving_outflows": round(goal_saving, 2) if has_transactions else None,
        "goal_saving_rate_pct": round(goal_saving / income * 100, 1) if has_transactions and income else None,
        "category_outflows": {k: round(v, 2) for k, v in sorted(totals.items(), key=lambda item: -item[1])},
        "known_assets": round(assets, 2) if assets is not None else None,
        "known_liabilities": round(liabilities, 2) if liabilities is not None else None,
        "known_net_worth": round(assets - liabilities, 2) if assets is not None and liabilities is not None else None,
        "evidence_coverage": {"transactions": has_transactions, "assets": assets is not None, "liabilities": liabilities is not None},
        "warnings": (["No transactions are available for this period; cash-flow values are unknown."] if not has_transactions else []) + (["Asset or liability evidence is incomplete; net worth is unknown."] if assets is None or liabilities is None else []) + ["Metrics depend on reconciled signs/categories and complete ledger records. Debt principal, employer contributions, and valuation movement require separate reconciled records."],
    }
    print(json.dumps(result, indent=2))
    return 0


def load_tax_parameters(year: int) -> dict:
    path = ROOT / "knowledge" / "rules" / "tax" / f"za-tax-{year}.json"
    if not path.exists():
        raise SystemExit(f"Missing dated tax parameter file: {rel(path)}")
    return json.loads(path.read_text(encoding="utf-8"))


TAX_2027 = load_tax_parameters(2027)


def tax_estimate(args: argparse.Namespace) -> int:
    tax_year = args.tax_year or rules.active_tax_year(ROOT, args.as_of)
    params = load_tax_parameters(tax_year)
    income = max(0.0, args.taxable_income)
    brackets = params["individual_income_tax"]["brackets"]
    row = next(row for row in brackets if row["upper"] is None or income <= row["upper"])
    gross = row["base_tax"] + row["rate"] * (income - row["excess_over"])
    rebates = params["individual_income_tax"]["rebates"]
    rebate = rebates["primary"] + (rebates["secondary_age_65"] if args.age >= 65 else 0) + (rebates["tertiary_age_75"] if args.age >= 75 else 0)
    normal_tax = max(0, gross - rebate)
    print(json.dumps({
        "tax_year": params["year_of_assessment"],
        "effective": f'{params["effective_from"]} to {params["effective_to"]}',
        "taxable_income": round(income, 2),
        "age": args.age,
        "gross_tax_before_rebates": round(gross, 2),
        "rebates_applied": rebate,
        "estimated_normal_tax": round(normal_tax, 2),
        "average_rate_pct": round(normal_tax / income * 100, 2) if income else 0,
        "warning": "Simplified normal-tax estimate only. Excludes credits, PAYE, lump sums, CGT detail, foreign tax, provisional tax, and filing rules. Verify with SARS/tax practitioner.",
        "parameter_file": f"knowledge/rules/tax/za-tax-{tax_year}.json",
        "source_ids": params["primary_sources"],
        "calculation_id": f"TAX-{tax_year}-{stable_hash({'income': income, 'age': args.age})[:12].upper()}",
    }, indent=2))
    return 0


def monthly_payment(principal: float, annual_rate: float, years: int) -> float:
    return loan_payment(principal, annual_rate, years * 12)


def remaining_balance(principal: float, annual_rate: float, years: int, months_paid: int) -> float:
    return loan_balance(principal, annual_rate, years * 12, months_paid)


def goal_plan(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.assumptions).read_text(encoding="utf-8"))
    required = {"as_of", "target_today_rand", "horizon_months", "current_funding", "annual_inflation", "source_ids", "assumption_set_id"}
    missing = required - data.keys()
    if missing:
        raise SystemExit(f"Missing goal assumptions: {sorted(missing)}")
    if any(str(value).startswith("REPLACE-") for value in [data["assumption_set_id"], *data["source_ids"]]):
        raise SystemExit("Replace placeholder assumption/source IDs before running a real goal plan")
    if float(data["target_today_rand"]) < 0 or float(data["current_funding"]) < 0 or int(data["horizon_months"]) <= 0:
        raise SystemExit("Goal target/current funding must be non-negative and horizon_months positive")
    months = int(data["horizon_months"])
    future_target = float(data["target_today_rand"]) * (1 + float(data["annual_inflation"])) ** (months / 12)
    cases = data.get("cases")
    if not cases:
        raise SystemExit("Goal plan requires explicit low/base/high or other named return cases")
    results = {}
    for name, case in cases.items():
        annual_return = float(case["annual_net_return"])
        contribution = required_contribution(
            future_target,
            float(data["current_funding"]),
            annual_return,
            months,
            timing=data.get("contribution_timing", "end"),
        )
        check_value = future_value(
            float(data["current_funding"]), contribution, annual_return, months,
            timing=data.get("contribution_timing", "end"),
        )
        results[name] = {
            "annual_net_return": annual_return,
            "required_monthly_contribution": round(contribution, 2),
            "future_value_check": round(check_value, 2),
            "check_difference": round(check_value - future_target, 6),
        }
    payload = {
        "methodology_version": "goal-plan-1.0.0",
        "calculation_id": f"GOAL-{stable_hash(data)[:12].upper()}",
        "as_of": data["as_of"],
        "assumption_set_id": data["assumption_set_id"],
        "source_ids": data["source_ids"],
        "future_nominal_target": round(future_target, 2),
        "contribution_timing": data.get("contribution_timing", "end"),
        "cases": results,
        "warning": "Conditional projection, not a guaranteed return or completion date. Recheck taxes, fees, contribution limits, liquidity, and assumptions.",
    }
    print(json.dumps(payload, indent=2))
    return 0


def debt_plan(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.input).read_text(encoding="utf-8"))
    strategy = args.strategy or data.get("strategy", "avalanche")
    result = debt_payoff_plan(
        data.get("debts", []),
        extra_payment=data.get("extra_payment", 0),
        strategy=strategy,
        custom_order=data.get("custom_order"),
        max_months=int(data.get("max_months", 1200)),
    )
    result.update({
        "methodology_version": "debt-plan-1.0.0",
        "calculation_id": f"DEBT-{stable_hash({**data, 'strategy': strategy})[:12].upper()}",
        "as_of": data.get("as_of"),
        "source_ids": data.get("source_ids", []),
        "warning": "Contract illustration only. Confirm daily/monthly interest, fees, insurance, rate changes, settlement terms, allocation rules, arrears, and legal status with current agreements.",
    })
    if not args.include_schedule:
        result.pop("schedule", None)
    print(json.dumps(result, indent=2))
    return 0


def forecast(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.input).read_text(encoding="utf-8"))
    metadata = [data.get("assumption_set_id", ""), *data.get("source_ids", [])]
    if any(str(value).startswith("REPLACE-") for value in metadata):
        raise SystemExit("Replace placeholder assumption/source IDs before running a real forecast")
    method = data.get("method", "deterministic")
    if method == "deterministic":
        if "cases" not in data:
            raise SystemExit("Deterministic forecast requires explicit named cases")
        shared = {k: v for k, v in data.items() if k not in {"cases", "method"}}
        results = {name: deterministic_projection({**shared, **case}) for name, case in data["cases"].items()}
        if not data.get("include_path", False):
            for result in results.values():
                result.pop("path", None)
    elif method == "stochastic":
        results = stochastic_projection(data)
    else:
        raise SystemExit("method must be deterministic or stochastic")
    print(json.dumps({
        "methodology_version": "forecast-1.0.0",
        "calculation_id": f"FORECAST-{stable_hash(data)[:12].upper()}",
        "method": method,
        "as_of": data.get("as_of"),
        "assumption_set_id": data.get("assumption_set_id"),
        "source_ids": data.get("source_ids", []),
        "results": results,
        "warning": "Conditional model, not a prediction, guarantee, or product recommendation.",
    }, indent=2))
    return 0


def tfsa_limit_check(tfsa: dict, params: dict) -> dict:
    complete = bool(tfsa.get("history_complete", False))
    if not complete:
        return {"status": "unknown", "reason": "TFSA contribution history is incomplete", "remaining_annual": None, "remaining_lifetime": None}
    else:
        required = {"annual_contributions", "lifetime_contributions"}
        if not required.issubset(tfsa):
            return {"status": "unknown", "reason": "History marked complete but aggregate contribution fields are missing", "remaining_annual": None, "remaining_lifetime": None}
        annual = float(tfsa.get("annual_contributions", 0))
        lifetime = float(tfsa.get("lifetime_contributions", 0))
        annual_limit = params["tfsa"]["annual_contribution_limit"]
        lifetime_limit = params["tfsa"]["lifetime_contribution_limit"]
        buffer = max(0.0, float(tfsa.get("safety_buffer", 0)))
        remaining_annual = annual_limit - annual
        remaining_lifetime = lifetime_limit - lifetime
        effective_room = min(remaining_annual, remaining_lifetime) - buffer
        status = "over_limit" if min(remaining_annual, remaining_lifetime) < 0 else "near_limit" if effective_room <= 0 else "within_range"
        return {
            "status": status,
            "annual_contributions": annual,
            "lifetime_contributions": lifetime,
            "remaining_annual": remaining_annual,
            "remaining_lifetime": remaining_lifetime,
            "user_safety_buffer": buffer,
            "room_after_buffer": max(0, effective_room),
            "potential_excess": max(0, -remaining_annual, -remaining_lifetime),
            "excess_tax_rate": params["tfsa"]["excess_contribution_tax_rate"],
        }


def threshold_check(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.input).read_text(encoding="utf-8"))
    if "tax_year" not in data or "as_of" not in data:
        raise SystemExit("threshold-check requires explicit tax_year and as_of")
    params = load_tax_parameters(int(data["tax_year"]))
    result = tfsa_limit_check(data.get("tfsa", {}), params)
    print(json.dumps({
        "methodology_version": "threshold-check-1.0.0",
        "calculation_id": f"THRESHOLD-{stable_hash(data)[:12].upper()}",
        "as_of": data.get("as_of"),
        "tax_year": params["year_of_assessment"],
        "source_ids": ["SARS-TFSA", "RSA-RATES-ACT-3-2026"],
        "tfsa": result,
        "warning": "Verify pending deposits, reversals, provider transfers, tax-year posting dates, and complete cross-provider history before contributing.",
    }, indent=2))
    return 0


def rent_vs_buy(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.assumptions).read_text(encoding="utf-8"))
    required = ["horizon_years", "purchase_price", "deposit", "bond_rate_annual", "bond_term_years", "transfer_and_bond_costs", "monthly_rates_levies_insurance", "annual_maintenance_rate", "annual_owner_cost_growth", "annual_property_growth", "selling_cost_rate", "monthly_rent", "annual_rent_growth", "annual_investment_return"]
    missing = [key for key in required if key not in data]
    if missing:
        raise SystemExit(f"Missing assumptions: {missing}")

    months = int(data["horizon_years"] * 12)
    principal = data["purchase_price"] - data["deposit"]
    bond_payment = monthly_payment(principal, data["bond_rate_annual"], data["bond_term_years"])
    renter_investment = data["deposit"] + data["transfer_and_bond_costs"]
    owner_investment = 0.0
    monthly_return = (1 + data["annual_investment_return"]) ** (1 / 12) - 1
    total_owner_cash = data["deposit"] + data["transfer_and_bond_costs"]
    total_rent_cash = 0.0
    for month in range(months):
        year = month // 12
        rent = data["monthly_rent"] * (1 + data["annual_rent_growth"]) ** year
        owner_other = (data["monthly_rates_levies_insurance"] + data["purchase_price"] * data["annual_maintenance_rate"] / 12) * (1 + data["annual_owner_cost_growth"]) ** year
        owner_cost = bond_payment + owner_other
        total_owner_cash += owner_cost
        total_rent_cash += rent
        renter_investment = renter_investment * (1 + monthly_return) + max(0, owner_cost - rent)
        owner_investment = owner_investment * (1 + monthly_return) + max(0, rent - owner_cost)

    property_value = data["purchase_price"] * (1 + data["annual_property_growth"]) ** data["horizon_years"]
    sale_proceeds = property_value * (1 - data["selling_cost_rate"])
    bond_balance = remaining_balance(principal, data["bond_rate_annual"], data["bond_term_years"], months)
    owner_equity = sale_proceeds - bond_balance
    print(json.dumps({
        "as_of": data.get("as_of"),
        "horizon_years": data["horizon_years"],
        "monthly_bond_payment": round(bond_payment, 2),
        "estimated_property_value": round(property_value, 2),
        "estimated_bond_balance": round(bond_balance, 2),
        "buy_terminal_equity_after_sale_costs": round(owner_equity, 2),
        "buy_terminal_invested_cost_difference": round(owner_investment, 2),
        "buy_total_terminal_wealth": round(owner_equity + owner_investment, 2),
        "rent_terminal_investment": round(renter_investment, 2),
        "difference_buy_minus_rent": round(owner_equity + owner_investment - renter_investment, 2),
        "owner_cash_outlay_before_sale": round(total_owner_cash, 2),
        "rent_cash_outlay": round(total_rent_cash, 2),
        "warning": "Illustrative nominal model with equal-budget cost-difference investing. It omits transaction-specific tax, utilities, maintenance shocks, special levies, moving, liquidity, risk, and lifestyle. Run low/base/high sensitivities and verify transfer duty/costs.",
    }, indent=2))
    return 0


def knowledge_check(args: argparse.Namespace) -> int:
    path = ROOT / "knowledge" / "rules" / "source-register.csv"
    today = date.fromisoformat(args.as_of)
    issues = []
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        if not row["retrieved_at"]:
            issues.append({"source_id": row["source_id"], "issue": "missing retrieved_at"})
            continue
        age = (today - date.fromisoformat(row["retrieved_at"])).days
        threshold = 90 if row["tier"] in {"1", "2"} else 365
        if age > threshold:
            issues.append({"source_id": row["source_id"], "issue": f"retrieval is {age} days old; threshold {threshold}"})
        if row["effective_to"] and date.fromisoformat(row["effective_to"]) < today:
            issues.append({"source_id": row["source_id"], "issue": "effective period expired"})
    print(json.dumps({"as_of": args.as_of, "sources_checked": len(rows), "issues": issues, "material_action_requires_live_verification": True}, indent=2))
    return 1 if issues else 0


def score(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.input).read_text(encoding="utf-8"))
    scoring = json.loads((ROOT / "knowledge" / "playbooks" / "config" / "scoring.yml").read_text(encoding="utf-8-sig"))
    weights = scoring["pillars"]
    if sum(weights.values()) != 100:
        raise ValueError("Score pillar weights must total 100")
    scale = scoring["scale_per_pillar"]
    scale_min, scale_max = min(scale), max(scale)
    pillars = data.get("pillars", {})
    assessed = {k: v for k, v in pillars.items() if k in weights and v is not None}
    for key, value in assessed.items():
        if not isinstance(value, (int, float)) or not scale_min <= value <= scale_max:
            raise SystemExit(f"Pillar {key} must be null or {scale_min}..{scale_max}")
    assessed_weight = sum(weights[k] for k in assessed)
    coverage = round(assessed_weight)
    if assessed_weight < data.get("minimum_weight_to_score", 55):
        index = None
        band = "not_yet_scorable"
        interval = None
    else:
        raw = sum(((assessed[k] - scale_min) / (scale_max - scale_min)) * weights[k] for k in assessed) / assessed_weight * 100
        index = int(5 * round(raw / 5))
        uncertainty = max(5, int(5 * math.ceil((100 - coverage) / 20)))
        interval = [max(0, index - uncertainty), min(100, index + uncertainty)]
        band = next(label for label, (low, high) in scoring["bands"].items() if low <= index <= high)
    grade = next(label for label, (low, high) in scoring["confidence"].items() if low <= coverage <= high)
    result = {
        "methodology_version": scoring["methodology_version"],
        "configuration_file": "knowledge/playbooks/config/scoring.yml",
        "as_of": data.get("as_of"),
        "index_rounded": index,
        "indicative_range": interval,
        "health_band": band,
        "coverage_pct": coverage,
        "confidence_grade": grade,
        "pillars": pillars,
        "not_assessed": [k for k in weights if k not in assessed],
        "critical_warnings": data.get("critical_warnings", []),
        "warning": "Scores require evidence-backed rubric judgments. Unknowns are not zero and the interval is indicative, not statistical.",
    }
    print(json.dumps(result, indent=2))
    return 0


def state_command(args: argparse.Namespace) -> int:
    if args.action == "init":
        result = workspace_init.initialize_workspace(ROOT)
    elif args.action == "show":
        result = person_state.read_state(ROOT, args.section)
    elif args.action == "brief":
        result = person_state.refresh_brief(ROOT)
    elif args.action in {"update-profile", "set-goals", "approve-plan"}:
        if not args.approved:
            raise ValueError("An authoritative state change requires explicit user approval and --approved")
        payload = json.loads((ROOT / args.input).read_text(encoding="utf-8-sig"))
        if args.action == "update-profile":
            result = person_state.update_profile(ROOT, payload)
        elif args.action == "set-goals":
            result = person_state.set_goals(ROOT, payload["goals"] if isinstance(payload, dict) else payload)
        else:
            result = person_state.approve_plan(ROOT, payload)
    else:
        raise ValueError(f"Unknown state action: {args.action}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def ingest_command(args: argparse.Namespace) -> int:
    result = documents.ingest(ROOT, args.scope, args.period)
    if (ROOT / "person" / "profile.yml").exists():
        person_state.refresh_brief(ROOT)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def evidence_command(args: argparse.Namespace) -> int:
    if args.action == "search":
        result = evidence.search(ROOT, args.query, args.type, args.limit, args.max_chars)
    else:
        result = evidence.inspect(ROOT, args.source_id, args.query, args.max_chars)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def snapshot_command(args: argparse.Namespace) -> int:
    result = snapshots.create_snapshot(ROOT, args.as_of, args.period)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def rules_command(args: argparse.Namespace) -> int:
    result = rules.search(ROOT, args.query, args.as_of, args.tax_year, args.include_inactive, args.limit)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def council_command(args: argparse.Namespace) -> int:
    if args.action == "search":
        result = council.search(ROOT, args.query, args.stage, args.limit, args.max_chars)
    elif args.action == "inspect":
        result = council.inspect(ROOT, args.video_id, args.query, args.max_chars)
    elif args.action in {"build-index", "rebuild"}:
        result = council_admin.rebuild_indexes(ROOT)
    elif args.action == "members":
        result = council_admin.list_members(ROOT)
    elif args.action == "status":
        result = council_admin.status(ROOT)
    elif args.action == "add":
        result = council_admin.add_member(ROOT, args.name, args.channel, args.member_id, args.seed_video_id)
    elif args.action == "remove":
        result = council_admin.set_enabled(ROOT, args.member_id, False)
    elif args.action == "enable":
        result = council_admin.set_enabled(ROOT, args.member_id, True)
    elif args.action == "update":
        result = (
            council_admin.update_all(ROOT, args.mode, args.max_new, args.model)
            if args.all
            else council_admin.update_member(ROOT, args.member_id, args.mode, args.max_new, args.model)
        )
    elif args.action == "pending":
        result = council_admin.pending_items(ROOT, args.member_id)
    elif args.action == "finalize":
        result = council_admin.finalize_note(ROOT, args.pending, args.note)
    elif args.action == "audit":
        result = council_admin.audit_public_archive(ROOT, args.repair)
    else:
        raise ValueError(f"Unknown council action: {args.action}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def calculate_command(args: argparse.Namespace) -> int:
    data = json.loads((ROOT / args.input).read_text(encoding="utf-8-sig"))
    print(json.dumps(planning.calculate(data), indent=2, ensure_ascii=False))
    return 0


def opportunities_command(args: argparse.Namespace) -> int:
    print(json.dumps(opportunities.scan(ROOT, args.snapshot), indent=2, ensure_ascii=False))
    return 0


def report_command(args: argparse.Namespace) -> int:
    print(json.dumps(reporting.generate(ROOT, args.as_of, args.period, args.snapshot), indent=2, ensure_ascii=False))
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    p = commands.add_parser("init", help="Create the complete private workspace skeleton without overwriting data")
    p.set_defaults(func=initialize_command)
    p = commands.add_parser("index", help="Hash and index immutable original documents")
    p.add_argument("--scope", default="records/originals")
    p.add_argument("--output", default="records/document-index.csv")
    p.set_defaults(func=index_documents)
    p = commands.add_parser("ingest", help="Archive, extract, classify, reconcile, and incrementally index documents")
    p.add_argument("--scope", default="records/inbox")
    p.add_argument("--period", help="Optional statement period YYYY-MM")
    p.set_defaults(func=ingest_command)
    lookup = commands.add_parser("evidence", help="Find existing financial documents without flooding context")
    lookups = lookup.add_subparsers(dest="action", required=True)
    p = lookups.add_parser("search", help="Search document metadata first, returning only bounded relevant excerpts")
    p.add_argument("--query", required=True)
    p.add_argument("--type")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--max-chars", type=int, default=800)
    p.set_defaults(func=evidence_command)
    p = lookups.add_parser("inspect", help="Inspect selected evidence through bounded question-specific excerpts")
    p.add_argument("--source-id", required=True)
    p.add_argument("--query", required=True)
    p.add_argument("--max-chars", type=int, default=1500)
    p.set_defaults(func=evidence_command)
    p = commands.add_parser("snapshot", help="Build or reuse an immutable, evidence-linked financial snapshot")
    p.add_argument("--as-of", default=date.today().isoformat())
    p.add_argument("--period")
    p.set_defaults(func=snapshot_command)
    p = commands.add_parser("rules", help="Retrieve dated South African ground-truth rules and primary sources")
    p.add_argument("--query", required=True)
    p.add_argument("--as-of", default=date.today().isoformat())
    p.add_argument("--tax-year", type=int)
    p.add_argument("--include-inactive", action="store_true")
    p.add_argument("--limit", type=int, default=8)
    p.set_defaults(func=rules_command)
    council_parser = commands.add_parser("council", help="Retrieve or maintain attributed human perspectives")
    council_actions = council_parser.add_subparsers(dest="action", required=True)
    p = council_actions.add_parser("build-index", help="Compatibility alias: rebuild library and search indexes")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("rebuild", help="Rebuild JSON library and lightweight search indexes")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("members", help="List configured council members")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("status", help="Show configured members, archive size, and pending notes")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("add", help="Add an enabled council member from a channel name, URL, or @handle")
    p.add_argument("--name", required=True)
    p.add_argument("--channel", required=True, help="YouTube channel name, URL, or @handle")
    p.add_argument("--member-id", help="Stable lowercase identifier; defaults to the member name")
    p.add_argument("--seed-video-id", help="Optional known video ID that helps resolve channel names")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("remove", help="Disable a member without deleting the local archive")
    p.add_argument("--member-id", required=True)
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("enable", help="Re-enable a configured council member")
    p.add_argument("--member-id", required=True)
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("update", help="Discover new videos, fetch captions, and stage or generate JSON notes")
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--member-id")
    target.add_argument("--all", action="store_true", help="Update every enabled member sequentially")
    p.add_argument("--mode", choices=["codex", "api"], default="codex")
    p.add_argument("--max-new", type=int, help="Maximum new videos for this run; defaults to council.json")
    p.add_argument("--model", help="Required for API mode unless OPENAI_COUNCIL_MODEL is set")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("pending", help="List transcripts waiting for Codex-authored JSON notes")
    p.add_argument("--member-id")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("finalize", help="Validate a note JSON, archive it, and rebuild indexes")
    p.add_argument("--pending", required=True, help="Workspace-relative pending transcript JSON")
    p.add_argument("--note", required=True, help="Workspace-relative four-section note JSON")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("audit", help="Check that distributable JSON notes contain no raw transcript fields")
    p.add_argument("--repair", action="store_true", help="Remove forbidden legacy fields and compact the curated note JSON")
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("search", help="Discover titles or open only shortlisted overviews")
    p.add_argument("--query", required=True)
    p.add_argument("--stage", choices=["discover", "overview"], default="discover")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--max-chars", type=int, default=1200)
    p.set_defaults(func=council_command)
    p = council_actions.add_parser("inspect", help="Read bounded relevant context for one selected council item")
    p.add_argument("--video-id", required=True)
    p.add_argument("--query", required=True)
    p.add_argument("--max-chars", type=int, default=3500)
    p.set_defaults(func=council_command)
    p = commands.add_parser("calculate", help="Run a shared assumption-visible planning calculator")
    p.add_argument("--input", required=True)
    p.set_defaults(func=calculate_command)
    p = commands.add_parser("opportunities", help="Surface evidence-triggered questions that challenge the current plan")
    p.add_argument("--snapshot", help="Optional workspace-relative snapshot; defaults to latest")
    p.set_defaults(func=opportunities_command)
    p = commands.add_parser("report", help="Build a compact current report and append-only snapshot report")
    p.add_argument("--as-of", default=date.today().isoformat())
    p.add_argument("--period", help="Optional selected month YYYY-MM")
    p.add_argument("--snapshot", help="Optional workspace-relative immutable snapshot")
    p.set_defaults(func=report_command)
    p = commands.add_parser("validate", help="Validate normalized ledger structure and basic values")
    p.set_defaults(func=validate_records)
    p = commands.add_parser("metrics", help="Calculate simple reconciled monthly metrics")
    p.add_argument("--period", required=True, help="YYYY-MM")
    p.set_defaults(func=metrics)
    p = commands.add_parser("tax-estimate", help="Simple dated normal-tax bracket estimate")
    p.add_argument("--taxable-income", type=float, required=True)
    p.add_argument("--age", type=int, required=True)
    p.add_argument("--tax-year", type=int, help="Defaults to the single parameter set active on --as-of")
    p.add_argument("--as-of", default=date.today().isoformat())
    p.set_defaults(func=tax_estimate)
    p = commands.add_parser("goal-plan", help="Source-backed low/base/high goal contribution model")
    p.add_argument("--assumptions", required=True)
    p.set_defaults(func=goal_plan)
    p = commands.add_parser("debt-plan", help="Cent-rounded avalanche/snowball/custom debt schedule")
    p.add_argument("--input", required=True)
    p.add_argument("--strategy", choices=["avalanche", "snowball", "custom"])
    p.add_argument("--include-schedule", action="store_true")
    p.set_defaults(func=debt_plan)
    p = commands.add_parser("forecast", help="Deterministic cases or actual seeded stochastic projection")
    p.add_argument("--input", required=True)
    p.set_defaults(func=forecast)
    p = commands.add_parser("threshold-check", help="Check aggregate statutory contribution limits")
    p.add_argument("--input", required=True)
    p.set_defaults(func=threshold_check)
    p = commands.add_parser("rent-vs-buy", help="Illustrative nominal rent-versus-buy model")
    p.add_argument("--assumptions", required=True)
    p.set_defaults(func=rent_vs_buy)
    p = commands.add_parser("knowledge-check", help="Check source retrieval/effective dates")
    p.add_argument("--as-of", default=date.today().isoformat())
    p.set_defaults(func=knowledge_check)
    p = commands.add_parser("score", help="Calculate a confidence-aware score from evidence-backed pillar ratings")
    p.add_argument("--input", required=True)
    p.set_defaults(func=score)
    state = commands.add_parser("state", help="Inspect or explicitly update authoritative person state")
    actions = state.add_subparsers(dest="action", required=True)
    p = actions.add_parser("init", help="Compatibility alias for the complete workspace initializer")
    p.set_defaults(func=state_command)
    p = actions.add_parser("show", help="Read one state file; defaults to the compact adviser brief")
    p.add_argument("--section", choices=sorted(person_state.STATE_FILES), default="brief")
    p.set_defaults(func=state_command)
    p = actions.add_parser("brief", help="Refresh the minimal reusable adviser brief")
    p.set_defaults(func=state_command)
    for action in ("update-profile", "set-goals", "approve-plan"):
        p = actions.add_parser(action, help=f"Apply an explicitly approved {action.replace('-', ' ')}")
        p.add_argument("--input", required=True, help="Workspace-relative JSON or JSON-compatible YAML file")
        p.add_argument("--approved", action="store_true", help="Confirm that the user explicitly approved this state change")
        p.set_defaults(func=state_command)
    return root


if __name__ == "__main__":
    try:
        args = parser().parse_args()
        sys.exit(args.func(args))
    except KeyboardInterrupt:
        sys.exit(130)

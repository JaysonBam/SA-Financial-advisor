"""Dated, compact retrieval over local South African primary-source rules."""

from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path
from typing import Any


SYNONYMS = {
    "tfsa": {"tax free", "tax-free", "tfsa", "contribution room", "lifetime limit"},
    "retirement": {"retirement", "retirement annuity", "pension", "provident", "regulation 28", "reg 28"},
    "regulation_28": {"regulation 28", "reg 28", "retirement portfolio", "foreign exposure", "equity exposure", "infrastructure exposure"},
    "medical": {"medical", "medical aid", "medical scheme", "credit"},
    "personal_tax": {"personal tax", "income tax", "tax bracket", "tax rebate", "tax threshold"},
    "donations": {"donation", "donations", "donations tax", "charity", "section 18a", "s18a", "write off", "deductible"},
    "capital_gains": {"capital gain", "cgt", "primary residence", "asset sale"},
    "interest": {"interest", "taxable interest", "interest exemption"},
    "property": {"property", "transfer duty", "primary residence"},
    "estate": {"estate", "estate duty", "abatement"},
    "deposit_protection": {"deposit", "codi", "bank protection", "covered deposit"},
    "living_annuity": {"living annuity", "drawdown", "retirement income"},
    "two_pot": {"two pot", "two-pot", "savings component", "withdrawal"},
}


STOP_WORDS = {"the", "and", "for", "from", "with", "how", "much", "what", "can", "off", "annual", "limit", "maximum", "minimum", "person", "individual"}


def plain_tokens(value: str) -> set[str]:
    return {item for item in re.findall(r"[a-z0-9]+", value.lower().replace("_", " ")) if len(item) > 1 and item not in STOP_WORDS}


def tokens(value: str) -> set[str]:
    normalized = value.lower().replace("_", " ")
    result = set(re.findall(r"[a-z0-9]+", normalized))
    for topic, words in SYNONYMS.items():
        if topic.replace("_", " ") in normalized or any(word in normalized for word in words):
            result.update(re.findall(r"[a-z0-9]+", " ".join(words)))
            result.update(topic.split("_"))
    return {item for item in result if len(item) > 1 and item not in STOP_WORDS}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def source_map(root: Path) -> dict[str, dict[str, str]]:
    return {row["source_id"]: row for row in read_csv(root / "knowledge" / "rules" / "source-register.csv")}


def _number(value: str) -> int | float | None:
    if value in (None, ""):
        return None
    result = float(value)
    return int(result) if result.is_integer() else result


def threshold_rules(root: Path) -> list[dict[str, Any]]:
    result = []
    for row in read_csv(root / "knowledge" / "rules" / "threshold-register.csv"):
        result.append({
            "rule_id": row["threshold_id"],
            "topic": row["topic"],
            "name": row["name"],
            "jurisdiction": row["jurisdiction"],
            "effective_from": row["effective_from"] or None,
            "effective_to": row["effective_to"] or None,
            "tax_year": int(row["tax_year"]) if row["tax_year"] else None,
            "minimum": _number(row["minimum"]),
            "maximum": _number(row["maximum"]),
            "unit": row["unit"],
            "boundary": row["boundary"],
            "aggregation_basis": row["aggregation_basis"],
            "period_basis": row["period_basis"],
            "carry_forward": row["carry_forward"],
            "withdrawal_effect": row["withdrawal_effect"],
            "consequence": row["consequence"],
            "source_ids": row["source_ids"].split("|") if row["source_ids"] else [],
            "retrieved_at": row["retrieved_at"] or None,
            "verify_before_action": row["verify_before_action"].lower() == "true",
            "notes": row["notes"],
        })
    return result


def tax_parameter_rules(root: Path) -> list[dict[str, Any]]:
    result = []
    for path in sorted((root / "knowledge" / "rules" / "tax").glob("za-tax-*.json")):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        common = {
            "jurisdiction": "ZA",
            "effective_from": data["effective_from"],
            "effective_to": data["effective_to"],
            "tax_year": data["year_of_assessment"],
            "source_ids": data["primary_sources"],
            "retrieved_at": data["retrieved_at"],
            "verify_before_action": data["verify_before_action"],
            "parameter_file": path.relative_to(root).as_posix(),
        }
        definitions = [
            ("ZA-PIT-BRACKETS", "personal_tax", "Individual income-tax brackets and rebates", {"brackets": data["individual_income_tax"]["brackets"], "rebates": data["individual_income_tax"]["rebates"], "thresholds": data["individual_income_tax"]["thresholds"]}, ["SARS-PIT-RATES", "SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-MEDICAL-CREDITS", "medical", "Monthly medical scheme fee tax credits", data["medical_scheme_fee_credit_monthly"], ["SARS-MEDICAL", "SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-CGT", "capital_gains", "Individual capital-gains parameters", data["capital_gains"], ["SARS-CGT", "SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-DONATIONS-TAX", "donations", "Donations-tax exemption and rates for natural persons", data["donations_tax"], ["SARS-DONATIONS-TAX", "SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-S18A-DEDUCTION", "donations", "Section 18A qualifying-donation deduction", data.get("section18a_donation_deduction", {}), ["SARS-S18A"]),
            ("ZA-ESTATE-DUTY", "estate", "Estate-duty abatement and rates", data["estate_duty"], ["SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-TRANSFER-DUTY", "property", "Transfer-duty brackets", {"effective_from": data["transfer_duty_effective_from"], "brackets": data["transfer_duty"]}, ["SARS-TRANSFER", "SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-INTEREST-EXEMPTION", "taxable_interest", "South African source interest exemption", data["interest_exemption"], ["SARS-INTEREST", "SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
            ("ZA-DIVIDENDS-TAX", "dividends", "Dividends tax rate", {"rate": data["dividends_tax_rate"]}, ["SARS-INTEREST", "SARS-BUDGET-2026"]),
            ("ZA-STT", "securities_tax", "Securities transfer tax rate", {"rate": data["securities_transfer_tax_rate"]}, ["SARS-BUDGET-2026", "RSA-RATES-ACT-3-2026"]),
        ]
        for identifier, topic, name, values, specific_sources in definitions:
            if values:
                result.append({"rule_id": f"{identifier}-{data['year_of_assessment']}", "topic": topic, "name": name, "values": values, **common, "source_ids": specific_sources})
    return result


def status_on(rule: dict[str, Any], as_of: date, tax_year: int | None) -> str:
    if tax_year is not None and rule.get("tax_year") not in {None, tax_year}:
        return "other_tax_year"
    if rule.get("effective_from") and date.fromisoformat(rule["effective_from"]) > as_of:
        return "upcoming"
    if rule.get("effective_to") and date.fromisoformat(rule["effective_to"]) < as_of:
        return "expired"
    return "active"


def freshness(rule: dict[str, Any], as_of: date) -> dict[str, Any]:
    retrieved = rule.get("retrieved_at")
    age = (as_of - date.fromisoformat(retrieved)).days if retrieved else None
    return {
        "retrieved_at": retrieved,
        "age_days": age,
        "live_verification_required": bool(rule.get("verify_before_action")) or age is None or age > 90,
    }


def conflicts(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for rule in rules:
        grouped.setdefault((rule["topic"], rule["name"]), []).append(rule)
    issues = []
    for (topic, name), members in grouped.items():
        values = {json.dumps({key: member.get(key) for key in ("minimum", "maximum", "unit", "values")}, sort_keys=True) for member in members}
        if len(members) > 1 and len(values) > 1:
            issues.append({"topic": topic, "name": name, "rule_ids": [member["rule_id"] for member in members]})
    return issues


def search(root: Path, query: str, as_of: str, tax_year: int | None = None, include_inactive: bool = False, limit: int = 8) -> dict[str, Any]:
    if not query.strip():
        raise ValueError("Rule search requires a non-empty question or topic")
    effective_date = date.fromisoformat(as_of)
    source_register = source_map(root)
    query_tokens = tokens(query)
    ranked = []
    parameter_rules = tax_parameter_rules(root)
    generated_donation_years = {rule["tax_year"] for rule in parameter_rules if rule["rule_id"].startswith("ZA-DONATIONS-TAX-")}
    generated_s18a_years = {rule["tax_year"] for rule in parameter_rules if rule["rule_id"].startswith("ZA-S18A-DEDUCTION-")}
    all_rules = []
    for rule in threshold_rules(root):
        if rule["rule_id"].startswith("ZA-DONATIONS-TAX-EXEMPT-") and rule.get("tax_year") in generated_donation_years:
            continue
        if rule["rule_id"] == "ZA-S18A-DEDUCTION-PCT" and (tax_year in generated_s18a_years or tax_year is None):
            continue
        all_rules.append(rule)
    all_rules.extend(parameter_rules)
    for rule in all_rules:
        state = status_on(rule, effective_date, tax_year)
        if state != "active" and not include_inactive:
            continue
        searchable = plain_tokens(f"{rule['topic']} {rule['name']} {rule.get('notes', '')}")
        score = len(query_tokens.intersection(searchable))
        normalized_query = query.lower()
        topic_synonyms = SYNONYMS.get(rule["topic"], set())
        if rule["topic"].replace("_", " ") in normalized_query or any(term in normalized_query for term in topic_synonyms):
            score += 6
        if score >= 3:
            ranked.append((score, rule, state))
    matches = []
    for score, rule, state in sorted(ranked, key=lambda item: (-item[0], item[1]["rule_id"]))[:limit]:
        sources = []
        for source_id in rule.get("source_ids", []):
            source = source_register.get(source_id)
            sources.append({"source_id": source_id, "publisher": source.get("publisher") if source else None, "title": source.get("title") if source else None, "url": source.get("url") if source else None, "tier": int(source["tier"]) if source and source.get("tier") else None})
        matches.append({**rule, "status_as_of": state, "relevance": score, "freshness": freshness(rule, effective_date), "sources": sources})
    return {
        "query": query,
        "as_of": as_of,
        "tax_year": tax_year,
        "matches": matches,
        "conflicts": conflicts([item[1] for item in ranked if item[2] == "active"]),
        "ground_truth_policy": "Verify changeable material rules against the linked current primary sources before action.",
    }


def active_tax_year(root: Path, as_of: str) -> int:
    effective_date = date.fromisoformat(as_of)
    candidates = []
    for path in (root / "knowledge" / "rules" / "tax").glob("za-tax-*.json"):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if date.fromisoformat(data["effective_from"]) <= effective_date <= date.fromisoformat(data["effective_to"]):
            candidates.append(int(data["year_of_assessment"]))
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one tax parameter set effective on {as_of}; found {candidates}")
    return candidates[0]

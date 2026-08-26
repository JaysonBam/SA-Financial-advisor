"""Reusable, assumption-visible personal-finance planning calculations."""

from __future__ import annotations

import hashlib
import json
from typing import Callable


def require_number(data: dict, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    if name not in data or not isinstance(data[name], (int, float)):
        raise ValueError(f"{name} must be an explicit number")
    value = float(data[name])
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return value


def financial_independence(data: dict) -> dict:
    spending = require_number(data, "annual_spending_today", 0)
    rates = data.get("withdrawal_rates")
    if not isinstance(rates, list) or len(rates) < 2:
        raise ValueError("withdrawal_rates must contain at least two explicit scenario rates")
    results = []
    for rate in sorted(float(item) for item in rates):
        if not 0 < rate < 0.20:
            raise ValueError("each withdrawal rate must be greater than zero and below 0.20")
        results.append({"withdrawal_rate": rate, "capital_target_today": round(spending / rate, 2)})
    return {
        "method": "annual spending divided by explicit withdrawal-rate scenario",
        "annual_spending_today": spending,
        "scenarios": results,
        "warning": "A capital-target range is a rule-of-thumb scenario, not a success probability or safe withdrawal recommendation. Model tax, fees, inflation, longevity, sequence risk, other income, healthcare, and flexibility separately.",
    }


def emergency_reserve(data: dict) -> dict:
    essentials = require_number(data, "monthly_essential_spending", 0)
    months = data.get("months")
    if not isinstance(months, list) or not months:
        raise ValueError("months must contain explicit reserve-duration scenarios")
    durations = sorted({float(item) for item in months})
    if any(item <= 0 or item > 36 for item in durations):
        raise ValueError("reserve months must be greater than zero and no more than 36")
    return {
        "method": "monthly essential spending multiplied by explicit reserve months",
        "monthly_essential_spending": essentials,
        "scenarios": [{"months": item, "target": round(essentials * item, 2)} for item in durations],
        "warning": "Choose duration from income stability, dependants, cover, access time, health, and likely shocks; this is not a universal target.",
    }


def retirement_deduction(data: dict) -> dict:
    remuneration = require_number(data, "remuneration", 0)
    taxable = require_number(data, "taxable_income_before_retirement_deduction", 0)
    contributions = require_number(data, "qualifying_current_contributions", 0)
    carry = require_number(data, "carried_forward_contributions", 0)
    percentage = require_number(data, "percentage_limit", 0, 1)
    cap = require_number(data, "monetary_cap", 0)
    statutory_base = max(remuneration, taxable)
    available = contributions + carry
    deductible = min(available, percentage * statutory_base, cap)
    return {
        "method": "lesser of available qualifying contributions, percentage of simplified statutory base, and monetary cap",
        "statutory_base_used": statutory_base,
        "available_qualifying_contributions": available,
        "percentage_limb": round(percentage * statutory_base, 2),
        "monetary_cap": cap,
        "illustrative_deduction": round(deductible, 2),
        "unutilized_available_contributions": round(max(0, available - deductible), 2),
        "warning": "Illustrative section 11F planning check only. The statutory taxable-income base, employer deemed contributions, exclusions, carry-forward and assessment treatment can differ; verify current SARS rules and obtain filing review.",
    }


def medical_credit(data: dict) -> dict:
    members_value = require_number(data, "members", 1)
    months_value = require_number(data, "months", 1, 12)
    if not members_value.is_integer() or not months_value.is_integer():
        raise ValueError("members and months must be whole numbers")
    members = int(members_value)
    months = int(months_value)
    first = require_number(data, "first_person_monthly", 0)
    second = require_number(data, "second_person_monthly", 0)
    additional = require_number(data, "each_additional_monthly", 0)
    monthly = first + (second if members >= 2 else 0) + additional * max(0, members - 2)
    return {
        "method": "section 6A monthly member credits multiplied by covered months",
        "members": members,
        "months": months,
        "monthly_credit": round(monthly, 2),
        "annual_credit_for_covered_months": round(monthly * months, 2),
        "warning": "This covers the basic medical scheme fee tax credit only, not the additional medical-expenses credit or PAYE/assessment reconciliation.",
    }


def capital_gain(data: dict) -> dict:
    proceeds = require_number(data, "proceeds", 0)
    base_cost = require_number(data, "base_cost", 0)
    exclusion = require_number(data, "annual_exclusion", 0)
    inclusion = require_number(data, "individual_inclusion_rate", 0, 1)
    marginal = require_number(data, "marginal_tax_rate", 0, 1)
    gain = proceeds - base_cost
    net_gain = max(0, gain - exclusion)
    taxable_gain = net_gain * inclusion
    return {
        "method": "simplified proceeds less base cost, annual exclusion, inclusion rate, and supplied marginal rate",
        "capital_gain_before_exclusion": round(gain, 2),
        "net_gain_after_annual_exclusion": round(net_gain, 2),
        "taxable_capital_gain": round(taxable_gain, 2),
        "illustrative_normal_tax_on_gain": round(taxable_gain * marginal, 2),
        "warning": "Asset-specific exclusions, losses, primary-residence rules, transaction costs, timing, ownership and the actual marginal rate can reverse this illustration. Property disposal and filing require professional review.",
    }


def real_return(data: dict) -> dict:
    nominal = require_number(data, "nominal_return", -0.99)
    inflation = require_number(data, "inflation", -0.99)
    real = (1 + nominal) / (1 + inflation) - 1
    return {"method": "exact Fisher relationship", "nominal_return": nominal, "inflation": inflation, "real_return": round(real, 10)}


CALCULATIONS: dict[str, Callable[[dict], dict]] = {
    "financial_independence": financial_independence,
    "emergency_reserve": emergency_reserve,
    "retirement_deduction": retirement_deduction,
    "medical_credit": medical_credit,
    "capital_gain": capital_gain,
    "real_return": real_return,
}


def calculate(data: dict) -> dict:
    name = data.get("calculation")
    if name not in CALCULATIONS:
        raise ValueError(f"calculation must be one of {', '.join(sorted(CALCULATIONS))}")
    if not data.get("as_of"):
        raise ValueError("as_of is required")
    if not data.get("assumption_set_id") or str(data["assumption_set_id"]).startswith("REPLACE-"):
        raise ValueError("a non-placeholder assumption_set_id is required")
    if name in {"retirement_deduction", "medical_credit", "capital_gain"} and not data.get("source_ids"):
        raise ValueError(f"{name} requires dated source_ids for its legal parameters")
    result = CALCULATIONS[name](data)
    identity = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12].upper()
    return {
        "calculation_id": f"{name.upper().replace('_', '-')}-{identity}",
        "methodology_version": "planning-calculators-1.0.0",
        "calculation": name,
        "as_of": data["as_of"],
        "source_ids": data.get("source_ids", []),
        "assumption_set_id": data.get("assumption_set_id"),
        "result": result,
    }

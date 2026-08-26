#!/usr/bin/env python3
"""Auditable financial maths for the South African finance workspace.

The module contains no product recommendation, market forecast, or implicit
economic assumption. Callers must provide and source every scenario input.
Currency schedules use Decimal; stochastic projections use NumPy with a
recorded seed and are explicitly model-dependent.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
from typing import Any, Iterable


CENT = Decimal("0.01")


def money(value: Decimal | float | int | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def periodic_rate(annual_effective_rate: float, periods_per_year: int = 12) -> float:
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if annual_effective_rate <= -1:
        raise ValueError("annual_effective_rate must be greater than -100%")
    return (1.0 + annual_effective_rate) ** (1.0 / periods_per_year) - 1.0


def periodic_drag(annual_effective_drag: float, periods_per_year: int = 12) -> float:
    """Periodic deduction whose repeated product equals 1 - annual drag."""
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    if not 0 <= annual_effective_drag < 1:
        raise ValueError("annual_effective_drag must be between 0% inclusive and 100% exclusive")
    return 1.0 - (1.0 - annual_effective_drag) ** (1.0 / periods_per_year)


def fisher_real_rate(nominal_rate: float, inflation_rate: float) -> float:
    if inflation_rate <= -1:
        raise ValueError("inflation_rate must be greater than -100%")
    return (1.0 + nominal_rate) / (1.0 + inflation_rate) - 1.0


def future_value(
    present_value: float,
    contribution: float,
    annual_effective_rate: float,
    periods: int,
    *,
    periods_per_year: int = 12,
    timing: str = "end",
) -> float:
    """Future value with positive assets and positive contributions."""
    if periods < 0:
        raise ValueError("periods cannot be negative")
    if timing not in {"begin", "end"}:
        raise ValueError("timing must be 'begin' or 'end'")
    rate = periodic_rate(annual_effective_rate, periods_per_year)
    if abs(rate) < 1e-15:
        return present_value + contribution * periods
    annuity = ((1 + rate) ** periods - 1) / rate
    if timing == "begin":
        annuity *= 1 + rate
    return present_value * (1 + rate) ** periods + contribution * annuity


def required_contribution(
    target_future_value: float,
    present_value: float,
    annual_effective_rate: float,
    periods: int,
    *,
    periods_per_year: int = 12,
    timing: str = "end",
) -> float:
    if periods <= 0:
        return 0.0 if present_value >= target_future_value else math.inf
    if timing not in {"begin", "end"}:
        raise ValueError("timing must be 'begin' or 'end'")
    rate = periodic_rate(annual_effective_rate, periods_per_year)
    future_present = present_value * (1 + rate) ** periods
    gap = target_future_value - future_present
    if gap <= 0:
        return 0.0
    if abs(rate) < 1e-15:
        return gap / periods
    annuity = ((1 + rate) ** periods - 1) / rate
    if timing == "begin":
        annuity *= 1 + rate
    return gap / annuity


def loan_payment(principal: float, annual_nominal_rate: float, periods: int) -> float:
    """Level end-of-period payment using annual nominal rate / 12 convention."""
    if principal < 0 or periods <= 0 or annual_nominal_rate < 0:
        raise ValueError("principal/rate must be non-negative and periods positive")
    rate = annual_nominal_rate / 12
    if rate == 0:
        return principal / periods
    return principal * rate * (1 + rate) ** periods / ((1 + rate) ** periods - 1)


def loan_balance(principal: float, annual_nominal_rate: float, periods: int, paid: int) -> float:
    if not 0 <= paid <= periods:
        raise ValueError("paid must be between zero and periods")
    payment = loan_payment(principal, annual_nominal_rate, periods)
    rate = annual_nominal_rate / 12
    if rate == 0:
        return max(0.0, principal - payment * paid)
    return max(0.0, principal * (1 + rate) ** paid - payment * ((1 + rate) ** paid - 1) / rate)


@dataclass
class DebtState:
    debt_id: str
    balance: Decimal
    annual_nominal_rate: Decimal
    minimum_payment: Decimal
    monthly_fee: Decimal = Decimal("0")
    monthly_credit_life: Decimal = Decimal("0")

    @classmethod
    def from_dict(cls, row: dict[str, Any]) -> "DebtState":
        required = {"debt_id", "balance", "annual_rate", "minimum_payment"}
        missing = required - row.keys()
        if missing:
            raise ValueError(f"Debt is missing fields: {sorted(missing)}")
        debt = cls(
            debt_id=str(row["debt_id"]),
            balance=money(row["balance"]),
            annual_nominal_rate=Decimal(str(row["annual_rate"])),
            minimum_payment=money(row["minimum_payment"]),
            monthly_fee=money(row.get("monthly_fee", 0)),
            monthly_credit_life=money(row.get("monthly_credit_life", 0)),
        )
        if debt.balance < 0 or debt.annual_nominal_rate < 0 or debt.minimum_payment < 0:
            raise ValueError("Debt balance, rate, and minimum payment must be non-negative")
        return debt


def debt_payoff_plan(
    debts: Iterable[dict[str, Any]],
    *,
    extra_payment: float = 0,
    strategy: str = "avalanche",
    custom_order: list[str] | None = None,
    max_months: int = 1200,
) -> dict[str, Any]:
    """Cent-rounded, period-by-period fixed-budget debt payoff simulation."""
    states = [DebtState.from_dict(row) for row in debts]
    if not states:
        raise ValueError("At least one debt is required")
    if len({d.debt_id for d in states}) != len(states):
        raise ValueError("debt_id values must be unique")
    if strategy not in {"avalanche", "snowball", "custom"}:
        raise ValueError("strategy must be avalanche, snowball, or custom")
    if strategy == "custom" and set(custom_order or []) != {d.debt_id for d in states}:
        raise ValueError("custom_order must contain every debt_id exactly once")
    extra = money(extra_payment)
    if extra < 0:
        raise ValueError("extra_payment cannot be negative")

    fixed_budget = sum((d.minimum_payment for d in states), Decimal("0")) + extra
    totals = {d.debt_id: {"interest": Decimal("0"), "fees": Decimal("0"), "payments": Decimal("0")} for d in states}
    payoff_month: dict[str, int] = {}
    schedule: list[dict[str, Any]] = []
    warnings: list[str] = []
    custom_rank = {debt_id: i for i, debt_id in enumerate(custom_order or [])}

    for month_no in range(1, max_months + 1):
        active = [d for d in states if d.balance > 0]
        if not active:
            break

        due: dict[str, Decimal] = {}
        accrued: dict[str, tuple[Decimal, Decimal]] = {}
        for debt in active:
            interest = money(debt.balance * debt.annual_nominal_rate / Decimal("12"))
            fees = debt.monthly_fee + debt.monthly_credit_life
            accrued[debt.debt_id] = (interest, fees)
            debt.balance = money(debt.balance + interest + fees)
            due[debt.debt_id] = min(debt.minimum_payment, debt.balance)
            if debt.minimum_payment <= interest + fees and debt.balance > debt.minimum_payment:
                message = f"{debt.debt_id}: contractual minimum may not reduce principal at month {month_no}"
                if message not in warnings:
                    warnings.append(message)

        minimum_total = sum(due.values(), Decimal("0"))
        if fixed_budget < minimum_total:
            raise ValueError("Fixed payment budget is below required contractual minimums")

        remaining = fixed_budget - minimum_total
        if strategy == "avalanche":
            priority = sorted(active, key=lambda d: (-d.annual_nominal_rate, d.balance, d.debt_id))
        elif strategy == "snowball":
            priority = sorted(active, key=lambda d: (d.balance, -d.annual_nominal_rate, d.debt_id))
        else:
            priority = sorted(active, key=lambda d: custom_rank[d.debt_id])

        planned = dict(due)
        for debt in priority:
            room = debt.balance - planned[debt.debt_id]
            extra_for_debt = min(max(Decimal("0"), room), remaining)
            planned[debt.debt_id] += extra_for_debt
            remaining -= extra_for_debt
            if remaining <= 0:
                break

        for debt in active:
            opening_after_accrual = debt.balance
            payment = min(planned[debt.debt_id], debt.balance)
            debt.balance = money(debt.balance - payment)
            interest, fees = accrued[debt.debt_id]
            totals[debt.debt_id]["interest"] += interest
            totals[debt.debt_id]["fees"] += fees
            totals[debt.debt_id]["payments"] += payment
            principal_paid = money(max(Decimal("0"), payment - interest - fees))
            schedule.append({
                "month": month_no,
                "debt_id": debt.debt_id,
                "balance_after_accrual": float(opening_after_accrual),
                "interest": float(interest),
                "fees": float(fees),
                "payment": float(payment),
                "principal_paid": float(principal_paid),
                "ending_balance": float(debt.balance),
            })
            if debt.balance == 0 and debt.debt_id not in payoff_month:
                payoff_month[debt.debt_id] = month_no
    else:
        warnings.append(f"Not repaid within max_months={max_months}")

    remaining_balance = sum((d.balance for d in states), Decimal("0"))
    return {
        "strategy": strategy,
        "fixed_monthly_budget": float(fixed_budget),
        "months_to_debt_free": max(payoff_month.values()) if remaining_balance == 0 and payoff_month else None,
        "payoff_month": payoff_month,
        "total_interest": float(money(sum((v["interest"] for v in totals.values()), Decimal("0")))),
        "total_fees": float(money(sum((v["fees"] for v in totals.values()), Decimal("0")))),
        "total_payments": float(money(sum((v["payments"] for v in totals.values()), Decimal("0")))),
        "remaining_balance": float(money(remaining_balance)),
        "by_debt": {k: {name: float(money(value)) for name, value in values.items()} for k, values in totals.items()},
        "schedule": schedule,
        "warnings": warnings,
    }


def deterministic_projection(data: dict[str, Any]) -> dict[str, Any]:
    required = {"starting_balance", "monthly_contribution", "horizon_months", "annual_return", "annual_fee", "annual_tax_drag", "annual_inflation", "annual_contribution_growth", "contribution_timing"}
    missing = required - data.keys()
    if missing:
        raise ValueError(f"Projection is missing fields: {sorted(missing)}")
    if not isinstance(data["horizon_months"], int) or isinstance(data["horizon_months"], bool):
        raise ValueError("horizon_months must be a positive integer")
    months = data["horizon_months"]
    if months <= 0:
        raise ValueError("horizon_months must be positive")
    balance = float(data["starting_balance"])
    contribution = float(data["monthly_contribution"])
    if balance < 0 or contribution < 0:
        raise ValueError("starting_balance and monthly_contribution must be non-negative for accumulation")
    timing = data["contribution_timing"]
    if timing not in {"begin", "end"}:
        raise ValueError("contribution_timing must be begin or end")
    gross_monthly = periodic_rate(float(data["annual_return"]))
    fee_monthly = periodic_drag(float(data["annual_fee"]))
    tax_drag_monthly = periodic_drag(float(data["annual_tax_drag"]))
    inflation_monthly = periodic_rate(float(data["annual_inflation"]))
    contribution_growth = float(data["annual_contribution_growth"])
    if contribution_growth <= -1:
        raise ValueError("annual_contribution_growth must be greater than -100%")
    path = []
    total_contributions = 0.0

    for month_no in range(1, months + 1):
        if timing == "begin":
            balance += contribution
            total_contributions += contribution
        balance *= 1 + gross_monthly
        balance *= max(0.0, 1 - fee_monthly)
        balance *= max(0.0, 1 - tax_drag_monthly)
        if timing == "end":
            balance += contribution
            total_contributions += contribution
        if month_no % 12 == 0:
            contribution *= 1 + contribution_growth
        path.append({"month": month_no, "nominal_balance": balance, "today_rand_balance": balance / (1 + inflation_monthly) ** month_no})

    return {
        "nominal_ending_balance": round(balance, 2),
        "today_rand_ending_balance": round(balance / (1 + inflation_monthly) ** months, 2),
        "total_contributions": round(total_contributions, 2),
        "exact_real_return_before_cashflows": fisher_real_rate((1 + float(data["annual_return"])) * (1 - float(data["annual_fee"])) * (1 - float(data["annual_tax_drag"])) - 1, float(data["annual_inflation"])),
        "path": path,
    }


def stochastic_projection(data: dict[str, Any]) -> dict[str, Any]:
    """Actual seeded simulation; output probabilities remain assumption-dependent."""
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("NumPy is required for stochastic projections") from exc

    required = {"starting_balance", "monthly_contribution", "monthly_withdrawal", "horizon_months", "annual_return_mean", "annual_volatility", "annual_fee", "annual_inflation", "trials", "seed", "success_definition", "distribution_source_ids"}
    missing = required - data.keys()
    if missing:
        raise ValueError(f"Simulation is missing fields: {sorted(missing)}")
    months = int(data["horizon_months"])
    trials = int(data["trials"])
    if months <= 0 or trials < 1000:
        raise ValueError("horizon_months must be positive and trials at least 1000")
    if float(data["starting_balance"]) < 0 or float(data["monthly_contribution"]) < 0 or float(data["monthly_withdrawal"]) < 0:
        raise ValueError("balances, contributions, and withdrawals must be non-negative")
    if not data["distribution_source_ids"]:
        raise ValueError("distribution_source_ids cannot be empty")
    success_definition = data["success_definition"]
    allowed_success = {"terminal_real_balance_at_least", "never_depleted"}
    if success_definition not in allowed_success:
        raise ValueError(f"success_definition must be one of {sorted(allowed_success)}")
    rng = np.random.default_rng(int(data["seed"]))
    monthly_mean = periodic_rate(float(data["annual_return_mean"]))
    monthly_vol = float(data["annual_volatility"]) / math.sqrt(12)
    returns = rng.normal(monthly_mean, monthly_vol, size=(trials, months))
    returns = np.maximum(returns, -1.0)
    fee_monthly = periodic_drag(float(data["annual_fee"]))
    inflation_monthly = periodic_rate(float(data["annual_inflation"]))
    balances = np.full(trials, float(data["starting_balance"]), dtype=float)
    contribution = float(data["monthly_contribution"])
    withdrawals = float(data["monthly_withdrawal"])
    depleted = np.zeros(trials, dtype=bool)
    for month_no in range(months):
        balances *= 1 + returns[:, month_no]
        balances *= max(0.0, 1 - fee_monthly)
        balances += contribution - withdrawals
        balances = np.maximum(balances, 0.0)
        depleted |= balances <= 0
    today_rand = balances / (1 + inflation_monthly) ** months
    target = data.get("target_today_rand")
    if success_definition == "terminal_real_balance_at_least":
        if target is None or float(target) <= 0:
            raise ValueError("terminal_real_balance_at_least requires target_today_rand greater than zero")
        success = float(np.mean(today_rand >= float(target)))
    else:
        success = float(np.mean(~depleted))
    return {
        "trials": trials,
        "seed": int(data["seed"]),
        "distribution": "independent normal monthly simple returns clipped at -100%",
        "percentiles_today_rand": {str(p): round(float(np.percentile(today_rand, p)), 2) for p in (5, 10, 25, 50, 75, 90, 95)},
        "target_today_rand": target,
        "success_definition": success_definition,
        "model_success_rate": success,
        "depletion_rate": float(np.mean(depleted)),
        "warning": "Model-dependent simulation, not a forecast or guarantee. Normal independent returns omit regime shifts, fat tails, changing correlations, tax-law changes, and behaviour unless explicitly modelled.",
    }

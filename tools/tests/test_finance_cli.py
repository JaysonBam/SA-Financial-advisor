import argparse
import contextlib
import importlib.util
import io
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).resolve().parents[1] / "finance_cli.py"
SPEC = importlib.util.spec_from_file_location("finance_cli", MODULE_PATH)
finance_cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(finance_cli)


class FinanceCliTests(unittest.TestCase):
    def test_blank_month_metrics_preserve_unknown_values(self):
        output = io.StringIO()
        with mock.patch.object(finance_cli, "read_rows", return_value=[]):
            with contextlib.redirect_stdout(output):
                finance_cli.metrics(argparse.Namespace(period="2026-08"))
        result = json.loads(output.getvalue())
        self.assertIsNone(result["income"])
        self.assertIsNone(result["outflow_excluding_transfers"])
        self.assertIsNone(result["known_assets"])
        self.assertIsNone(result["known_liabilities"])
        self.assertIsNone(result["known_net_worth"])

    def test_scoped_document_index_retains_previous_documents(self):
        temporary_root = Path(tempfile.mkdtemp(prefix="sa-finance-index-")).resolve()
        temporary_parent = Path(tempfile.gettempdir()).resolve()
        self.assertTrue(temporary_root.is_relative_to(temporary_parent))
        try:
            baseline = temporary_root / "records" / "originals" / "baseline"
            monthly = temporary_root / "records" / "originals" / "monthly" / "2026-08"
            baseline.mkdir(parents=True)
            monthly.mkdir(parents=True)
            (baseline / "employment.txt").write_text("baseline evidence", encoding="utf-8")
            (monthly / "statement.txt").write_text("monthly evidence", encoding="utf-8")
            with mock.patch.object(finance_cli, "ROOT", temporary_root):
                with contextlib.redirect_stdout(io.StringIO()):
                    finance_cli.index_documents(argparse.Namespace(scope="records/originals/baseline", output="records/document-index.csv"))
                    finance_cli.index_documents(argparse.Namespace(scope="records/originals/monthly/2026-08", output="records/document-index.csv"))
            index_text = (temporary_root / "records" / "document-index.csv").read_text(encoding="utf-8")
            self.assertIn("records/originals/baseline/employment.txt", index_text)
            self.assertIn("records/originals/monthly/2026-08/statement.txt", index_text)
        finally:
            if temporary_root.is_relative_to(temporary_parent):
                shutil.rmtree(temporary_root)

    def test_monthly_payment_zero_rate(self):
        self.assertAlmostEqual(finance_cli.monthly_payment(120000, 0, 10), 1000)

    def test_remaining_balance_zero_rate(self):
        self.assertAlmostEqual(finance_cli.remaining_balance(120000, 0, 10, 12), 108000)

    def test_tax_bracket_boundaries_are_continuous(self):
        brackets = finance_cli.TAX_2027["individual_income_tax"]["brackets"]
        for index in range(len(brackets) - 1):
            row, next_row = brackets[index], brackets[index + 1]
            tax_at_upper = row["base_tax"] + row["rate"] * (row["upper"] - row["excess_over"])
            self.assertAlmostEqual(tax_at_upper, next_row["base_tax"], places=6)
            self.assertEqual(next_row["excess_over"], row["upper"])

    def test_tax_at_500k_before_rebate(self):
        income = 500000
        row = next(row for row in finance_cli.TAX_2027["individual_income_tax"]["brackets"] if row["upper"] is None or income <= row["upper"])
        gross = row["base_tax"] + row["rate"] * (income - row["excess_over"])
        self.assertAlmostEqual(gross, 116237)

    def test_bond_balance_falls(self):
        principal = 1800000
        balance = finance_cli.remaining_balance(principal, 0.10, 20, 120)
        self.assertGreater(balance, 0)
        self.assertLess(balance, principal)

    def test_goal_contribution_ties_to_future_value(self):
        contribution = finance_cli.required_contribution(500000, 50000, 0.06, 120)
        result = finance_cli.future_value(50000, contribution, 0.06, 120)
        self.assertAlmostEqual(result, 500000, places=5)

    def test_goal_zero_rate_and_overfunded_edges(self):
        self.assertAlmostEqual(finance_cli.required_contribution(120000, 0, 0, 120), 1000)
        self.assertEqual(finance_cli.required_contribution(100000, 120000, 0.05, 120), 0)
        self.assertTrue(math.isinf(finance_cli.required_contribution(100000, 0, 0.05, 0)))

    def test_avalanche_not_more_interest_than_snowball_same_budget(self):
        debts = [
            {"debt_id": "HIGH", "balance": 20000, "annual_rate": 0.24, "minimum_payment": 600, "monthly_fee": 0},
            {"debt_id": "LOW", "balance": 5000, "annual_rate": 0.08, "minimum_payment": 300, "monthly_fee": 0},
        ]
        avalanche = finance_cli.debt_payoff_plan(debts, extra_payment=500, strategy="avalanche")
        snowball = finance_cli.debt_payoff_plan(debts, extra_payment=500, strategy="snowball")
        self.assertLessEqual(avalanche["total_interest"], snowball["total_interest"])
        self.assertEqual(avalanche["remaining_balance"], 0)

    def test_debt_zero_rate_and_fee_schedule(self):
        result = finance_cli.debt_payoff_plan([
            {"debt_id": "ZERO", "balance": 1200, "annual_rate": 0, "minimum_payment": 100, "monthly_fee": 10}
        ], strategy="avalanche")
        self.assertEqual(result["months_to_debt_free"], 14)
        self.assertEqual(result["total_interest"], 0)
        self.assertGreater(result["total_fees"], 0)

    def test_projection_nominal_and_real_are_separate(self):
        result = finance_cli.deterministic_projection({
            "starting_balance": 100000,
            "monthly_contribution": 0,
            "horizon_months": 12,
            "annual_return": 0.10,
            "annual_fee": 0,
            "annual_tax_drag": 0,
            "annual_inflation": 0.05,
            "annual_contribution_growth": 0,
            "contribution_timing": "end",
        })
        self.assertAlmostEqual(result["nominal_ending_balance"], 110000, places=2)
        self.assertAlmostEqual(result["today_rand_ending_balance"], 104761.90, places=2)

    def test_tax_parameter_source_is_single_json(self):
        self.assertEqual(finance_cli.TAX_2027["year_of_assessment"], 2027)
        self.assertEqual(finance_cli.TAX_2027["tfsa"]["annual_contribution_limit"], 46000)

    def test_tfsa_threshold_boundaries_and_incomplete_history(self):
        params = finance_cli.TAX_2027
        self.assertEqual(finance_cli.tfsa_limit_check({"history_complete": False}, params)["status"], "unknown")
        below = finance_cli.tfsa_limit_check({"history_complete": True, "annual_contributions": 45999, "lifetime_contributions": 100000}, params)
        exact = finance_cli.tfsa_limit_check({"history_complete": True, "annual_contributions": 46000, "lifetime_contributions": 100000}, params)
        above = finance_cli.tfsa_limit_check({"history_complete": True, "annual_contributions": 46001, "lifetime_contributions": 100000}, params)
        self.assertEqual(below["status"], "within_range")
        self.assertEqual(exact["status"], "near_limit")
        self.assertEqual(above["status"], "over_limit")
        self.assertEqual(above["potential_excess"], 1)

    def test_tfsa_complete_flag_without_totals_is_unknown(self):
        result = finance_cli.tfsa_limit_check({"history_complete": True}, finance_cli.TAX_2027)
        self.assertEqual(result["status"], "unknown")

    def test_stochastic_never_depleted_cannot_succeed_when_all_deplete(self):
        result = finance_cli.stochastic_projection({
            "starting_balance": 1000,
            "monthly_contribution": 0,
            "monthly_withdrawal": 1000,
            "horizon_months": 12,
            "annual_return_mean": 0,
            "annual_volatility": 0,
            "annual_fee": 0,
            "annual_inflation": 0,
            "trials": 1000,
            "seed": 42,
            "success_definition": "never_depleted",
            "distribution_source_ids": ["TEST-SOURCE"],
        })
        self.assertEqual(result["depletion_rate"], 1)
        self.assertEqual(result["model_success_rate"], 0)

    def test_stochastic_terminal_target_must_be_positive(self):
        with self.assertRaises(ValueError):
            finance_cli.stochastic_projection({
                "starting_balance": 1000, "monthly_contribution": 0, "monthly_withdrawal": 0,
                "horizon_months": 12, "annual_return_mean": 0, "annual_volatility": 0,
                "annual_fee": 0, "annual_inflation": 0, "trials": 1000, "seed": 42,
                "success_definition": "terminal_real_balance_at_least", "target_today_rand": 0,
                "distribution_source_ids": ["TEST-SOURCE"],
            })

    def test_score_uses_versioned_configuration(self):
        temporary_root = Path(tempfile.mkdtemp(prefix="sa-finance-score-")).resolve()
        temporary_parent = Path(tempfile.gettempdir()).resolve()
        self.assertTrue(temporary_root.is_relative_to(temporary_parent))
        try:
            config = temporary_root / "knowledge" / "playbooks" / "config"
            config.mkdir(parents=True)
            (config / "scoring.yml").write_text(json.dumps({
                "methodology_version": "TEST-2",
                "scale_per_pillar": [0, 1, 2, 3, 4],
                "pillars": {"cash_flow_resilience": 100},
                "bands": {"low": [0, 49], "high": [50, 100]},
                "confidence": {"A": [100, 100], "D": [0, 99]},
            }), encoding="utf-8")
            (temporary_root / "score.json").write_text(json.dumps({"pillars": {"cash_flow_resilience": 3}, "minimum_weight_to_score": 1}), encoding="utf-8")
            output = io.StringIO()
            with mock.patch.object(finance_cli, "ROOT", temporary_root), contextlib.redirect_stdout(output):
                finance_cli.score(argparse.Namespace(input="score.json"))
            result = json.loads(output.getvalue())
            self.assertEqual(result["methodology_version"], "TEST-2")
            self.assertEqual(result["index_rounded"], 75)
            self.assertEqual(result["health_band"], "high")
        finally:
            if temporary_root.is_relative_to(temporary_parent):
                shutil.rmtree(temporary_root)

    def test_rent_vs_buy_rejects_hidden_owner_cost_growth_default(self):
        temporary_root = Path(tempfile.mkdtemp(prefix="sa-finance-scenario-")).resolve()
        temporary_parent = Path(tempfile.gettempdir()).resolve()
        self.assertTrue(temporary_root.is_relative_to(temporary_parent))
        try:
            assumptions = {
                "horizon_years": 10, "purchase_price": 2000000, "deposit": 200000,
                "bond_rate_annual": 0.10, "bond_term_years": 20, "transfer_and_bond_costs": 100000,
                "monthly_rates_levies_insurance": 4500, "annual_maintenance_rate": 0.01,
                "annual_property_growth": 0.04, "selling_cost_rate": 0.06, "monthly_rent": 15000,
                "annual_rent_growth": 0.05, "annual_investment_return": 0.07,
            }
            (temporary_root / "scenario.json").write_text(json.dumps(assumptions), encoding="utf-8")
            with mock.patch.object(finance_cli, "ROOT", temporary_root):
                with self.assertRaisesRegex(SystemExit, "annual_owner_cost_growth"):
                    finance_cli.rent_vs_buy(argparse.Namespace(assumptions="scenario.json"))
        finally:
            if temporary_root.is_relative_to(temporary_parent):
                shutil.rmtree(temporary_root)


if __name__ == "__main__":
    unittest.main()

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import person_state
from calculators import opportunities, planning
from ingestion import snapshots


class PlanningCalculatorTests(unittest.TestCase):
    def base(self, calculation: str) -> dict:
        return {"calculation": calculation, "as_of": "2026-08-25", "assumption_set_id": "ASSUME-TEST-1", "source_ids": []}

    def test_financial_independence_is_a_range_not_a_probability(self):
        result = planning.calculate({**self.base("financial_independence"), "annual_spending_today": 240000, "withdrawal_rates": [0.03, 0.04]})
        targets = [item["capital_target_today"] for item in result["result"]["scenarios"]]
        self.assertEqual(targets, [8000000, 6000000])
        self.assertNotIn("success_probability", result["result"])
        self.assertIn("not a success probability", result["result"]["warning"])

    def test_emergency_reserve_uses_explicit_months(self):
        result = planning.calculate({**self.base("emergency_reserve"), "monthly_essential_spending": 20000, "months": [3, 6, 9]})
        self.assertEqual([item["target"] for item in result["result"]["scenarios"]], [60000, 120000, 180000])

    def test_retirement_deduction_applies_lesser_of(self):
        result = planning.calculate({
            **self.base("retirement_deduction"),
            "source_ids": ["SARS-BUDGET-2026"],
            "remuneration": 1000000,
            "taxable_income_before_retirement_deduction": 900000,
            "qualifying_current_contributions": 300000,
            "carried_forward_contributions": 0,
            "percentage_limit": 0.275,
            "monetary_cap": 430000,
        })
        self.assertEqual(result["result"]["illustrative_deduction"], 275000)
        self.assertEqual(result["result"]["unutilized_available_contributions"], 25000)

    def test_medical_credit_requires_whole_members(self):
        with self.assertRaisesRegex(ValueError, "whole numbers"):
            planning.calculate({**self.base("medical_credit"), "source_ids": ["SARS-MEDICAL"], "members": 1.5, "months": 12, "first_person_monthly": 376, "second_person_monthly": 376, "each_additional_monthly": 254})

    def test_exact_fisher_real_return(self):
        result = planning.calculate({**self.base("real_return"), "nominal_return": 0.10, "inflation": 0.05})
        self.assertAlmostEqual(result["result"]["real_return"], 0.0476190476)

    def test_placeholder_assumptions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-placeholder"):
            planning.calculate({"calculation": "real_return", "as_of": "2026-08-25", "assumption_set_id": "REPLACE-ASSUMPTION-SET", "nominal_return": 0.10, "inflation": 0.05})


class OpportunityScanTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-opportunities-")
        self.root = Path(self.temporary_directory.name)
        ledger = self.root / "records" / "ledger"
        ledger.mkdir(parents=True)
        headers = {
            "transactions.csv": "transaction_id,account_id,posted_date,amount,currency,description_original,merchant_clean,category,subcategory,essentiality,recurring,goal_id,source_file_id,confidence,user_override\n",
            "assets.csv": "asset_id,type,owner,value,valuation_date,currency\n",
            "liabilities.csv": "liability_id,type,lender,balance,rate,source_file_id\n",
            "employment-benefits.csv": "benefit_id,type,provider,employee_contribution,employer_contribution,cover_or_balance,vesting,beneficiary_status,tax_treatment_as_of,source_file_id,confidence\n",
            "wrapper-contributions.csv": "contribution_id,owner,wrapper_type,provider,contribution_date,tax_year,eligible_contribution,source_file_id\n",
            "insurance-policies.csv": "policy_id,type,provider,insured_person,premium,cover,escalation,waiting_period,expiry,beneficiaries_confirmed,major_exclusions,last_reviewed,source_file_id,confidence\n",
            "properties.csv": "property_id,type,owner,purpose,address_masked,value,valuation_date,bond_liability_id,rent,levies,rates,insurance,maintenance_reserve,occupancy,source_file_id,confidence\n",
        }
        for name, header in headers.items():
            (ledger / name).write_text(header, encoding="utf-8")
        person_state.initialize_state(self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_employment_evidence_surfaces_benefit_question(self):
        person_state.update_profile(self.root, {"employment": {"status": "employed", "employer": None, "evidence_ids": []}})
        result = opportunities.scan(self.root)
        identifiers = {item["opportunity_id"] for item in result["opportunities"]}
        self.assertIn("OPP-EMPLOYER-BENEFITS", identifiers)
        self.assertIn("OPP-EVIDENCE-BASE", identifiers)

    def test_active_goal_without_plan_is_challenged(self):
        person_state.set_goals(self.root, [{"goal_id": "GOAL-1", "title": "Financial independence", "priority": 1, "status": "active"}])
        result = opportunities.scan(self.root)
        identifiers = {item["opportunity_id"] for item in result["opportunities"]}
        self.assertIn("OPP-UNFUNDED-GOALS", identifiers)
        self.assertIn("OPP-WRAPPER-HISTORY", identifiers)

    def test_scan_is_prompts_not_prescriptions(self):
        result = opportunities.scan(self.root)
        self.assertIn("not recommendations", result["warning"])
        self.assertEqual(len(result["challenge_sequence"]), 4)


if __name__ == "__main__":
    unittest.main()

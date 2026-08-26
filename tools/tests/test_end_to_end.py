import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import person_state
import reporting
import workspace_init
from ingestion import documents, snapshots
from retrieval import evidence


class AdviserEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-e2e-")
        self.root = Path(self.temporary_directory.name)
        workspace_init.initialize_workspace(self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_uploaded_evidence_flows_into_retrieval_snapshot_plan_and_report(self):
        contract = (
            "Employment Agreement\n"
            "Employer contribution: 7.5% of pensionable salary to the retirement fund.\n"
            "Medical aid subsidy and group life cover are included."
        ).encode()
        bank = (
            "date,account_id,description,amount,balance,currency\n"
            "2026-08-01,ACC-1,Salary,10000,10000,ZAR\n"
            "2026-08-02,ACC-1,Rent,-4000,6000,ZAR\n"
        ).encode()
        (self.root / "records" / "inbox" / "employment-contract.txt").write_bytes(contract)
        (self.root / "records" / "inbox" / "bank.csv").write_bytes(bank)
        hashes = {hashlib.sha256(contract).hexdigest(), hashlib.sha256(bank).hexdigest()}

        ingestion = documents.ingest(self.root, period="2026-08")
        archived_hashes = {hashlib.sha256(path.read_bytes()).hexdigest() for path in (self.root / "records" / "originals").rglob("*") if path.is_file()}
        self.assertEqual(hashes, archived_hashes)
        self.assertEqual(ingestion["promoted_transactions"], 2)

        found = evidence.search(self.root, "employee retirement and medical benefits", max_chars=250)
        self.assertEqual(found["matches"][0]["document_type"], "employment_contract")
        self.assertLessEqual(sum(len(text) for text in found["matches"][0]["excerpts"]), 250)

        person_state.update_profile(self.root, {"display_name": "Template Person", "mission": "Build flexibility without making life revolve around money.", "employment": {"status": "employed", "employer": "Example Employer", "evidence_ids": []}})
        person_state.set_goals(self.root, [{"goal_id": "GOAL-1", "title": "Flexible reserve", "priority": 1, "status": "active", "target_amount_today": 120000, "target_date": "2027-08-31"}])
        approved = person_state.approve_plan(self.root, {
            "summary": "Protect essentials and build the flexible reserve.",
            "goal_ids": ["GOAL-1"],
            "budget_lines": [{"category": "housing", "subcategory": "rent", "monthly_amount": 4000, "essentiality": "essential", "protected_spending": False}],
            "monthly_allocations": [{"goal_id": "GOAL-1", "monthly_amount": 2000, "priority": 1}],
            "review_triggers": ["income changes", "employee benefits confirmed"],
        })
        self.assertEqual(approved["version"], 1)

        snapshot = snapshots.create_snapshot(self.root, "2026-08-25", "2026-08")
        self.assertEqual(snapshot["metrics"]["income"], 10000)
        self.assertEqual(snapshot["metrics"]["outflow_excluding_transfers"], 4000)
        self.assertEqual(snapshot["metrics"]["cash_after_goal_saving"], 6000)

        report = reporting.generate(self.root, "2026-08-25", "2026-08", snapshot["path"])
        content = (self.root / report["current"]).read_text(encoding="utf-8")
        self.assertIn("Build flexibility without making life revolve around money.", content)
        self.assertIn("Approved plan: version 1", content)
        self.assertIn("Employment Benefits", content)
        self.assertIn(found["matches"][0]["source_file_id"], content)
        self.assertIn(snapshot["snapshot_id"], content)


if __name__ == "__main__":
    unittest.main()

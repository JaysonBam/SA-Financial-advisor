import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import person_state
import reporting


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-report-")
        self.root = Path(self.temporary_directory.name)
        ledger = self.root / "records" / "ledger"
        ledger.mkdir(parents=True)
        headers = {
            "transactions.csv": ["transaction_id", "account_id", "posted_date", "amount", "currency", "description_original", "merchant_clean", "category", "subcategory", "essentiality", "recurring", "goal_id", "source_file_id", "confidence", "user_override"],
            "assets.csv": ["asset_id", "type", "owner", "value", "valuation_date", "currency"],
            "liabilities.csv": ["liability_id", "type", "lender", "balance", "rate"],
        }
        for name, fields in headers.items():
            with (ledger / name).open("w", newline="", encoding="utf-8") as stream:
                csv.writer(stream).writerow(fields)
        (self.root / "records" / "snapshots").mkdir()
        person_state.initialize_state(self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_blank_report_keeps_missing_values_unknown(self):
        result = reporting.generate(self.root, "2026-08-25", "2026-08")
        content = (self.root / result["current"]).read_text(encoding="utf-8")
        self.assertIn("**as_of:** 2026-08-25", content)
        self.assertIn("Unknown", content)
        self.assertNotIn("| Known net worth | R0.00 |", content)
        self.assertIn(result["snapshot_id"], content)

    def test_historic_report_is_idempotent(self):
        first = reporting.generate(self.root, "2026-08-25", "2026-08")
        before = (self.root / first["history"]).read_bytes()
        second = reporting.generate(self.root, "2026-08-25", "2026-08")
        self.assertEqual(first["history"], second["history"])
        self.assertEqual(before, (self.root / second["history"]).read_bytes())


if __name__ == "__main__":
    unittest.main()

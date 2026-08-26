import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import person_state
from ingestion import documents, snapshots
from retrieval import evidence


TRANSACTION_HEADER = "transaction_id,account_id,posted_date,amount,currency,description_original,merchant_clean,category,subcategory,essentiality,recurring,goal_id,source_file_id,confidence,user_override\n"


class DocumentPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-documents-")
        self.root = Path(self.temporary_directory.name)
        (self.root / "records" / "inbox").mkdir(parents=True)
        (self.root / "records" / "originals").mkdir(parents=True)
        ledger = self.root / "records" / "ledger"
        ledger.mkdir(parents=True)
        (ledger / "transactions.csv").write_text(TRANSACTION_HEADER, encoding="utf-8")
        for name, header in {
            "assets.csv": "asset_id,type,owner,value,valuation_date,currency\n",
            "liabilities.csv": "liability_id,type,lender,balance,rate\n",
        }.items():
            (ledger / name).write_text(header, encoding="utf-8")
        person_state.initialize_state(self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_inbox_file_is_archived_byte_for_byte_and_extracted(self):
        original = self.root / "records" / "inbox" / "employment-contract.txt"
        content = b"Employment Agreement\nEmployer contribution: 7.5% pension fund\nGroup life cover included."
        original.write_bytes(content)
        before = hashlib.sha256(content).hexdigest()
        result = documents.ingest(self.root, period="2026-08")
        archived = next((self.root / "records" / "originals" / "2026-08").glob("*.txt"))
        self.assertFalse(original.exists())
        self.assertEqual(hashlib.sha256(archived.read_bytes()).hexdigest(), before)
        self.assertEqual(result["archived"], 1)
        self.assertEqual(result["processed"], 1)

    def test_second_ingestion_is_incremental(self):
        path = self.root / "records" / "originals" / "2026-08" / "contract.txt"
        path.parent.mkdir(parents=True)
        path.write_text("Employment contract and medical aid subsidy", encoding="utf-8")
        first = documents.ingest(self.root, "records/originals")
        second = documents.ingest(self.root, "records/originals")
        self.assertEqual(first["processed"], 1)
        self.assertEqual(second["processed"], 0)
        self.assertEqual(second["unchanged"], 1)

    def test_benefit_search_finds_contract_without_returning_full_document(self):
        path = self.root / "records" / "originals" / "employment-contract.txt"
        path.write_text("Employment Agreement\nEmployer contribution: 7.5% pension fund.\n" + "irrelevant " * 500, encoding="utf-8")
        documents.ingest(self.root, "records/originals")
        result = evidence.search(self.root, "What employee benefits do I have?", limit=3, max_chars=180)
        self.assertEqual(len(result["matches"]), 1)
        match = result["matches"][0]
        self.assertEqual(match["document_type"], "employment_contract")
        self.assertTrue(match["benefit_candidates"])
        self.assertLessEqual(sum(len(item) for item in match["excerpts"]), 180)
        self.assertNotIn("irrelevant irrelevant irrelevant irrelevant irrelevant irrelevant", json.dumps(result))

    def test_ambiguous_csv_is_not_promoted(self):
        path = self.root / "records" / "originals" / "bank.csv"
        path.write_text("date,description,amount\n2026-08-01,Salary,10000\n", encoding="utf-8")
        result = documents.ingest(self.root, "records/originals")
        with (self.root / "records" / "ledger" / "transactions.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(result["promoted_transactions"], 0)
        self.assertEqual(rows, [])
        self.assertIn("account reference", result["warnings"][0]["issue"])

    def test_explicit_signed_csv_promotes_once_and_reconciles(self):
        path = self.root / "records" / "originals" / "bank-transactions-2026-08.csv"
        path.write_text("date,account_id,description,amount,balance,currency\n2026-08-01,ACC-1,Salary,10000,10000,ZAR\n2026-08-02,ACC-1,Rent,-4000,6000,ZAR\n", encoding="utf-8")
        first = documents.ingest(self.root, "records/originals")
        second = documents.ingest(self.root, "records/originals")
        with (self.root / "records" / "ledger" / "transactions.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(first["promoted_transactions"], 2)
        self.assertEqual(second["promoted_transactions"], 0)
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(float(row["amount"]) for row in rows), 6000)

    def test_unreconciled_csv_is_saved_as_candidates_not_promoted(self):
        path = self.root / "records" / "originals" / "bank-export.csv"
        path.write_text("date,account_id,description,amount\n2026-08-01,ACC-1,Salary,10000\n", encoding="utf-8")
        result = documents.ingest(self.root, "records/originals")
        with (self.root / "records" / "document-index.csv").open(newline="", encoding="utf-8") as stream:
            source_id = next(csv.DictReader(stream))["source_file_id"]
        self.assertEqual(result["promoted_transactions"], 0)
        self.assertTrue((self.root / "records" / "extracted" / f"{source_id}.normalized-transactions.csv").exists())
        self.assertIn("opening/closing", result["warnings"][0]["issue"])

    def test_unsupported_file_is_indexed_for_review(self):
        path = self.root / "records" / "originals" / "scan.bin"
        path.write_bytes(b"not extractable")
        result = documents.ingest(self.root, "records/originals")
        self.assertEqual(result["processed"], 0)
        self.assertEqual(len(result["warnings"]), 1)
        with (self.root / "records" / "document-index.csv").open(newline="", encoding="utf-8") as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["extraction_status"], "needs_review")

    def test_snapshot_is_reused_when_inputs_do_not_change(self):
        first = snapshots.create_snapshot(self.root, "2026-08-25", "2026-08")
        second = snapshots.create_snapshot(self.root, "2026-08-25", "2026-08")
        self.assertEqual(first["snapshot_id"], second["snapshot_id"])
        self.assertTrue((self.root / first["path"]).exists())
        self.assertIsNone(first["metrics"]["income"])


if __name__ == "__main__":
    unittest.main()

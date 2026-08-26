import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import person_state


class PersonStateTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-person-")
        self.root = Path(self.temporary_directory.name)
        person_state.initialize_state(self.root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_initialization_does_not_replace_existing_profile(self):
        person_state.update_profile(self.root, {"display_name": "Example person", "mission": "Live well"})
        result = person_state.initialize_state(self.root)
        self.assertEqual(result["created"], [])
        self.assertEqual(person_state.read_state(self.root, "profile")["display_name"], "Example person")

    def test_goals_change_without_replacing_personal_profile(self):
        person_state.update_profile(self.root, {"display_name": "Example person"})
        person_state.set_goals(self.root, [{"goal_id": "GOAL-1", "title": "Build flexibility", "priority": 1, "status": "active"}])
        self.assertEqual(person_state.read_state(self.root, "profile")["display_name"], "Example person")
        self.assertEqual(person_state.read_state(self.root, "goals")["goals"][0]["title"], "Build flexibility")

    def test_approved_plan_is_versioned_and_mirrored_into_ledger(self):
        person_state.set_goals(self.root, [{"goal_id": "GOAL-1", "title": "Build flexibility", "priority": 1, "status": "active"}])
        first = person_state.approve_plan(self.root, {"summary": "First plan", "goal_ids": ["GOAL-1"], "budget_lines": [{"category": "housing", "monthly_amount": 8000}]})
        second = person_state.approve_plan(self.root, {"summary": "Revised plan", "goal_ids": ["GOAL-1"], "budget_lines": [{"category": "housing", "monthly_amount": 7500}]})
        with (self.root / "records" / "ledger" / "budget-lines.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        self.assertEqual(rows[0]["monthly_amount"], "7500")
        self.assertEqual(person_state.read_state(self.root, "decisions")["decisions"][-1]["kind"], "plan_approved")

    def test_goal_mirror_contains_schema_required_status(self):
        person_state.set_goals(self.root, [{"goal_id": "GOAL-1", "title": "Build flexibility", "priority": 1, "status": "active"}])
        with (self.root / "records" / "ledger" / "goals.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[0]["status"], "active")

    def test_plan_rejects_unknown_goal_without_overwriting_previous_plan(self):
        with self.assertRaisesRegex(ValueError, "unknown goals"):
            person_state.approve_plan(self.root, {"goal_ids": ["MISSING"]})
        self.assertEqual(person_state.read_state(self.root, "plan")["status"], "not_set")

    def test_brief_tracks_document_types_without_loading_document_content(self):
        index = self.root / "records" / "document-index.csv"
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text("source_file_id,document_type,relative_path\nDOC-1,employment_contract,records/originals/contract.pdf\n", encoding="utf-8")
        brief = person_state.refresh_brief(self.root)
        self.assertEqual(brief["document_count"], 1)
        self.assertEqual(brief["known_document_types"], ["employment_contract"])
        self.assertNotIn("contract.pdf", str(brief))


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import council_admin
from retrieval import council


class CouncilAdministrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-council-")
        self.root = Path(self.temporary_directory.name)
        path = self.root / "knowledge" / "council" / "council.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"schema_version": "1.0", "defaults": {"languages": ["en"], "max_new_videos": 2}, "members": []}), encoding="utf-8")
        council_admin.add_member(self.root, "Example Educator", "@example", "example")

    def tearDown(self):
        self.temporary_directory.cleanup()

    @staticmethod
    def note():
        return {
            "overview": "An attributed overview of the educator's argument.",
            "summary": "The speaker compares two choices and explains the trade-off.",
            "detailed_takeaways": ["The speaker prefers the lower-cost route under stated assumptions."],
            "research_cautions": ["This is an opinion; fees and rules require current primary verification."],
        }

    def test_codex_update_stages_bounded_work_then_finalize_builds_indexes(self):
        discover = lambda member, limit: [{"video_id": "abcDEF12345", "title": "Property or investing", "video_url": "https://www.youtube.com/watch?v=abcDEF12345", "channel": member["name"], "published": "2026-08-20", "duration": 600}]
        transcript = lambda video_id, languages: {"language": "en", "is_generated": False, "text": "Speaker transcript for comparison."}
        result = council_admin.update_member(self.root, "example", "codex", discover=discover, transcript_fetcher=transcript)
        self.assertEqual(result["new_candidates"], 1)
        pending = self.root / result["pending_files"][0]
        note = pending.with_name("abcDEF12345.note.json")
        note.write_text(json.dumps(self.note()), encoding="utf-8")
        final = council_admin.finalize_note(self.root, pending, note)
        self.assertEqual(final["library_video_count"], 1)
        found = council.search(self.root, "property investing", "overview", 3, 300)
        self.assertEqual(found["matches"][0]["video_id"], "abcDEF12345")
        self.assertLessEqual(len(found["matches"][0]["overview"]), 300)

    def test_api_update_uses_injected_generator_and_writes_json_directly(self):
        discover = lambda member, limit: [{"video_id": "xyzXYZ67890", "title": "Debt choices", "video_url": "https://www.youtube.com/watch?v=xyzXYZ67890", "channel": member["name"], "published": "2026-08-21", "duration": 300}]
        transcript = lambda video_id, languages: {"language": "en", "is_generated": True, "text": "Debt transcript."}
        generated = lambda metadata, body, model, key: self.note()
        result = council_admin.update_member(self.root, "example", "api", model="test-model", discover=discover, transcript_fetcher=transcript, note_generator=generated)
        self.assertEqual(result["completed_video_ids"], ["xyzXYZ67890"])
        self.assertEqual(council_admin.pending_items(self.root)["count"], 0)

    def test_remove_disables_without_deleting_local_archive(self):
        marker = self.root / "knowledge" / "council" / "example" / "keep.txt"
        marker.parent.mkdir(parents=True)
        marker.write_text("local archive", encoding="utf-8")
        result = council_admin.set_enabled(self.root, "example", False)
        self.assertFalse(result["enabled"])
        self.assertTrue(marker.exists())
        self.assertEqual(council_admin.list_members(self.root)["enabled_count"], 0)

    def test_update_all_attempts_each_enabled_member(self):
        council_admin.add_member(self.root, "Second Educator", "@second", "second")
        original = council_admin.update_member
        calls = []
        def fake_update(root, member_id, mode, max_new, model):
            calls.append(member_id)
            return {"member_id": member_id, "mode": mode, "failed": []}
        council_admin.update_member = fake_update
        try:
            result = council_admin.update_all(self.root, "codex", 1)
        finally:
            council_admin.update_member = original
        self.assertEqual(result["members_attempted"], 2)
        self.assertEqual(calls, ["example", "second"])
        self.assertFalse(result["paid_batch"])

    def test_empty_archive_search_is_a_normal_state(self):
        council_admin.rebuild_indexes(self.root)
        result = council.search(self.root, "retirement", "discover")
        self.assertEqual(result["matches"], [])
        self.assertIn("no local notes", result["message"])

    def test_zero_update_limit_is_rejected_instead_of_becoming_the_default(self):
        with self.assertRaisesRegex(ValueError, "between 1 and 100"):
            council_admin.update_member(self.root, "example", "codex", max_new=0)

    def test_public_archive_audit_removes_legacy_transcript_references(self):
        path = self.root / "knowledge" / "council" / "example" / "json" / "videos" / "legacy.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"metadata": {"video_id": "legacy12345", "note_markdown": "old.md"}, "overview": {"text": "Public paraphrase"}, "transcript": "must not ship"}), encoding="utf-8")
        before = council_admin.audit_public_archive(self.root)
        self.assertFalse(before["public_archive_safe"])
        repaired = council_admin.audit_public_archive(self.root, repair=True)
        self.assertTrue(repaired["public_archive_safe"])
        canonical = path.with_name("legacy12345.json")
        self.assertFalse(path.exists())
        self.assertTrue(canonical.exists())
        payload = json.loads(canonical.read_text(encoding="utf-8"))
        self.assertNotIn("transcript", payload)
        self.assertNotIn("note_markdown", payload["metadata"])


if __name__ == "__main__":
    unittest.main()

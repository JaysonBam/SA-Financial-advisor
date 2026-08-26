import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieval import council, rules
import council_admin


ROOT = Path(__file__).resolve().parents[2]


class KnowledgeRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory(prefix="sa-finance-knowledge-council-")
        self.council_root = Path(self.temporary_directory.name)
        council_root = self.council_root / "knowledge" / "council"
        members = []
        for number, name in enumerate(("Alpha", "Beta", "Gamma", "Delta"), 1):
            member_id = name.lower()
            members.append({"member_id": member_id, "name": name, "folder": member_id, "channel_ref": f"@{member_id}", "enabled": True})
            metadata = {"channel": name, "title": f"Property investing choice {number}", "video_id": f"videoID{number:05d}", "video_url": f"https://www.youtube.com/watch?v=videoID{number:05d}", "published": "2026-08-20", "caption_status": "transcript_retrieved", "full_context_json": f"{member_id}/json/context/note.json"}
            video = council_root / member_id / "json" / "videos" / "note.json"
            context = council_root / member_id / "json" / "context" / "note.json"
            video.parent.mkdir(parents=True)
            context.parent.mkdir(parents=True)
            video.write_text(json.dumps({"schema_version": "1.1", "metadata": metadata, "overview": {"text": "A concise property and investment comparison."}}), encoding="utf-8")
            context.write_text(json.dumps({"schema_version": "1.1", "metadata": metadata, "overview": {"text": "Overview."}, "summary": {"paragraphs": ["Property costs, rental yield, liquidity and investment risk are compared."]}, "detailed_takeaways": {"paragraphs": ["The speaker favours evidence-led comparison."]}, "research_cautions": {"paragraphs": ["Verify rules with primary evidence."]}}), encoding="utf-8")
        council_root.mkdir(parents=True, exist_ok=True)
        (council_root / "council.json").write_text(json.dumps({"schema_version": "1.0", "defaults": {}, "members": members}), encoding="utf-8")
        council_admin.rebuild_indexes(self.council_root)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_active_tax_year_is_resolved_from_effective_dates(self):
        self.assertEqual(rules.active_tax_year(ROOT, "2026-08-25"), 2027)

    def test_donation_search_separates_tax_exemption_from_deduction(self):
        result = rules.search(ROOT, "donations tax versus section 18A tax deduction", "2026-08-25", 2027)
        by_id = {item["rule_id"]: item for item in result["matches"]}
        self.assertEqual(by_id["ZA-DONATIONS-TAX-2027"]["values"]["individual_annual_exemption"], 150000)
        self.assertEqual(by_id["ZA-S18A-DEDUCTION-2027"]["values"]["maximum_percentage_of_taxable_income"], 0.10)
        self.assertNotEqual(by_id["ZA-DONATIONS-TAX-2027"]["source_ids"], by_id["ZA-S18A-DEDUCTION-2027"]["source_ids"])
        self.assertTrue(all(item["status_as_of"] == "active" for item in result["matches"]))
        self.assertTrue(all(item["topic"] == "donations" for item in result["matches"]))

    def test_regulation_28_search_returns_dated_primary_sources(self):
        result = rules.search(ROOT, "regulation 28 equity and foreign exposure", "2026-08-25")
        by_id = {item["rule_id"]: item for item in result["matches"]}
        self.assertEqual(by_id["ZA-REG28-EQUITY"]["maximum"], 0.75)
        self.assertEqual(by_id["ZA-REG28-FOREIGN"]["maximum"], 0.45)
        self.assertTrue(by_id["ZA-REG28-FOREIGN"]["sources"][0]["url"].startswith("https://www.fsca.co.za/"))

    def test_every_threshold_source_id_exists(self):
        with (ROOT / "knowledge" / "rules" / "source-register.csv").open(newline="", encoding="utf-8-sig") as stream:
            known = {row["source_id"] for row in csv.DictReader(stream)}
        with (ROOT / "knowledge" / "rules" / "threshold-register.csv").open(newline="", encoding="utf-8-sig") as stream:
            missing = {source for row in csv.DictReader(stream) for source in row["source_ids"].split("|") if source and source not in known}
        self.assertEqual(missing, set())

    def test_lightweight_council_index_has_no_overviews(self):
        index = council.build_search_index(self.council_root)
        self.assertEqual(index["source_video_count"], 4)
        self.assertNotIn("overview", index["entries"][0])
        self.assertLess((self.council_root / "knowledge" / "council" / "search-index.json").stat().st_size, (self.council_root / "knowledge" / "council" / "library-index.json").stat().st_size)

    def test_council_discovery_is_diverse_and_metadata_only(self):
        result = council.search(self.council_root, "buy property or keep investing", "discover", limit=8)
        self.assertGreaterEqual(len(result["contributors_represented"]), 4)
        self.assertTrue(result["matches"])
        self.assertTrue(all("overview" not in item for item in result["matches"]))

    def test_overview_and_full_context_are_bounded(self):
        overview = council.search(self.council_root, "buy property or keep investing", "overview", limit=3, max_chars=300)
        self.assertTrue(all(len(item["overview"]) <= 300 for item in overview["matches"]))
        selected = overview["matches"][0]
        context = council.inspect(self.council_root, selected["video_id"], "property costs risk rental yield", max_chars=900)
        self.assertEqual(context["evidence_class"], "human_viewpoint")
        self.assertLessEqual(sum(len(item["excerpt"]) for item in context["selected_context"]), 900)
        self.assertIn("primary evidence", context["verification_required"])

    def test_relative_publication_age_retains_precision(self):
        normalized = council.normalize_published("5 years ago", "2026-08-25T15:49:07+02:00")
        self.assertEqual(normalized["published_normalized"], "2021")
        self.assertEqual(normalized["published_precision"], "year_approximation")


if __name__ == "__main__":
    unittest.main()

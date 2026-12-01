from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from evaluation.run import evaluate, metric
from tracker.__main__ import load, read_roster
from tracker.core import apply_reviews, candidates, digest, render_digest, unique_index
from tracker.feeds import feed_articles, fetch_feeds
from tracker.model import EventModel, tokens
from tracker.role_watch import role_flags


class TrackerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = load("data/roster.json")
        cls.articles = load("data/articles.json")
        cls.model = EventModel(load("data/training.json"))
        cls.settings = load("config/demo.json")

    def run_fixture(self, method="context", **overrides):
        settings = {**self.settings, **overrides}
        return candidates(self.roster, self.articles, self.model, settings, method)

    def test_arabic_normalization(self):
        self.assertEqual(tokens("أَطْلَس لِلمِيَاه"), tokens("اطلس للمياه"))
        self.assertEqual(self.model.predict("تفوز بجائزة الابتكار في الحفل")[0], "award")

    def test_boundaries_and_out_of_window(self):
        self.assertEqual(tokens("Mariam Al-Nouri"), tokens("mariam al nouri"))
        rows = unique_index(self.run_fixture(), "pair_id")
        self.assertNotIn("p5:a19", {row["pair_id"] for row in rows.values()
                                   if row["status"] == "accepted"})
        self.assertNotIn("p7:a31", rows)
        self.assertEqual(rows["p8:a25"]["status"], "accepted")
        self.assertTrue(rows["p8:a25"]["identity_evidence"]["initial_variant"])
        self.assertEqual(rows["p1:a03"]["identity"], "accepted")

    def test_name_only_accepts_an_unrelated_namesake(self):
        rows = unique_index(self.run_fixture("name-only"), "pair_id")
        self.assertEqual(rows["p1:a04"]["status"], "accepted")
        rows = unique_index(self.run_fixture(), "pair_id")
        self.assertEqual(rows["p1:a04"]["status"], "review")

    def test_sponsor_is_not_affiliation_evidence(self):
        rows = unique_index(self.run_fixture(), "pair_id")
        sponsor = rows["p6:a22"]
        self.assertEqual(sponsor["status"], "review")
        self.assertEqual(sponsor["identity_evidence"]["sponsor_only_mentions"], ["Aster Logistics"])

    def test_role_watch_requires_approved_source_and_exact_role(self):
        fixture = load("evaluation/challenge.json")
        records = [row["article"] for row in fixture if row["article"]["id"] in
                   {"h07", "h08", "h09", "h10"}]
        roster = [{**person, "role_watch_domains": ["press.bluedune.example"]}
                  if person["id"] == "p2" else person for person in self.roster]
        flags = role_flags(roster, records, self.settings)
        self.assertEqual([(flag["person_id"], flag["article_id"], flag["status"]) for flag in flags],
                         [("p2", "h07", "review")])

    def test_classifier_accept_reject_and_uncertainty(self):
        rows = unique_index(self.run_fixture(), "pair_id")
        self.assertEqual(rows["p1:a05"]["status"], "rejected")
        self.assertEqual(rows["p2:a06"]["category"], "ai_adoption")
        high_cutoff = unique_index(self.run_fixture(event_threshold=1.0), "pair_id")
        self.assertEqual(high_cutoff["p2:a06"]["status"], "review")

    def test_duplicate_retains_audit_pair_and_original(self):
        rows = self.run_fixture()
        kept = digest(rows, 7)
        by_pair = unique_index(rows, "pair_id")
        self.assertEqual(by_pair["p1:a02"]["duplicate_of"], "p1:a01")
        self.assertIn("p1:a01", {row["pair_id"] for row in kept})
        self.assertNotIn("p1:a02", {row["pair_id"] for row in kept})

    def test_human_override_preserves_automatic_decision(self):
        rows = self.run_fixture()
        apply_reviews(rows, load("config/reviews.example.json"))
        decided = unique_index(rows, "pair_id")["p2:a09"]
        self.assertEqual(decided["automatic_status"], "review")
        self.assertEqual(decided["status"], "accepted")
        self.assertIn("review_note", decided)

    def test_review_cannot_override_an_unqueued_pair(self):
        with self.assertRaisesRegex(ValueError, "queued"):
            apply_reviews(self.run_fixture(), [{"pair_id": "p1:a01", "status": "rejected",
                                                "note": "example"}])

    def test_csv_roster_accepts_spreadsheet_export(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "roster.csv"
            path.write_text("id,name,aliases,organizations,roles\np3,Lina,لينا|L. Mansour,Harbor Health,\n",
                            encoding="utf-8")
            self.assertEqual(read_roster(path)[0]["aliases"], ["لينا", "L. Mansour"])
            self.assertEqual(read_roster(path)[0]["roles"], [])

    def test_digest_escapes_excerpts_and_links_sources(self):
        rows = digest(self.run_fixture(), 7)
        rows[0]["excerpt"] = '<script>alert("x")</script>'
        result = render_digest(rows, self.settings, [])
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)
        self.assertIn('href="https://example.org/sample/', result)

    def test_evaluation_reproduces_recorded_result(self):
        rows = self.run_fixture()
        labels = unique_index(load("evaluation/labels.json"), "pair_id")
        actual = evaluate(rows, digest(rows, 7), labels)
        self.assertEqual(actual, load("evaluation/results.json")["methods"]["context"])
        self.assertIsNone(metric(0, 0)["rate"])

    def test_cli_emits_all_deliverables(self):
        with TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, "-m", "tracker", "--output", folder],
                                    capture_output=True, text=True, check=True)
            self.assertIn("15 digest events", result.stdout)
            self.assertEqual({p.name for p in Path(folder).iterdir()},
                             {"audit.json", "queue.json", "source_errors.json",
                              "events.json", "digest.html", "role_flags.json"})
            self.assertEqual(len(json.loads((Path(folder) / "queue.json").read_text(encoding="utf-8"))), 7)


class FeedTests(unittest.TestCase):
    def test_rss_and_invalid_entry(self):
        payload = b"""<rss><channel>
          <item><title>First</title><link>https://example.org/a</link>
          <pubDate>Mon, 09 Nov 2026 09:00:00 +0400</pubDate>
          <description>&lt;b&gt;Excerpt&lt;/b&gt;</description></item>
          <item><title>Bad</title><link>https://example.org/b</link></item>
        </channel></rss>"""
        rows, errors = feed_articles(payload, "RSS test")
        self.assertEqual(rows[0]["date"], "2026-11-09")
        self.assertEqual(rows[0]["excerpt"], "Excerpt")
        self.assertEqual(errors[0]["entry"], 2)

    def test_atom_normalizes_timezone(self):
        payload = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>First</title><link href="https://example.org/a"/>
          <updated>2026-11-09T01:00:00+04:00</updated></entry></feed>"""
        rows, errors = feed_articles(payload, "Atom test")
        self.assertEqual(rows[0]["date"], "2026-11-08")
        self.assertEqual(errors, [])

    def test_feed_timeout_does_not_discard_good_source(self):
        def fake(url, timeout):
            self.assertEqual(timeout, 10)
            if url.endswith("slow"):
                raise TimeoutError("request timed out")
            return BytesIO(b"""<rss><channel><item><title>First</title>
                <link>https://example.org/article</link><pubDate>2026-11-09</pubDate>
                </item></channel></rss>""")
        rows, errors = fetch_feeds([
            {"name": "slow", "url": "https://example.org/slow"},
            {"name": "good", "url": "https://example.org/good"},
        ], opener=fake)
        self.assertEqual(len(rows), 1)
        self.assertEqual(errors, [{"source": "slow", "error": "request timed out"}])

    def test_invalid_feed_document_is_logged(self):
        rows, errors = fetch_feeds([{"name": "sample", "url": "https://example.org/test"}],
                                  opener=lambda *a, **k: BytesIO(b"<rss>"))
        self.assertEqual(rows, [])
        self.assertEqual(errors[0]["source"], "sample")

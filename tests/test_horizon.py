from io import BytesIO
import json
import unittest

from tracker.horizon import HorizonClient, MODEL, annotate_queue


def response(category, quote):
    choice = {"message": {"content": json.dumps({"category": category, "quote": quote})}}
    return BytesIO(json.dumps({"choices": [choice]}).encode())


class HorizonTests(unittest.TestCase):
    settings = {"endpoint": "http://127.0.0.1:8000/v1/chat/completions"}

    def test_sends_only_article_text_and_validates_arabic_evidence(self):
        title = "مريم النوري تفوز بالجائزة"
        excerpt = "حصلت على جائزة"
        def fake(request, timeout):
            payload = json.loads(request.data)
            self.assertEqual(payload["model"], MODEL)
            self.assertEqual(json.loads(payload["messages"][1]["content"]),
                             {"headline": title, "excerpt": excerpt})
            self.assertEqual(timeout, 45)
            return response("award", excerpt)

        result = HorizonClient(self.settings, fake).advise(title, excerpt)
        self.assertEqual(result, {"model": MODEL, "category": "award", "quote": excerpt})

    def test_rejects_invented_evidence(self):
        client = HorizonClient(self.settings, lambda *a, **kw: response("award", "invented"))
        self.assertIn("error", client.advise("headline", "excerpt"))

    def test_annotates_review_without_changing_decisions_or_repeating_requests(self):
        def unavailable(*args, **kwargs):
            calls.append(1)
            raise TimeoutError

        calls = []
        client = HorizonClient(self.settings, unavailable)
        article = {"title": "Headline", "excerpt": "Excerpt", "id": "a1"}
        rows = [
            {**article, "status": "review", "pair_id": "p1:a1"},
            {**article, "status": "review", "pair_id": "p2:a1"},
            {**article, "status": "accepted", "pair_id": "p3:a1"},
        ]
        self.assertEqual(annotate_queue(rows, client), {"a1": "Connection failed or timed out"})
        self.assertEqual(calls, [1])
        self.assertEqual([row["status"] for row in rows], ["review", "review", "accepted"])
        self.assertNotIn("k2_horizon", rows[2])

    def test_rejects_unencrypted_remote_endpoint(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            HorizonClient({"endpoint": "http://example.org/v1/chat/completions"})

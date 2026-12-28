"""Offline tests. No API keys or internet required."""
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from io import BytesIO
import json
import os
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import sources


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"TAVILY_API_KEY": ""}))
        self.net = Mock()
        self.enterContext(patch("sources.build_opener", return_value=self.net))
        self.pause = self.enterContext(patch("sources.time.sleep"))

    def respond(self, payload):
        self.net.open.return_value = BytesIO(json.dumps(payload).encode())

    def test_url_filter(self):
        for url in ("https://example.com", "https://docs.example.net:443/path?q=test",
                    "https://例え.jp/事例", "https://news.ycombinator.com/item?id=42"):
            self.assertTrue(sources.safe_url(url), url)
        for url in (None, "", "javascript:alert(1)", "https:foo", "http://example.com",
                    "https://admin@site.net/", "https://valid.example.com:bad",
                    "https://10.0.0.1/", "https://169.254.169.254/", "https://[::1]/",
                    "https://localhost", "https://localhost.", "https://host.local",
                    "https://127.1", "https://0x7f000001/", "https://127.0.0.1./",
                    "https://[::ffff:127.0.0.1]/", "https://localhost%2f.example.com",
                    "https://google.com\\@localhost/", "https://example.com\n/evil",
                    "https://example.com/\"><script>", "https://[a"):
            self.assertFalse(sources.safe_url(url), url)

    def test_hn_actual_multiterm_body_thread_link_and_age(self):
        now = int(time.time())
        row = {"story_title": "Firmware battery", "story_url": "https://elsewhere.org",
               "objectID": "42", "story_id": 1, "created_at_i": now,
               "comment_text": "Firmware <b>battery</b><p>can&#x27;t charge."}
        self.respond({"hits": [
            row,
            dict(row, objectID="43", comment_text="Firmware has a slow ramp to charge the battery."),
            dict(row, objectID="44", story_id=2, comment_text="Only firmware"),
            dict(row, objectID="45", story_id=3, created_at_i=now - 86400 * 49),
            {"objectID": "46", "created_at_i": now, "title": "Share", "story_text": "Battery &amp; firmware"},
            dict(row, objectID="x?b=evil", story_id=4)]})
        result = sources.search("firmware battery")
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["text"], "Firmware battery can't charge.")
        self.assertEqual(result[0]["url"], "https://news.ycombinator.com/item?id=42")
        self.assertEqual(result[0]["origin"], "HN comment")
        self.assertEqual(result[1]["origin"], "HN post")
        req = self.net.open.call_args.args[0]
        self.assertEqual(req.host, "hn.algolia.com")
        self.assertIn("numericFilters", parse_qs(urlsplit(req.full_url).query))
        self.assertIsNone(req.get_header("Authorization"))

    def test_hn_historical(self):
        self.respond({"hits": [{"objectID": "8", "created_at_i": 1234567890, "story_text": "Pay alternative"}]})
        self.assertEqual(sources.search("pay alternative", recent=False)[0]["published"], "2009-02-13")
        self.assertNotIn("numericFilters", self.net.open.call_args.args[0].full_url)

    def test_tavily_extract_snippet_and_estimated_date(self):
        os.environ["TAVILY_API_KEY"] = "fake-token"
        stamp = datetime.now(UTC) - timedelta(days=1)
        first = {"published_date": format_datetime(stamp), "url": "https://example.org/item#anchor",
                 "raw_content": "x " * 2000 + "Manual inventory check", "content": "Manual inventory check"}
        self.respond({"results": [
            first, dict(first, url="https://example.org/item#2"),
            dict(first, url="http://127.0.0.1"), dict(first, url="https://b.org", published_date=None),
            dict(first, raw_content=None, url="https://shop.co.jp", content="A  snippet"),
            dict(first, url="https://expired.org", published_date="2011-06-14"),
            dict(first, url="https://invalid-date.org", published_date="incorrect")]})
        result = sources.search("inventory")
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["url"], "https://example.org/item")
        self.assertEqual(result[0]["published"], stamp.date().isoformat())
        self.assertIn("Manual inventory check", result[0]["text"])
        self.assertLessEqual(len(result[0]["text"]), 2800)
        self.assertEqual(result[0]["origin"], "Tavily extract")
        self.assertEqual(result[1]["origin"], "Tavily snippet")
        self.assertEqual(result[1]["text"], "A snippet")
        req = self.net.open.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.tavily.com/search")
        self.assertEqual(req.get_header("Authorization"), "Bearer fake-token")
        self.assertNotIn("fake-token", str(req.data))
        payload = json.loads(req.data)
        self.assertEqual(payload["search_depth"], "basic")
        self.assertTrue(payload["filter_by_published_date"])
        self.assertEqual(payload["include_raw_content"], "text")

    def test_tavily_historical_accepts_undated(self):
        os.environ["TAVILY_API_KEY"] = "fake-token"
        self.respond({"results": [{"url": "https://example.org", "content": "Uncertain date"}]})
        rows = sources.search("xyz", recent=False)
        self.assertEqual(rows[0]["published"], "")
        self.assertNotIn("start_date", json.loads(self.net.open.call_args.args[0].data))

    def test_error_sanitized_no_silent_fallback(self):
        os.environ["TAVILY_API_KEY"] = "fake-token"
        self.net.open.side_effect = HTTPError("hidden", 401, "fake-token", {}, BytesIO())
        with self.assertRaisesRegex(RuntimeError, "^Search provider HTTP 401$"):
            sources.search("firmware")
        self.assertEqual(self.net.open.call_count, 1)

    def test_transient_retry_bounded(self):
        self.net.open.side_effect = TimeoutError("untrusted detail")
        with self.assertRaisesRegex(RuntimeError, "^Search provider unavailable$"):
            sources.search("timeout")
        self.assertEqual(self.net.open.call_count, 3)
        self.assertEqual(self.pause.call_count, 2)

    def test_empty_different_from_malformed(self):
        self.respond({"hits": []})
        self.assertEqual(sources.search("firmware"), [])
        self.respond({"error": "Invalid token"})
        with self.assertRaises(RuntimeError):
            sources.search("firmware")
        self.net.open.return_value = BytesIO(b"{")
        with self.assertRaises(RuntimeError):
            sources.search("firmware")
        with self.assertRaises(ValueError):
            sources.search("   ")
        with self.assertRaises(ValueError):
            sources.search("firmware", limit=21)


if __name__ == "__main__":
    unittest.main()

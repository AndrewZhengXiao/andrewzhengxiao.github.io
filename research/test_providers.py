"""Offline wire-format tests. No live API calls or credentials needed."""
import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import providers as p


def wire(doc):
    return io.BytesIO(json.dumps(doc).encode())


def claude(s):
    return wire({"stop_reason": "end_turn", "content": [
        {"type": "thinking", "thinking": "ignored"}, {"type": "text", "text": s}]})


class ProviderTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-a", "OPENAI_API_KEY": "test-b",
                                      "GEMINI_API_KEY": "test-c"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        mock = patch.object(p.urllib.request, "build_opener")
        self.send = mock.start().return_value.open
        self.addCleanup(mock.stop)

    def run_request(self, name, reply):
        self.send.return_value = reply
        self.assertEqual(p.ask(name, "规则", "输入", 1000), {"ok": True})
        req = self.send.call_args.args[0]
        self.assertEqual(req.method, "POST")
        self.assertNotIn("test-", req.full_url)
        self.assertNotIn(b"test-", req.data)
        return req, json.loads(req.data)

    def test_claude(self):
        p.preflight()
        req, body = self.run_request("claude", claude('```json\n{"ok":true}\n```'))
        self.assertEqual(req.full_url, "https://api.anthropic.com/v1/messages")
        self.assertEqual(req.get_header("X-api-key"), "test-a")
        self.assertEqual(body["messages"][0]["content"], "输入")
        self.assertEqual(body["max_tokens"], 1000)
        self.assertEqual(body["thinking"]["type"], "disabled")

    def test_gpt(self):
        req, body = self.run_request("gpt", wire({"status": "completed", "output": [
            {"type": "reasoning"}, {"type": "message", "content": [
                {"type": "output_text", "text": '{"ok":true}'}]}]}))
        self.assertEqual(req.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(req.get_header("Authorization"), "Bearer test-b")
        self.assertFalse(body["store"])
        self.assertEqual(body["max_output_tokens"], 1000)
        self.assertEqual(body["text"]["format"]["type"], "json_object")
        self.assertIn("JSON", body["input"])
        self.assertEqual(body["reasoning"]["effort"], "none")

    def test_gemini_minimal(self):
        _, body = self.run_request("gemini", wire({"candidates": [
            {"finishReason": "STOP", "content": {"parts": [{"text": '{"ok":true}'}]}}]}))
        self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingLevel"], "MINIMAL")

    def test_gemini(self):
        os.environ["GEMINI_MODEL"] = "gemini-override"
        req, body = self.run_request("gemini", wire({"candidates": [
            {"finishReason": "STOP", "content": {"parts": [
                {"thought": True, "text": "ignored"}, {"text": '{"ok":true}'}]}}]}))
        self.assertTrue(req.full_url.endswith("/gemini-override:generateContent"))
        self.assertEqual(req.get_header("X-goog-api-key"), "test-c")
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 1000)
        self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        self.assertNotIn("thinkingConfig", body["generationConfig"])

    def test_missing_and_invalid_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(p.ProviderError) as error:
                p.preflight()
            for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
                self.assertIn(var, str(error.exception))
        os.environ["GEMINI_MODEL"] = "https://example.org/forward"
        with self.assertRaises(p.ProviderError):
            p.ask("gemini", "", "")
        self.send.assert_not_called()

    def test_incomplete_and_blocked(self):
        for name, response in [
            ("claude", {"stop_reason": "max_tokens", "content": [{"type": "text", "text": "{}"}]}),
            ("claude", {"stop_reason": "refusal"}),
            ("gpt", {"status": "incomplete"}),
            ("gpt", {"status": "completed", "output": [
                {"type": "message", "content": [{"type": "refusal", "refusal": "private"}]}]}),
            ("gemini", {"promptFeedback": {"blockReason": "SAFETY"}}),
            ("gemini", {"candidates": [{"finishReason": "MAX_TOKENS"}]}),
        ]:
            with self.subTest(name=name):
                self.send.return_value = wire(response)
                with self.assertRaises(p.ProviderError):
                    p.ask(name, "", "")

    def test_not_json_or_ambiguous(self):
        for s in ["private", "[]", "{} {}", '{"a":1,"a":2}', '{"k":NaN}', '{"k":1e999}']:
            self.send.return_value = claude(s)
            with self.assertRaises(p.ProviderError) as error:
                p.ask("claude", "", "")
            self.assertNotIn("private", str(error.exception))

    @patch.object(p.time, "sleep")
    def test_retry(self, sleep):
        self.send.side_effect = [HTTPError("", 429, "", {"Retry-After": "3"}, None),
                                 claude('{"ok":true}')]
        self.assertTrue(p.ask("claude", "", "")["ok"])
        sleep.assert_called_once_with(3)
        self.assertEqual(self.send.call_count, 2)

    @patch.object(p.time, "sleep")
    def test_timeout_bounded(self, sleep):
        self.send.side_effect = TimeoutError("private")
        with self.assertRaises(p.ProviderError) as error:
            p.ask("gpt", "", "")
        self.assertNotIn("private", str(error.exception))
        self.assertEqual(self.send.call_count, 2)

    def test_auth_error_redacted(self):
        self.send.side_effect = HTTPError("private", 401, "test-c", {}, io.BytesIO(b"private"))
        with self.assertRaises(p.ProviderError) as error:
            p.ask("gemini", "", "")
        self.assertEqual(str(error.exception), "gemini HTTP 401")
        self.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()

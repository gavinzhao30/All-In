"""Run the decision pipeline and inspect the live wire format without a network."""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from jsonschema import ValidationError

from scripts.run_offline_decisions import run
from scripts.validate_benchmark import DEFAULT_OUTPUT, read
from src.all_in.clients import DecisionClient, MockClient, OpenAIClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply


def position(key):
    street = {"PF": "preflop", "FL": "flop", "TN": "turn", "RV": "river"}[key[:2]]
    return read(DEFAULT_OUTPUT / street / f"{key}.json")


class DecisionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.settings = replace(Settings.load(), spending_limit_usd="1.00")
        self.turn = position("PF-001")
        guard = patch("socket.create_connection", side_effect=AssertionError("network disabled"))
        self.network = guard.start()
        self.addCleanup(guard.stop)

    def client(self, transport, **settings):
        return DecisionClient(transport, run_id="test", log_dir=self.root,
                              settings=replace(self.settings, **settings))

    def test_actions_and_all_in_amounts(self):
        examples = [
            ("PF-001", {"action": "fold"}, 0),
            ("PF-001", {"action": "call"}, 5),
            ("PF-001", {"action": "raise", "amount": 37}, 32),
            ("FL-001", {"action": "check"}, 0),
            ("FL-001", {"action": "bet", "amount": 53}, 53),
            ("FL-001", {"action": "bet", "amount": 975}, 975),
            ("PF-023", {"action": "call"}, 40),
            ("PF-024", {"action": "raise", "amount": 70}, 47),
            ("PF-025", {"action": "call"}, 11),
        ]
        fake = MockClient(Reply(json.dumps(move), Usage(10, 5)) for _, move, _ in examples)
        with self.client(fake) as client:
            for i, (key, move, cost) in enumerate(examples):
                with self.subTest(key=key, move=move):
                    turn = position(key)
                    original = deepcopy(turn)
                    result = client.decide(turn, decision_id=str(i), case_id=key)
                    self.assertEqual(result["status"], "valid")
                    self.assertEqual(result["action"], move)
                    self.assertEqual(result["chips_added"], cost)
                    self.assertEqual(turn, original)

    def test_invalid_replies_preserved_without_corrections(self):
        examples = [
            ('I call.', "invalid_json"),
            ('{"action":"fold","action":"call"}', "invalid_json"),
            ('{"action":"raise","amount":37.0}', "invalid_json"),
            ('{"action":"all_in"}', "invalid_schema"),
            ('{"action":"call","amount":5}', "invalid_schema"),
            ('{"action":"raise"}', "invalid_schema"),
            ('{"action":"check"}', "unavailable_action"),
            ('{"action":"raise","amount":19}', "illegal_amount"),
            ('{"action":"raise","amount":431}', "illegal_amount"),
            ('', "incomplete"),
        ]
        fake = MockClient(Reply(raw, Usage(2, 1)) for raw, _ in examples)
        with self.client(fake, max_retries=2) as client:
            for i, (raw, expected) in enumerate(examples):
                with self.subTest(raw=raw):
                    r = client.decide(self.turn, decision_id=str(i))
                    self.assertEqual((r["status"], r["raw_reply"]), (expected, raw))
                    self.assertIsNone(r["action"])
                    self.assertIsNone(r["chips_added"])
                    self.assertEqual(r["attempt"], 1)
        self.assertEqual(fake.calls, len(examples))

    def test_no_leakage_or_missing_history(self):
        fake = MockClient()
        with self.client(fake) as client:
            turn = position("PF-014")
            for key in ("answer", "comparison", "category", "deck", "opponent_stats"):
                with self.assertRaises(ValidationError):
                    client.decide(dict(turn, **{key: "hidden"}), decision_id="one")
            bad = deepcopy(turn)
            bad["opponent"]["hole_cards"] = ["Ks", "Kh"]
            with self.assertRaises(ValidationError):
                client.decide(bad, decision_id="one")
            with self.assertRaises(ValueError):
                client.decide(dict(turn, match_history=turn["match_history"][1:]), decision_id="one")
            self.assertEqual(fake.calls, 0)

    def test_context_limit_keeps_history_intact(self):
        fake = MockClient()
        turn = position("RV-025")
        original = deepcopy(turn)
        with self.client(fake, context_tokens=5000) as client:
            r = client.decide(turn, decision_id="one")
            self.assertEqual(r["status"], "context_overflow")
            self.assertEqual(fake.calls, 0)
            self.assertEqual(turn, original)

    def test_missing_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                OpenAIClient()

    @patch.dict(os.environ, {"OPENAI_API_KEY": "private-test-key"})
    @patch("http.client.HTTPSConnection")
    def test_live_request_with_fake_https(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        raw = '  {"action":"raise","amount":137}\n'
        response.read.return_value = json.dumps({
            "id": "resp_example", "model": self.settings.model, "status": "completed",
            "output": [{"type": "reasoning"}, {
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": raw}],
            }],
            "usage": {"input_tokens": 1234, "input_tokens_details": {"cached_tokens": 1000},
                      "output_tokens": 30, "output_tokens_details": {"reasoning_tokens": 15}},
        }).encode()
        turn = position("PF-014")
        with self.client(OpenAIClient()) as client:
            r = client.decide(turn, decision_id="hidden-id", match_id="private-match")
            self.assertEqual(r["status"], "valid")
            self.assertEqual(r["raw_reply"], raw)
            self.assertEqual(r["response_id"], "resp_example")
            self.assertEqual(r["usage"]["cached_tokens"], 1000)
            self.assertEqual(r["usage"]["reasoning_tokens"], 15)
            self.assertEqual(r["hand_number"], 13)
        connection.assert_called_once_with("api.openai.com", timeout=self.settings.timeout_seconds)
        args, kwargs = connection.return_value.request.call_args
        self.assertEqual(args, ("POST", "/v1/responses"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer private-test-key")
        body = json.loads(kwargs["body"])
        self.assertEqual(json.loads(body["input"]), turn)
        self.assertEqual(body["truncation"], "disabled")
        self.assertFalse(body["store"])
        self.assertEqual(body["model"], self.settings.model)
        for secret in ("hidden-id", "private-match", "private-test-key", "PF-014"):
            self.assertNotIn(secret, str(body))
        self.assertNotIn("private-test-key", client.log.path.read_text(encoding="utf-8"))
        self.network.assert_not_called()

    @patch.dict(os.environ, {"OPENAI_API_KEY": "private-test-key"})
    @patch("http.client.HTTPSConnection")
    def test_proxy_uses_tls_to_fixed_destination(self, connection):
        connection.return_value.getresponse.return_value.status = 429
        client = OpenAIClient(proxy_url="http://proxy.example:8080")
        client.send({"input": "mock"}, 15)
        connection.assert_called_once_with("proxy.example", 8080, timeout=15)
        connection.return_value.set_tunnel.assert_called_once_with("api.openai.com", 443)
        with self.assertRaises(ValueError):
            OpenAIClient(proxy_url="http://user:password@proxy.example:8080")

    @patch.dict(os.environ, {"OPENAI_API_KEY": "private-test-key"})
    @patch("http.client.HTTPSConnection")
    def test_transport_failures_and_incomplete_output(self, connection):
        get = connection.return_value.getresponse
        get.side_effect = TimeoutError("private-test-key")
        with self.client(OpenAIClient()) as client:
            r = client.decide(self.turn, decision_id="timeout")
            self.assertEqual(r["status"], "timeout")
            self.assertTrue(r["billing_uncertain"])
            get.side_effect = None
            for code, body, expected in [
                (401, "private-test-key", "http_401"),
                (429, "", "rate_limited"),
                (400, '{"error":{"code":"context_length_exceeded"}}', "context_overflow"),
                (200, "bad-envelope", "invalid_envelope"),
                (200, '{"status":"completed","output":[]}', "unexpected_output"),
                (200, '{"status":"incomplete","output":[]}', "incomplete"),
                (200, json.dumps({"status": "completed", "output": [
                    {"type": "message", "role": "assistant",
                     "content": [{"type": "refusal", "refusal": "private-test-key"}]}
                ]}), "refusal"),
            ]:
                get.return_value.status = code
                get.return_value.read.return_value = body.encode()
                result = client.decide(self.turn, decision_id=expected)
                self.assertEqual(result["status"], expected)
                self.assertIsNone(result["action"])
        self.assertNotIn("private-test-key", client.log.path.read_text(encoding="utf-8"))

    @patch.dict(os.environ, {"OPENAI_API_KEY": "must-stay-offline"})
    @patch("http.client.HTTPSConnection", side_effect=AssertionError("live mode"))
    def test_all_100_without_network_and_no_duplicate_run(self, connection):
        self.assertEqual(run(log_dir=self.root), {"valid": 100})
        path = self.root / "offline-sol-v1.jsonl"
        original = path.read_bytes()
        self.assertEqual(run(log_dir=self.root), {"valid": 100})
        self.assertEqual(path.read_bytes(), original)
        self.assertNotIn(b"must-stay-offline", original)
        events = [json.loads(line) for line in original.splitlines()]
        self.assertEqual(events[0]["mode"], "mock")
        self.assertEqual(len(events), 201)
        cases = {e["case_id"]: e["input_sha256"] for e in events if e["event"] == "result"}
        expected = read(DEFAULT_OUTPUT / "benchmark-manifest.json")["cases"]
        self.assertEqual(cases, {c["id"]: c["sha256"] for c in expected})
        connection.assert_not_called()
        self.network.assert_not_called()

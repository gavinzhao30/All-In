"""Resume only identical decisions. Never retry an ambiguous send implicitly."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from src.all_in.clients import DecisionClient, MockClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply
from tests.test_decision_client import position


class JournalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.turn = position("PF-001")
        self.settings = replace(Settings.load(), spending_limit_usd="1.00")
        self.fake = MockClient()

    def client(self, **settings):
        return DecisionClient(self.fake, run_id="resume", log_dir=self.root,
                              settings=replace(self.settings, **settings))

    def test_resume_conflicts_and_one_writer(self):
        with self.client() as client:
            result = client.decide(self.turn, decision_id="d1", case_id="PF-001")
            result["action"]["action"] = "fold"
            cached = client.decide(self.turn, decision_id="d1", case_id="PF-001")
            self.assertEqual(cached["action"], {"action": "call"})
            with self.assertRaises(OSError):
                with self.client():
                    self.fail("Concurrent writer opened a locked journal.")
        with self.client() as client:
            result = client.decide(self.turn, decision_id="d1", case_id="PF-001")
            self.assertTrue(result["reused"])
            with self.assertRaisesRegex(ValueError, "different input"):
                client.decide(position("PF-002"), decision_id="d1", case_id="PF-001")
            with self.assertRaisesRegex(ValueError, "identifiers"):
                client.decide(self.turn, decision_id="d1", case_id="other")
            self.assertEqual(self.fake.calls, 1)
        with self.assertRaisesRegex(ValueError, "settings"):
            self.client(reasoning_effort="none")
        self.fake.mode = "live"
        with self.assertRaisesRegex(ValueError, "settings"):
            self.client()

    def test_crash_after_dispatch_leaves_a_durable_reservation(self):
        with self.client() as client:
            with patch.object(self.fake, "send", side_effect=KeyboardInterrupt()):
                with self.assertRaises(KeyboardInterrupt):
                    client.decide(self.turn, decision_id="d1")
            reserved = client.budget.reserved
            self.assertGreater(reserved, 0)
        with self.client() as client:
            r = client.decide(self.turn, decision_id="d1")
            self.assertEqual(r["status"], "unresolved")
            self.assertEqual(client.budget.reserved, reserved)
            self.assertEqual(self.fake.calls, 0)

    def test_incomplete_line_stops_resume(self):
        with self.client() as client:
            client.decide(self.turn, decision_id="d1")
        with client.log.path.open("ab") as f:
            f.write(b'{"attempt":')
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.client()
        self.assertEqual(self.fake.calls, 1)

    def test_write_failure_blocks_dispatch(self):
        with self.client() as client:
            with patch.object(client.log, "_write", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    client.decide(self.turn, decision_id="d1")
            with self.assertRaisesRegex(ValueError, "closed"):
                client.decide(self.turn, decision_id="d2")
        self.assertEqual(self.fake.calls, 0)

    def test_retry_retains_original_outcome(self):
        self.fake = MockClient([Reply(None, None, "rate_limited"),
                                Reply('{"action":"call"}', Usage(101, 7))])
        with self.client(max_retries=1, retry_delay_seconds=0) as client:
            result = client.decide(self.turn, decision_id="d1", match_id="session-A")
            self.assertEqual((result["status"], result["attempt"]), ("valid", 2))
        with self.client(max_retries=1, retry_delay_seconds=0) as client:
            resumed = client.decide(self.turn, decision_id="d1", match_id="session-A")
            self.assertTrue(resumed["reused"])
            self.assertEqual(self.fake.calls, 2)
        lines = client.log.path.read_text(encoding="utf-8").splitlines()
        header, start, first, retry, second = map(json.loads, lines)
        self.assertEqual(header["settings"]["model"], self.settings.model)
        self.assertEqual(header["settings"]["prompt_version"], self.settings.prompt_version)
        self.assertEqual(json.loads(start["input"]), self.turn)
        self.assertEqual(start["input"], retry["input"])
        self.assertEqual((first["attempt"], first["status"]), (1, "rate_limited"))
        self.assertEqual((second["attempt"], second["status"]), (2, "valid"))
        self.assertEqual(second["match_id"], "session-A")
        self.assertEqual(second["usage"]["input_tokens"], 101)
        self.assertGreaterEqual(second["latency_ms"], 0)

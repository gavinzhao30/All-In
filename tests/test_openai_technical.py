"""Offline tests for the two-journal technical evaluation."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.run_openai_pilot import JournalReader, prepare
from scripts.run_openai_technical import partition, run
from src.all_in.clients import MockClient
from src.all_in.clients.openai_client import Reply


class TechnicalRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = prepare()

    def setUp(self):
        self.enterContext(patch("socket.create_connection", side_effect=AssertionError("network")))
        self.enterContext(patch("time.sleep"))
        self.enterContext(patch("scripts.run_openai_technical.prepare", return_value=self.data))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.mock = MockClient()

    def test_partition_reuse_and_readonly(self):
        _, _, turns, pilot = self.data
        pending = partition(turns, pilot)
        self.assertEqual(len(set(pending)), 90)
        self.assertFalse(set(pilot) & set(pending))
        run(self.mock, log_dir=self.logs, pilot_only=True)
        self.assertEqual(self.mock.calls, 10)
        report = run(self.mock, log_dir=self.logs)
        self.assertEqual(self.mock.calls, 100)
        self.assertEqual(report["overall"]["passed"], 100)
        self.assertEqual(report["by_batch"]["pilot"]["positions"], 10)
        self.assertEqual(report["by_batch"]["main"]["positions"], 90)
        self.assertEqual([v["positions"] for v in report["by_street"].values()], [25] * 4)
        self.assertEqual(report, run(self.mock, log_dir=self.logs))
        self.assertEqual(report, run(self.mock, log_dir=self.logs, read_only=True))
        self.assertEqual(self.mock.calls, 100)
        for private in ("raw_reply", "response_id", "OPENAI_API_KEY", "reserved_usd"):
            self.assertNotIn(private, json.dumps(report))

    def test_missing_live_pilot_never_dispatches(self):
        run(self.mock, log_dir=self.logs, pilot_only=True)
        with self.assertRaises(FileNotFoundError):
            run(JournalReader(), log_dir=self.logs)
        self.assertFalse((self.logs / "technical-main-v1-live.jsonl").exists())

    def test_outage_resumes_at_same_position_and_keeps_prior_scores(self):
        run(self.mock, log_dir=self.logs, pilot_only=True)
        interrupted = MockClient([Reply('{"action":"fold"}', None)] +
                                 [Reply(None, None, "timeout")] * 4)
        with self.assertRaisesRegex(RuntimeError, "Paused"):
            run(interrupted, log_dir=self.logs)
        with self.assertRaisesRegex(ValueError, "Pending 89"):
            run(self.mock, log_dir=self.logs, read_only=True)
        result = run(self.mock, log_dir=self.logs)
        self.assertEqual(self.mock.calls, 99)
        self.assertEqual(result["overall"]["model_replies"], 100)
        self.assertEqual(result["overall"]["passed"], 100)
        self.assertNotIn("timeout", json.dumps(result["positions"]))

    def test_corrupt_pilot_blocks_all_main_calls(self):
        run(self.mock, log_dir=self.logs, pilot_only=True)
        path = self.logs / "technical-pilot-v1-mock.jsonl"
        lines = path.read_text().splitlines()
        start = json.loads(lines[1])
        altered = [lines[0], json.dumps(dict(start, input="{}")), *lines[2:]]
        path.write_text("\n".join(altered) + "\n")
        with self.assertRaisesRegex(ValueError, "recorded hash"):
            run(self.mock, log_dir=self.logs)
        row = json.loads(lines[2])
        for field, value in (("input_sha256", "wrong"), ("raw_reply", "no"),
                             ("cost_usd", "999"), ("case_id", "PF-005")):
            lines[2] = json.dumps({**row, field: value})
            path.write_text("\n".join(lines) + "\n")
            with self.assertRaises(ValueError):
                run(self.mock, log_dir=self.logs)
        self.assertEqual(self.mock.calls, 10)

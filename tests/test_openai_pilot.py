"""The technical pilot never contacts OpenAI during these tests."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from scripts.run_openai_pilot import JournalReader, forecast, prepare, run
from src.all_in.clients import MockClient, Settings
from src.all_in.clients.budget import Budget, Usage
from src.all_in.clients.openai_client import Reply


class SimulatedAPI(MockClient):
    # Exercise live accounting only under a temporary directory with sockets disabled.
    mode = "live"


class PilotTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.logs = Path(folder.name)
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch("socket.create_connection", side_effect=AssertionError("network")))
        self.enterContext(patch("time.sleep"))

    def test_selection_and_spending_scope(self):
        settings, _, turns, ids = prepare()
        self.assertEqual(ids, "PF-001 PF-014 PF-024 FL-001 FL-016 TN-001 TN-014 RV-001 RV-015 RV-025".split())
        self.assertEqual([len(turns[k]["match_history"]) for k in ids],
                         [0, 12, 0, 0, 0, 0, 8, 0, 0, 8])
        self.assertEqual((settings.model, settings.reasoning_effort), ("gpt-6.2-sol", "medium"))
        self.assertEqual(settings.max_retries, 0)
        self.assertTrue(Budget(settings).fits(Decimal("250.01")))
        self.assertFalse(Budget(Settings.load()).fits(Decimal("0.01")))

    def test_rehearsal_is_independent_and_technical_retries_are_metered(self):
        fake = MockClient()
        self.assertEqual(run(fake, log_dir=self.logs)["first_reply_passes"], 10)
        self.assertEqual(fake.calls, 10)
        with self.assertRaises(FileNotFoundError):
            run(JournalReader(), log_dir=self.logs, report_only=True)
        raw = '{"action":"raise","amount":37}'
        fold, check = '{"action":"fold"}', '{"action":"check"}'
        replies = [raw, "malformed", fold, fold, fold, check, fold, fold, check] + [fold] * 4
        api = SimulatedAPI(Reply(t, Usage(1000, 100, 600, 80)) for t in replies)
        report = run(api, log_dir=self.logs)
        # Folding is unavailable only when checked to in FL-001 and TN-001.
        self.assertEqual(report["first_reply_passes"], 7)
        self.assertEqual(report["outcomes"], {"valid": 10})
        self.assertEqual(report["tokens"]["reasoning_tokens"], 1040)
        self.assertEqual(Decimal(report["known_cost_usd"]), Decimal("0.02418"))
        delta = (Decimal(report["cost_usd"]["total_100"])
                 - Decimal(report["cost_usd"]["remaining_90"]))
        self.assertEqual(delta, Decimal(report["known_cost_usd"]))
        self.assertEqual(api.calls, 13)
        self.assertEqual(report, run(api, log_dir=self.logs))
        self.assertEqual(report, run(JournalReader(), log_dir=self.logs, report_only=True))
        self.assertEqual(api.calls, 13)
        events = [json.loads(line) for line in
                  (self.logs / "technical-pilot-v1-live.jsonl").read_text().splitlines()]
        self.assertEqual(len(events), 27)
        self.assertEqual(events[2]["raw_reply"], raw)
        self.assertEqual(events[2]["chips_added"], 32)
        self.assertEqual(events[4]["raw_reply"], "malformed")

    def test_network_failure_is_excluded_and_recovery_survives_restart(self):
        api = SimulatedAPI([Reply(None, None, "timeout")])
        with patch("scripts.run_openai_pilot.TECHNICAL_RETRIES", 0):
            partial = run(api, log_dir=self.logs)
        self.assertEqual(partial["positions_with_reply"], 0)
        recovered = SimulatedAPI()
        report = run(recovered, log_dir=self.logs)
        self.assertEqual(report["outcomes"], {"valid": 10})
        self.assertEqual(report["first_reply_passes"], 10)
        self.assertEqual(report["unmetered_replies"], 0)
        self.assertEqual(report["metered_results"], 10)
        self.assertEqual(report, run(recovered, log_dir=self.logs))
        self.assertEqual(recovered.calls, 10)

    def test_network_retry_leaves_report_identical_to_clean_run(self):
        reply = Reply('{"action":"call"}', Usage(800, 90))
        outage = Reply(None, None, "network_error")
        prefix = [Reply('{"action":"check"}', Usage(100, 20)) if i in (3, 5)
                  else reply for i in range(9)]
        api = SimulatedAPI(prefix + [outage, reply])
        with patch("time.monotonic", return_value=1):
            clean = run(SimulatedAPI(prefix + [reply]), log_dir=self.logs / "clean")
            actual = run(api, log_dir=self.logs)
        self.assertEqual(api.calls, 11)
        self.assertEqual(actual, clean)
        self.assertEqual(actual["first_reply_passes"], 10)
        self.assertEqual(actual, run(JournalReader(), log_dir=self.logs, report_only=True))

    def test_persistent_outage_has_bounded_retries(self):
        api = SimulatedAPI([Reply(None, None, "timeout")] * 4)
        partial = run(api, log_dir=self.logs)
        self.assertEqual(api.calls, 4)
        self.assertIsNone(partial["cost_usd"])
        resumed = SimulatedAPI()
        result = run(resumed, log_dir=self.logs)
        self.assertEqual(resumed.calls, 10)
        self.assertEqual(result["unmetered_replies"], 0)
        self.assertEqual(result["outcomes"], {"valid": 10})
        self.assertIsNotNone(result["cost_usd"])

    def test_forecast_weights_unseen_inputs_and_counts_pilot_once(self):
        settings, prompt, turns, ids = prepare()
        # One artificial input token per byte, constant output, no cache.
        def size(turn):
            return len(prompt.encode()) + len(json.dumps(turn, separators=(",", ":")).encode())

        rows = [{"case_id": k, "usage": vars(Usage(size(turns[k]), 50))} for k in ids]
        costs = forecast(settings, prompt, turns, rows)
        budget = Budget(settings)
        expected = sum(budget.cost(Usage(size(turn), 50)) for turn in turns.values())
        pilot = sum(budget.cost(Usage(size(turns[k]), 50)) for k in ids)
        self.assertEqual(costs["remaining_90"] + pilot, expected)
        self.assertEqual(costs["hypothetical_remaining_990"] + pilot, expected * 10)
        # An unmetered attempt affects the known total, never the 90-case schedule.
        rows[-1]["usage"] = None
        partial = forecast(settings, prompt, turns, rows)
        self.assertEqual(partial["remaining_90"], costs["remaining_90"])

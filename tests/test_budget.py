"""Exercise exact metering, retry accounting and conservative limits."""

import json
import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from src.all_in.clients import DecisionClient, MockClient, Settings
from src.all_in.clients.budget import Budget, Usage
from src.all_in.clients.openai_client import Reply
from tests.test_decision_client import position


class BudgetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.turn = position("PF-001")
        self.settings = Settings.load()

    def client(self, transport, **overrides):
        return DecisionClient(transport, run_id="money", log_dir=self.root,
                              settings=replace(self.settings, **overrides))

    def test_cached_and_reasoning_tokens_are_not_charged_twice(self):
        budget = Budget(self.settings)
        cost = budget.cost(Usage(1000, 100, cached_tokens=600, reasoning_tokens=80))
        self.assertEqual(cost, Decimal("0.000795"))
        self.assertEqual(budget.cost(Usage(1, 0, 1)), Decimal("0.000000075"))

    def test_bad_config_or_usage_fails_closed(self):
        for bad in ("-1", "NaN", "Infinity", "oops", 0.01):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Budget(replace(self.settings, spending_limit_usd=bad))
        for counts in [(10, 20, 11), (1, 10, 0, 20), (-5, 10), (True, 1)]:
            with self.assertRaises(ValueError):
                Usage(*counts)
        for bad in ({"timeout_seconds": 0}, {"max_retries": -1}, {"prompt_version": "../x"}):
            with self.assertRaises(ValueError):
                replace(self.settings, **bad)

    def test_default_zero_limit_blocks_before_transport(self):
        fake = MockClient()
        with self.client(fake) as client:
            result = client.decide(self.turn, decision_id="one")
            self.assertEqual(result["status"], "budget_exceeded")
            self.assertEqual(client.budget.reserved, 0)
            self.assertEqual(client.budget.spent, 0)
            self.assertEqual(fake.calls, 0)

    def test_actual_usage_debits_even_a_bad_reply_across_restart(self):
        fake = MockClient([Reply("bad", Usage(1000, 200))])
        with self.client(fake, spending_limit_usd="0.011") as client:
            r = client.decide(self.turn, decision_id="one")
            self.assertEqual(r["status"], "invalid_json")
            self.assertEqual(Decimal(r["cost_usd"]), Decimal("0.00165"))
            self.assertEqual(client.budget.reserved, 0)
        with self.client(fake, spending_limit_usd="0.011") as client:
            r = client.decide(self.turn, decision_id="two")
            self.assertEqual(r["status"], "budget_exceeded")
            self.assertEqual(Decimal(r["cumulative_usd"]), Decimal("0.00165"))
            self.assertEqual(fake.calls, 1)

    def test_first_failure_persists_and_retry_rechecks_budget(self):
        fake = MockClient([Reply(None, None, "rate_limited")])
        with self.client(fake, spending_limit_usd="0.015",
                         retry_delay_seconds=0, max_retries=1) as client:
            r = client.decide(self.turn, decision_id="one")
            self.assertEqual((r["status"], r["attempt"]), ("budget_exceeded", 2))
            self.assertEqual(fake.calls, 1)
        lines = client.log.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(lines[2])["status"], "rate_limited")

    def test_timeout_keeps_unknown_cost_reserved_across_restart(self):
        fake = MockClient([Reply(None, None, "timeout")])
        with self.client(fake, spending_limit_usd="0.015", max_retries=2) as client:
            r = client.decide(self.turn, decision_id="one")
            self.assertTrue(r["billing_uncertain"])
            self.assertIsNone(r["cost_usd"])
            self.assertEqual(client.budget.reserved, Decimal(r["maximum_usd"]))
        with self.client(fake, spending_limit_usd="0.015", max_retries=2) as client:
            self.assertEqual(client.decide(self.turn, decision_id="one")["status"], "timeout")
            r = client.decide(self.turn, decision_id="two")
            self.assertEqual(r["status"], "budget_exceeded")
            self.assertEqual(fake.calls, 1)

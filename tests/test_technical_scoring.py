"""Check first-reply denominators and independent usage accounting."""

import json
import unittest
from dataclasses import asdict
from decimal import Decimal

from scripts.generate_preflop import digest
from scripts.run_openai_pilot import FROZEN_V1, ROOT, prepare
from scripts.score_technical import score, summary
from scripts.validate_action import chips_added
from src.all_in.clients.budget import Budget, Usage


def result(status, action=None, added=None):
    return dict(status=status, action=action, raw_reply='{"action":"raise","amount":1}',
                chips_added=added, latency_ms=123, cost_usd="0.00001234",
                usage=dict(input_tokens=10, output_tokens=3, cached_tokens=5, reasoning_tokens=1))


class TechnicalScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings, _, cls.turns, cls.pilot = prepare()

    def test_first_error_is_preserved_and_both_replies_metered(self):
        valid = result("valid", {"action": "raise", "amount": 20}, 15)
        rows = [score("PF-001", self.turns["PF-001"], [result(error), valid], "pilot")
                for error in ("incomplete", "invalid_json", "invalid_schema",
                              "unavailable_action", "illegal_amount")]
        stats = summary(rows)
        self.assertEqual(stats["passed"], 0)
        self.assertEqual(stats["model_replies"], 10)
        self.assertEqual(Decimal(stats["cost_usd"]), Decimal("0.00012340"))
        self.assertEqual(stats["tokens"]["input_tokens"], 100)
        self.assertEqual([c["applicable"] for c in stats["checks"].values()], [5, 4, 3, 2, 1])
        self.assertEqual([c["passed"] for c in stats["checks"].values()], [4, 3, 2, 1, 0])
        self.assertEqual(stats["sizing"]["raise"], {"passed": 0, "applicable": 1})
        self.assertEqual(rows[-1]["last_status"], "valid")

    def test_all_in_call_is_not_a_sizing_test(self):
        row = score("RV-001", self.turns["RV-001"],
                    [result("valid", {"action": "call"}, 400)], "pilot")
        self.assertTrue(row["all_in"])
        self.assertIsNone(row["checks"]["amount"])
        self.assertEqual(summary([row])["all_in"]["call"], 1)
        self.assertEqual(summary([row])["sizing"]["bet"]["applicable"], 0)

    def test_nearest_rank_latency(self):
        row = score("PF-001", self.turns["PF-001"],
                    [result("valid", {"action": "raise", "amount": 430}, 425)], "pilot")
        stats = summary([dict(row, latency_ms=n) for n in range(100, 0, -1)])
        self.assertEqual(stats["latency_ms"], {"mean": 50.5, "median": 50.5, "p95": 95})
        self.assertEqual(stats["all_in"]["raise"], 100)

    def test_published_results_reconcile_without_private_journals(self):
        report = json.loads((ROOT / "reports/openai_technical_v1.json").read_text(encoding="utf-8"))
        self.assertEqual(report["mode"], "live")
        self.assertEqual(report["settings"], asdict(self.settings))
        self.assertEqual(report["suite_sha256"], FROZEN_V1)
        rows = report["positions"]
        self.assertEqual([r["id"] for r in rows], list(self.turns))
        self.assertCountEqual([r["id"] for r in rows if r["batch"] == "pilot"], self.pilot)
        budget = Budget(self.settings)
        for row in rows:
            turn = self.turns[row["id"]]
            self.assertEqual(row["input_sha256"], digest(turn))
            self.assertEqual(row["street"], turn["table"]["street"])
            if row["status"] == "valid":
                self.assertEqual(chips_added(turn, row["action"]), row["chips_added"])
            self.assertEqual(budget.cost(Usage(**row["tokens"])), Decimal(row["cost_usd"]))
        self.assertEqual(summary(rows), report["overall"])
        for field in ("street", "batch"):
            for group, stats in report["by_" + field].items():
                self.assertEqual(summary([r for r in rows if r[field] == group]), stats)

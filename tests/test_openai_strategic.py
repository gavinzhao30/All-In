"""Exercise collection, replay and aggregation with no private data or API calls."""

from contextlib import redirect_stdout
from dataclasses import asdict, replace
import hashlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.report_openai_strategic import audit, report
from scripts.run_openai_strategic import CONFIG, ROOT, collect, digest, load_rules
from scripts.score_strategic import evaluate
from src.all_in.clients import MockClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply
from tests.test_decision_client import position


class StrategicRunTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.settings = replace(Settings.load(CONFIG), retry_delay_seconds=0)
        prompt = (ROOT / "prompts/poker_decision_v1.txt").read_text(encoding="utf-8").strip()
        strategy = [
            dict(action="fold", frequency=0, ev_chips=0),
            dict(action="call", frequency=.7, ev_chips=8),
            dict(action="raise", amount=30, frequency=.2, ev_chips=6),
            dict(action="raise", amount=50, frequency=.1, ev_chips=4),
        ]
        self.cases = {k: (position("PF-001"), dict(id=k, strategy=strategy, made="high cards"))
                      for k in ("one", "two", "three", "four", "five")}
        self.plan = dict(ids=list(self.cases), pilot=1, shards=1, settings=asdict(self.settings),
                         benchmark={}, scoring_sha256=digest(load_rules()), sensitivity_ids=["one"],
                         prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
        self.args = self.settings, self.cases, self.plan
        metered = Usage(50, 10, 20, 3)
        self.transport = MockClient([
            Reply(None, None, "network_error"),
            Reply('{"action":"call"}', metered),
            Reply('{"action":"raise","amount":40}', metered),
            Reply('{"action":"fold"}', metered),
            Reply('{"action":"raise","amount":20}', metered),
            Reply('{"action":"check"}', metered),
        ])

    def collect(self, pilot_only=False):
        with redirect_stdout(StringIO()):
            return collect(self.transport, *self.args, self.directory, 1, pilot_only)

    def test_first_replies_resume_and_offline_comparison(self):
        with patch.object(self.transport, "send", wraps=self.transport.send) as send:
            self.collect(True)
            self.assertEqual(send.call_args_list[0], send.call_args_list[1])
            payload = send.call_args_list[0].args[0]
            self.assertEqual(json.loads(payload["input"]), self.cases["one"][0])
            self.assertEqual((payload["model"], payload["reasoning"]["effort"]), ("gpt-6.2-sol", "medium"))
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                audit(self.directory, *self.args, "mock")
            self.collect()
            saved = self.collect()
            self.assertEqual(send.call_count, 6)
        result = report(self.directory, *self.args, "mock")
        self.assertEqual(result["accounting"]["cost_usd"], "0.00081")
        self.assertEqual(result["overall"]["outcomes"],
                         dict(preferred=1, supported=2, unsupported=1, invalid=1))
        self.assertEqual(result["invalid_reasons"], {"unavailable_action": 1})
        self.assertEqual(result["overall"]["linear"]["count"], 1)
        self.assertEqual(result["overall"]["ev_coverage"]["unavailable"], 1)
        self.assertEqual(result["overall"]["supported"]["of_evaluated"], .6)
        self.assertEqual(result["overall"]["supported"]["of_legal"], .75)
        compact = [dict(id=k, raw_reply=v["raw_reply"]) for k, v in saved.items()]
        self.assertEqual(evaluate(self.cases, compact)[1]["overall"], result["overall"])
        for secret in ("raw_reply", "hole_cards", "strategy", "response_id"):
            self.assertNotIn(secret, json.dumps(result))

    def test_reject_changed_run_model_input_and_cost(self):
        self.collect()
        with self.assertRaisesRegex(ValueError, "header"):
            audit(self.directory, *self.args, "live")
        path = self.directory / "decisions-000.jsonl"
        original = path.read_text(encoding="utf-8").splitlines()
        for index, field, value in ((0, "instructions", "changed"), (1, "input", "{}"),
                                    (-1, "cost_usd", "1"), (-1, "status", "valid")):
            with self.subTest(field=field):
                records = [json.loads(line) for line in original]
                records[index][field] = value
                path.write_text("\n".join(map(json.dumps, records)) + "\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    audit(self.directory, *self.args, "mock")
        self.plan["pilot"] = 2
        with self.assertRaisesRegex(ValueError, "schedule"):
            self.collect()

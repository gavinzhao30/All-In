import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.score_strategic import evaluate, first_replies, load_cases, load_rules, lines
from scripts.strategic_positions import digest
from src.all_in.solvers.opensolver_client import checksum, settings
from scripts.validate_benchmark import DEFAULT_OUTPUT, read
from src.all_in.clients import DecisionClient, MockClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply
from src.all_in.scoring.aggregate import aggregate
from src.all_in.scoring.strategic import score_position


def fixture(key):
    street = "flop" if key.startswith("FL") else "preflop"
    return read(DEFAULT_OUTPUT / street / f"{key}.json")


def option(action, frequency, ev, amount=None):
    row = {"action": action, "frequency": frequency, "ev_chips": ev}
    if amount is not None:
        row["amount"] = amount
    return row


def score(text, strategy, case="PF-001"):
    ref = {"id": case, "strategy": strategy}
    return score_position(fixture(case), ref, Reply(text, None), load_rules())


MIXED = [option("fold", .05, -5), option("call", .40, -3),
         option("raise", .30, -1, 30), option("raise", .25, -4, 50)]


class StrategicScoringTests(unittest.TestCase):
    def test_frozen_manifest_and_reference_hash(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = root / "inputs.jsonl"
            refs = root / "references.jsonl"
            inputs.write_text(json.dumps({"id": "one", "turn": fixture("PF-001")}))
            refs.write_text(json.dumps({"id": "one", "strategy": MIXED}))
            hashes = dict(inputs_sha256=checksum(inputs), references_sha256=checksum(refs),
                          config_sha256=digest(settings()))
            public = root / "public.json"
            public.write_text(json.dumps(dict(hashes, positions=1, order_sha256=digest(["one"]))))
            (root / "manifest.json").write_text(json.dumps(dict(hashes, ordered_ids=["one"])))
            with patch("scripts.score_strategic.MANIFEST", public):
                self.assertEqual(list(load_cases(root)), ["one"])
                refs.write_text("{}")
                with self.assertRaisesRegex(ValueError, "hash mismatch"):
                    load_cases(root)

    def test_aggregate_sizes_and_negative_ev(self):
        small = score('{"action":"raise","amount":30}', MIXED)
        large = score('{"action":"raise","amount":50}', MIXED)
        self.assertEqual(small["outcome"], "preferred")
        self.assertEqual(large["outcome"], "preferred")
        self.assertEqual(small["action_frequency"], .55)
        self.assertEqual(small["ev"]["loss_bb"], 0)
        self.assertEqual(large["ev"]["loss_bb"], .3)
        self.assertEqual(large["ev"]["loss_pct_pot"], 20)
        self.assertEqual(score('{"action":"fold"}', MIXED)["outcome"], "supported")

    def test_ties_and_support_cutoff(self):
        for fold, expected in ((0., "unsupported"), (.000001, "unsupported"),
                               (.04999, "unsupported"), (.05, "supported")):
            strategy = [option("fold", fold, -5), option("call", .5-fold/2, 1),
                        option("raise", .5-fold/2, 1, 30)]
            self.assertEqual(score('{"action":"fold"}', strategy)["outcome"], expected)
            tied = score('{"action":"raise","amount":30}', strategy)
            self.assertEqual(tied["reference_action"], "call")
            self.assertTrue(tied["preferred"] and tied["supported"])
        for gap, expected in ((.00009, True), (.00011, False)):
            strategy = [option("fold", 0, 0), option("call", .5 + gap/2, 1),
                        option("raise", .5 - gap/2, 1, 30)]
            self.assertEqual(score('{"action":"raise","amount":30}', strategy)["preferred"], expected)

    def test_linear_loss_and_unavailable(self):
        mid = score('{"action":"raise","amount":40}', MIXED)
        self.assertEqual(mid["ev"], {"method": "linear", "bracket": [30, 50],
                                     "ev_chips": -2.5, "loss_bb": .15, "loss_pct_pot": 10})
        for amount in (20, 430):
            result = score(json.dumps({"action": "raise", "amount": amount}), MIXED)
            self.assertIsNone(result["ev"]["loss_bb"])
            self.assertEqual(result["ev"]["method"], "unavailable")
            self.assertTrue(result["preferred"])
        bets = [option("check", .3, 5), option("bet", .4, 7, 10), option("bet", .3, 3, 30)]
        self.assertEqual(score('{"action":"bet","amount":15}', bets, "FL-001")["ev"]["ev_chips"], 6)

    def test_short_all_ins(self):
        for key, move, strategy in [
            ("PF-023", {"action": "call"}, [option("fold", .2, -10), option("call", .8, 0)]),
            ("PF-024", {"action": "raise", "amount": 70},
             [option("call", .2, 0), option("fold", .1, -23), option("raise", .7, 2, 70)]),
            ("FL-001", {"action": "bet", "amount": 975},
             [option("check", .1, 3), option("bet", .9, 4, 975)])]:
            row = score(json.dumps(move), strategy, key)
            self.assertTrue(row["all_in"])
            self.assertEqual(row["reference_action"], move["action"])
            self.assertEqual(row["ev"]["method"], "direct")

    def test_invalid_replies(self):
        for raw, reason in [('no', "invalid_json"), ('{"action":"all_in"}', "invalid_schema"),
                            ('{"action":"check"}', "unavailable_action"),
                            ('{"action":"raise","amount":19}', "illegal_amount"),
                            ('{"action":"raise","amount":431}', "illegal_amount")]:
            row = score(raw, MIXED)
            self.assertEqual((row["outcome"], row["reason"]), ("invalid", reason))
            self.assertFalse(row["preferred"] or row["supported"])
            self.assertIsNone(row["ev"])

    def test_denominators_exclusions_and_empty_groups(self):
        rows = [score(text, MIXED) for text in ('{"action":"raise","amount":30}',
                '{"action":"call"}', '{"action":"raise","amount":40}',
                '{"action":"raise","amount":20}', 'invalid')]
        ref = {"id": "pending", "strategy": MIXED}
        rows.append(score_position(fixture("PF-001"), ref, None, load_rules()))
        rules = dict(load_rules(), excluded_references={"excluded": "unusable"})
        rows.append(score_position(fixture("PF-001"), {"id": "excluded"}, None, rules))
        report = aggregate(rows, ["43", "100"])
        overall = report["overall"]
        self.assertEqual(overall["preferred"], {"hits": 3, "of_legal": .75, "of_evaluated": .6})
        self.assertEqual(overall["supported"]["of_evaluated"], .8)
        self.assertEqual(overall["ev_coverage"], {"available": 3, "unavailable": 1,
                                                  "of_legal": .75, "of_evaluated": .6})
        self.assertEqual(overall["direct"]["count"], 2)
        self.assertEqual(overall["linear"]["count"], 1)
        self.assertAlmostEqual(overall["combined"]["loss_bb"]["mean"], .35/3)
        self.assertEqual(overall["combined"]["loss_bb"]["median"], .15)
        self.assertEqual(overall["combined"]["loss_bb"]["p95"], .2)
        self.assertIsNone(report["by_street"]["river"]["preferred"]["of_legal"])
        self.assertIsNone(report["by_reference_action"]["fold"]["combined"]["loss_bb"])
        self.assertFalse(report["complete"])
        self.assertEqual(report["pending_ids"], ["pending"])
        self.assertEqual(report["excluded_ids"], {"excluded": "unusable"})

    def test_offline_input_integrity(self):
        cases = {"one": (fixture("PF-001"), {"id": "one", "strategy": MIXED})}
        entry = {"id": "one", "raw_reply": '{"action":"call"}'}
        for records in ([entry, entry], [dict(entry, id="other")], [dict(entry, input_sha256="bad")]):
            with self.assertRaises(ValueError):
                first_replies(records, cases)
        rows, report = evaluate(cases, [entry])
        self.assertEqual(rows[0]["outcome"], "supported")
        self.assertTrue(report["complete"])

    def test_interrupted_journal_resume_and_first_reply(self):
        turn = fixture("PF-001")
        cases = {"one": (turn, {"id": "one", "strategy": MIXED})}
        cfg = replace(Settings.load(), retry_delay_seconds=0, spending_limit_usd="5.00")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "test.jsonl"
            transport = MockClient([Reply(None, None, "network_error"),
                                    Reply("bad", Usage(1, 1)), Reply('{"action":"call"}', Usage(1, 1))])
            with DecisionClient(transport, run_id="test", log_dir=root, settings=cfg) as client:
                client.decide(turn, decision_id="one")
            rows, report = evaluate(cases, lines(path))
            self.assertEqual(rows[0]["outcome"], "pending")
            self.assertEqual(report["overall"]["evaluated"], 0)
            self.assertFalse(report["complete"])
            with DecisionClient(transport, run_id="test", log_dir=root, settings=cfg) as client:
                client.decide(turn, decision_id="one", technical_retries=2)
            records = lines(path)
            self.assertEqual(transport.calls, 3)
            self.assertEqual(len({r["input"] for r in records if r["event"] == "start"}), 1)
            self.assertEqual(records[-1]["status"], "valid")
            rows, report = evaluate(cases, records)
            self.assertTrue(report["complete"])
            self.assertEqual(rows[0]["reason"], "invalid_json")
            self.assertEqual(report["overall"]["evaluated"], 1)
            records[-1]["input_sha256"] = "bad"
            with self.assertRaises(ValueError):
                first_replies(records, cases)

    def test_timeout_then_completed_reply(self):
        turn = fixture("PF-001")
        cases = {"one": (turn, {"id": "one", "strategy": MIXED})}
        cfg = replace(Settings.load(), retry_delay_seconds=0, spending_limit_usd="5.00")
        transport = MockClient([Reply(None, None, "timeout"), Reply('{"action":"call"}', Usage(1, 1))])
        with TemporaryDirectory() as directory:
            with DecisionClient(transport, run_id="test", log_dir=Path(directory), settings=cfg) as client:
                client.decide(turn, decision_id="one", technical_retries=1)
            records = lines(Path(directory) / "test.jsonl")
            rows, summary = evaluate(cases, records)
            self.assertEqual(transport.calls, 2)
            self.assertEqual(rows[0]["outcome"], "supported")
            self.assertEqual(summary["overall"]["evaluated"], 1)
            self.assertEqual(summary["pending_ids"], [])

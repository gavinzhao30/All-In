"""Exercise the match loop at request, model and settlement boundaries."""

import json
import tempfile
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from src.all_in.clients import MockClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply

if find_spec("pokerkit"):
    from src.all_in.slumbot.client import NotSent, SlumbotClient, SlumbotError
    from src.all_in.slumbot.journal import Journal
    from src.all_in.slumbot.runner import run
    from src.all_in.slumbot.scoring import load_hands, score


def reply(action, pos=0, **fields):
    return {"action": action, "client_pos": pos, "hole_cards": ["Ac", "Ks"],
            "board": [], **fields}


class Server:
    mode = "mock"

    def __init__(self, *messages):
        self.messages = iter(messages)
        self.calls = []

    def request(self, token, increment):
        self.calls.append((token, increment))
        item = next(self.messages)
        if isinstance(item, BaseException):
            raise item
        return item


@unittest.skipUnless(find_spec("pokerkit"), "requires PokerKit")
class RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "offline"
        self.model = MockClient()
        self.settings = replace(Settings.load(), spending_limit_usd="10", retry_delay_seconds=0)
        self.first = reply("b300", token="private-token")
        self.fold = reply("f", token="private-token", winnings=50)
        guard = patch("socket.create_connection", side_effect=AssertionError("unexpected network"))
        guard.start()
        self.addCleanup(guard.stop)

    def play(self, server, count=1):
        return run(self.folder, server, self.model, self.settings, stop_after=count)

    def rows(self):
        return list(load_hands(self.folder / "hands.jsonl"))

    def test_full_history_rotation_and_scoring(self):
        server = Server(*([self.fold] * 49), self.first,
                        reply("b300b517f", winnings=300, token="rotated", bot_hole_cards=["9s","7c"]),
                        reply("", 1), reply("f", 1, winnings=-50))
        self.model = MockClient([Reply('{"action":"raise","amount":517}', Usage(300, 5, 12)),
                                 Reply('{"action":"fold"}', Usage(30, 4))])
        result = self.play(server, 51)
        self.assertEqual(result["completed"], 51)
        self.assertEqual(result["decisions"], 2)
        self.assertEqual(result["tokens"]["cached_tokens"], 12)
        self.assertEqual(server.calls[-3:], [("private-token", "b517"), ("rotated", None),
                                             ("rotated", "f")])
        entries = list(load_hands(self.folder / "offline.jsonl"))
        turns = [json.loads(r["input"]) for r in entries if r["event"] == "start"]
        self.assertEqual([len(t["match_history"]) for t in turns], [49, 0])
        self.assertEqual(entries[2]["raw_reply"], '{"action":"raise","amount":517}')
        self.assertEqual(len(entries[2]["input_sha256"]), 64)
        for file in self.folder.glob("*.json*"):
            self.assertNotRegex(file.read_text(), "private-token|rotated|9s")
        report = score(self.rows())
        self.assertEqual(report["overall"]["net_chips"], 2700)
        self.assertEqual(report["by_seat"]["BTN"]["net_chips"], -50)
        self.assertEqual(report["by_seat"]["BB"]["hands"], 50)
        self.play(Server(), 51)
        self.assertEqual(self.model.calls, 2)
        self.assertEqual(len(self.rows()), 51)

    def test_transient_retry_and_multistreet_restart(self):
        self.model = MockClient([Reply(None, None, "rate_limited"), Reply(None, None, "timeout"),
                                 Reply('{"action":"call"}', Usage(30, 4)),
                                 Reply('{"action":"fold"}', Usage(50, 6))])
        flop = {"board": ["3s", "5h", "8d"]}
        s = Server(reply("", 1, token="token"), reply("ck/b137", 1, **flop), NotSent())
        self.assertEqual(self.play(s)["stop_reason"], "connection_failed")
        logs = list(load_hands(self.folder / "offline.jsonl"))
        starts = [r["input"] for r in logs if r["event"] == "start"]
        self.assertEqual(len(set(starts[:3])), 1)
        self.assertEqual(len(starts), 4)
        resumed = Server(reply("ck/b137f", 1, winnings=-100, **flop))
        self.assertEqual(self.play(resumed)["completed"], 1)
        self.assertEqual(resumed.calls, [("token", "f")])
        self.assertEqual(self.model.calls, 4)
        self.assertEqual(self.rows()[0]["net_chips"], -100)

    def test_confirm_access_before_retrying_denial(self):
        self.model = MockClient([Reply(None, None, "http_403"),
                                 Reply('{"action":"fold"}', Usage(30, 2))])
        checks = []
        def verify(model):
            checks.append(model)
            return True
        self.model.has_access = verify
        server = Server(self.first, reply("b300f", winnings=-100))
        with patch("time.sleep"):
            self.assertEqual(self.play(server)["completed"], 1)
        self.assertEqual(checks, [self.settings.model])
        self.assertEqual(server.calls, [(None, None), ("private-token", "f")])

    def test_uncertain_wager_and_repeated_response_pause(self):
        for name, response in [("lost", TimeoutError()), ("repeated", self.first)]:
            with self.subTest(name=name):
                self.folder = self.folder.parent / name
                server = Server(self.first, response)
                self.assertEqual(self.play(server)["completed"], 0)
                self.assertEqual(self.play(server)["stop_reason"], "unconfirmed_slumbot_request")
                self.assertEqual(len(server.calls), 2)
                self.assertEqual(score(self.rows())["unresolved"], 1)

    def test_retire_uncertain_action_and_deal_fresh(self):
        self.model = MockClient([Reply('{"action":"call"}', Usage(10, 3)),
                                 Reply('{"action":"fold"}', Usage(10, 3))])
        original = Server(self.fold, self.first, TimeoutError())
        self.assertEqual(self.play(original, 2)["stop_reason"], "unconfirmed_slumbot_request")
        new = Server(dict(self.first, token="new"), reply("b300f", winnings=-100))
        result = run(self.folder, new, self.model, self.settings, stop_after=2, retire_unconfirmed=3)
        self.assertEqual(new.calls, [(None, None), ("new", "f")])
        self.assertEqual(result["completed"], 2)
        self.assertEqual(self.rows()[1]["net_chips"], -100)
        self.assertEqual(self.play(Server(), 2)["completed"], 2)
        events = list(load_hands(self.folder / "messages.jsonl"))
        self.assertEqual([r["request_id"] for r in events if "excluded_attempt" in r], [2, 3])
        self.assertEqual(events[-1]["decision_id"], "s1-h2-a3-deal2")

    def test_duplicate_terminal_and_inconsistent_server_totals(self):
        first = dict(self.fold, session_num_hands=1, session_total=50)
        for name, second in [("duplicate", first), ("total", dict(first, session_num_hands=2))]:
            self.folder = self.folder.parent / name
            server = Server(first, second)
            result = self.play(server, 2)
            self.assertEqual(result["completed"], 1)
            self.assertEqual(score(self.rows())["overall"]["net_chips"], 50)
            self.assertEqual(self.model.calls, 0)

    def test_crash_after_model_result_reuses_decision(self):
        server = Server(self.first)
        self.model = MockClient([Reply('{"action":"fold"}', Usage(30, 5))])
        original = Journal.begin

        def interrupt(journal, index, decision, action):
            if action:
                raise KeyboardInterrupt()
            return original(journal, index, decision, action)

        with patch.object(Journal, "begin", interrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.play(server)
        resumed = Server(reply("b300f", winnings=-100))
        self.assertEqual(self.play(resumed)["completed"], 1)
        self.assertEqual(self.model.calls, 1)
        self.assertEqual(resumed.calls, [("private-token", "f")])

    def test_model_request_interruption(self):
        with patch.object(self.model, "send", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                self.play(Server(self.first))
        self.assertEqual(self.play(Server())["stop_reason"], "unresolved")
        self.assertEqual(self.model.calls, 0)

    def test_preflight_blocks_and_illegal_model_action(self):
        for reason, changes in [("context_overflow", {"context_tokens": 50}),
                                ("budget_exceeded", {"spending_limit_usd": "0"}),
                                ("unavailable_action", {})]:
            self.folder = self.folder.parent / reason
            self.settings = replace(Settings.load(), **changes)
            if not changes:
                self.settings = replace(self.settings, spending_limit_usd="2")
            self.model = MockClient([Reply('{"action":"check"}', Usage(5, 5))])
            server = Server(self.first)
            self.assertEqual(self.play(server)["stop_reason"], reason)
            self.assertEqual(len(server.calls), 1)
            self.assertEqual(self.model.calls, int(not changes))

    def test_https_requests_and_safe_retries(self):
        with patch("http.client.HTTPSConnection") as connect, patch("time.sleep"):
            conn = connect.return_value
            conn.connect.side_effect = [OSError(), None, None]
            response = conn.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"token":"a"}'
            client = SlumbotClient()
            client.request(None, None)
            self.assertEqual(conn.request.call_args.args[1:3], ("/api/new_hand", "{}"))
            response.status = 429
            with self.assertRaises(SlumbotError):
                client.request("a", "b513")
            self.assertEqual(conn.request.call_count, 2)
            self.assertEqual(conn.request.call_args.args[1], "/api/act")
            self.assertEqual(json.loads(conn.request.call_args.args[2]), {"token":"a", "incr":"b513"})

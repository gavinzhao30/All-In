"""Offline Slumbot v1 examples. No sockets, credentials or model requests."""

import json
import tempfile
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path

from jsonschema import ValidationError

from scripts.validate_history import validate_turn
from src.all_in.clients import DecisionClient, MockClient, Settings
from src.all_in.clients.budget import Usage
from src.all_in.clients.openai_client import Reply

if find_spec("pokerkit"):
    from src.all_in.slumbot import STACK, Session, decode


BOARD = ["2d", "3c", "4h", "9d", "Js"]


def message(action, seat=0, **fields):
    length = (0, 3, 4, 5)[action.count("/")]
    return {"client_pos": seat, "hole_cards": ["As", "Ac"], "action": action,
            "board": BOARD[:length], **fields}


@unittest.skipUnless(find_spec("pokerkit"), "requires PokerKit")
class SlumbotTests(unittest.TestCase):
    def test_button_raise_and_fold(self):
        path = Path(__file__).parent / "fixtures/slumbot/raise_and_fold.json"
        start, reraise, end = json.loads(path.read_text(encoding="utf-8"))
        session = Session()
        first = session.receive(1, start)
        self.assertEqual(first["player"]["position"], "BTN")
        self.assertEqual(first["table"]["pot"], 150)
        self.assertEqual(first["legal_actions"]["call_cost"], 50)
        self.assertEqual(first["legal_actions"]["min_raise_amount"], 200)
        self.assertEqual(session.encode({"action": "raise", "amount": 250}), "b250")
        turn = session.receive(1, reraise)
        self.assertEqual(turn["legal_actions"]["min_raise_amount"], 1250)
        self.assertEqual(turn["legal_actions"]["call_cost"], 500)
        self.assertEqual(session.encode({"action": "fold"}), "f")
        hand = session.receive(1, end)
        self.assertEqual(hand["result"], {"player_net": -250, "winner": "opponent",
                                         "showdown": False, "final_pot": 500})
        self.assertNotIn("revealed_hole_cards", hand["opponent"])
        self.assertEqual(hand["opponent"]["ending_stack"], 20250)
        with self.assertRaises(ValueError):
            session.receive(1, end)
        self.assertEqual(session.history, [hand])

    def test_big_blind_credits_and_sizes(self):
        session = Session()
        turn = session.receive(1, message("b300"))
        self.assertEqual(turn["table"]["pot"], 400)
        self.assertEqual(turn["player"]["remaining_stack"], 19900)
        self.assertEqual(turn["legal_actions"]["call_cost"], 200)
        self.assertEqual(turn["legal_actions"]["min_raise_amount"], 500)
        self.assertEqual(turn["legal_actions"]["max_raise_amount"], 20000)
        turn["legal_actions"]["min_raise_amount"] = 301
        for move in [{"action": "check"}, {"action": "bet", "amount": 500},
                     {"action": "raise", "amount": 499}, {"action": "raise", "amount": 20001},
                     {"action": "raise", "amount": 500.0}, {"action": "call", "amount": 200}]:
            with self.subTest(move=move), self.assertRaises((ValueError, ValidationError)):
                session.encode(move)
        self.assertEqual(session.encode({"action": "raise", "amount": 500}), "b500")
        turn = session.receive(1, message("b300b500b1137", old_action="b300"))
        self.assertEqual(turn["player"]["remaining_stack"], 19500)
        self.assertEqual(turn["legal_actions"]["min_raise_amount"], 1774)

    def test_street_totals_and_turn_order(self):
        s = Session()
        s.receive(1, message("c"))
        self.assertEqual(s.encode({"action": "check"}), "k")
        flop = s.receive(1, message("ck/"))
        self.assertEqual(flop["legal_actions"]["min_bet_amount"], 100)
        self.assertEqual(flop["legal_actions"]["max_bet_amount"], 19900)
        self.assertEqual(s.encode({"action": "bet", "amount": 137}), "b137")
        turn = s.receive(1, message("ck/b137c/"))
        self.assertEqual(turn["table"], {"street": "turn", "pot": 474, "community_cards": BOARD[:4]})
        self.assertEqual(turn["player"]["committed_this_street"], 0)
        self.assertEqual(turn["player"]["committed_this_hand"], 237)
        s.encode({"action": "check"})
        river = s.receive(1, message("ck/b137c/kk/"))
        self.assertEqual(river["legal_actions"]["max_bet_amount"], 19763)
        s.encode({"action": "check"})
        facing = s.receive(1, message("ck/b137c/kk/kb351"))
        self.assertEqual(facing["table"]["pot"], 825)
        self.assertEqual(facing["legal_actions"]["min_raise_amount"], 702)
        self.assertEqual(s.encode({"action": "call"}), "c")
        hand = s.receive(1, message("ck/b137c/kk/kb351c", winnings=588, bot_hole_cards=["Kh", "Kd"]))
        self.assertEqual(hand["opponent"]["revealed_hole_cards"], ["Kh", "Kd"])
        self.assertEqual(hand["result"]["final_pot"], 1176)

    def test_split_and_called_shoves(self):
        split = decode(message("ck/kk/kk/kk", winnings=0, bot_hole_cards=["Ad", "Ah"]))
        self.assertEqual(split["result"]["winner"], "split")
        self.assertEqual(split["result"]["final_pot"], 200)
        for action in ("b20000c", "b20000c///", "ck/b19900c//", "b300c/kk/b19700c/"):
            hand = decode(message(action, board=BOARD, winnings=-20000, bot_hole_cards=["5h", "6s"]))
            self.assertEqual(hand["player"]["ending_stack"], 0)
            self.assertEqual(hand["result"]["final_pot"], 40000)
        turn = decode(message("b300b19765b20000"))
        self.assertEqual(turn["legal_actions"]["available"], ["fold", "call"])
        self.assertTrue(turn["legal_actions"]["call_is_all_in"])
        self.assertEqual(turn["legal_actions"]["call_cost"], 235)
        self.assertEqual(decode(message("b19765"))["legal_actions"]["min_raise_amount"], 20000)

    def test_bust_then_reset_through_shared_client(self):
        s = Session()
        s.receive(1, message("", 1))
        self.assertEqual(s.encode({"action": "raise", "amount": 20000}), "b20000")
        s.receive(1, message("b20000c///", 1, winnings=-20000))
        turn = s.receive(2, message("b300"))
        self.assertEqual(turn["match_history"][0]["player"]["ending_stack"], 0)
        self.assertEqual(turn["player"]["starting_stack"], 20000)
        with self.assertRaisesRegex(ValueError, "carry over"):
            validate_turn(turn)
        with tempfile.TemporaryDirectory() as root:
            fake = MockClient([Reply('{"action":"raise","amount":500}', Usage(10, 2))])
            settings = replace(Settings.load(), spending_limit_usd="1.00")
            with DecisionClient(fake, run_id="test", settings=settings, log_dir=Path(root),
                                reset_stack=STACK) as client:
                result = client.decide(turn, decision_id="d1", match_id="s1")
            self.assertEqual(result["chips_added"], 400)
            self.assertEqual(s.encode(result["action"]), "b500")
        turn["player"]["starting_stack"] = 19999
        with self.assertRaisesRegex(ValueError, "fresh stacks"):
            validate_turn(turn, reset_stack=STACK)

    def test_full_session_no_decision_folds_and_privacy(self):
        session = Session()
        for n in range(1, 100):
            hand = session.receive(n, message("f", winnings=50, bot_hole_cards=["Kh", "Ks"]))
            self.assertEqual(hand["player"]["ending_stack"], 20050)
            self.assertEqual(hand["result"]["final_pot"], 100)
        turn = session.receive(100, message("b300", token="secret", bot_hole_cards=["Kh", "Ks"],
                                           baseline_winnings=123, session_total=1200))
        self.assertEqual([h["hand_number"] for h in turn["match_history"]], list(range(1, 100)))
        for private in ("secret", "Kh", "Ks", "winnings", "session_total"):
            self.assertNotIn(private, json.dumps(turn))
        session.encode({"action": "fold"})
        session.receive(100, message("b300f", winnings=-100))
        with self.assertRaises(ValueError):
            session.receive(101, message("f", winnings=50))
        self.assertEqual(Session().receive(1, message("c"))["match_history"], [])

    def test_reject_changed_or_unconfirmed_moves(self):
        s = Session()
        with self.assertRaises(ValueError):
            s.receive(1, message("ck/"))
        s.receive(1, message("c"))
        s.encode({"action": "check"})
        with self.assertRaises(ValueError):
            s.encode({"action": "check"})
        s.receive(1, message("ck/"))
        s.encode({"action": "bet", "amount": 100})
        for invalid in [message("ck/b1000f", winnings=100), message("ck/b100f", winnings=100,
                        board=["6c", "7s", "8h"]), message("ck/b100f", winnings=100, old_action="c"),
                        message("ck/b100f", winnings=100, hole_cards=["Kd", "Ks"])]:
            with self.assertRaises(ValueError):
                s.receive(1, invalid)
        self.assertEqual(s.history, [])
        s.receive(1, message("ck/b100f", winnings=100))

    def test_reject_bad_snapshots(self):
        cases = [
            {}, message("b300", seat=True), message("c", error_msg="server"),
            message("b300", seat=1), message("ck/k", seat=0), message("b300", winnings=0),
            message("b300", hole_cards=["Th", "Th"]), message("ck/", board=["As", "9s", "3h"]),
            message("ck/", board=["3x", "2c", "2s"]), message("b300", board=BOARD),
            message("b300", old_action="b30"), message("ck/kk/kk/kk", winnings=100,
                    bot_hole_cards=["5d", "6s"]), message("b300f", winnings=100),
            message("b300f", winnings=-300), message("b300f", winnings=False),
            message("ck/b100c//", winnings=100), message("b300c", board=BOARD, winnings=300),
        ]
        for action in ("f", "b", "x", "b-100", "b200.1", "b20001", "b300b400", "cf",
                       "k", "c/", "ck/b1", "b300ff", "ck/c", "ck//", "ck/kk/kk/kk"):
            cases.append(message(action))
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                decode(case)

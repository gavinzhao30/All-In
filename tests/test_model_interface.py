"""End-to-end checks for saved turn inputs and model responses, in chips."""

import unittest
from copy import deepcopy
from pathlib import Path

from scripts.validate_action import chips_added
from scripts.validate_history import parse_json


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load_example(path: str) -> dict:
    return parse_json((EXAMPLES / path).read_text(encoding="utf-8"))


class ModelInterfaceTests(unittest.TestCase):
    def test_flop_call_matches_the_later_hand_record(self):
        turn = load_example("turn-input/flop-facing-bet.json")
        reply = load_example("action-response/valid/call.json")
        settled = load_example("turn-input/match-hand-3.json")["match_history"][0]
        added = chips_added(turn, reply)

        # This is the final chip movement before the check-down and payout.
        index = len(turn["action_history"])
        next_event = settled["action_history"][index]
        self.assertEqual(next_event, {"actor": "player", "street": "flop", **reply})
        self.assertTrue(all(e["action"] == "check" for e in settled["action_history"][index + 1:]))
        pot = turn["table"]["pot"] + added
        self.assertEqual((added, pot), (30, 120))
        self.assertEqual(pot, settled["result"]["final_pot"])
        self.assertEqual(settled["result"]["winner"], "player")
        player = turn["player"]["remaining_stack"] - added + pot
        opponent = turn["opponent"]["remaining_stack"]
        self.assertEqual((player, opponent), (1060, 940))
        self.assertEqual(player, settled["player"]["ending_stack"])
        self.assertEqual(opponent, settled["opponent"]["ending_stack"])

    def test_raise_with_history_preserves_all_chips(self):
        turn = load_example("turn-input/match-hand-3.json")
        reply = load_example("action-response/valid/raise.json")
        original = deepcopy(turn)
        added = chips_added(turn, reply)
        self.assertEqual(turn, original)
        self.assertEqual(added, 110)
        self.assertEqual(turn["player"]["committed_this_street"] + added, reply["amount"])

        # Before the opponent responds there is no payout or refund.
        pot = turn["table"]["pot"] + added
        player = turn["player"]["remaining_stack"] - added
        opponent = turn["opponent"]["remaining_stack"]
        self.assertEqual((pot, player, opponent), (240, 940, 820))
        first = turn["match_history"][0]
        starting_total = first["player"]["starting_stack"] + first["opponent"]["starting_stack"]
        self.assertEqual(pot + player + opponent, starting_total)

    def test_legal_raise_cannot_bypass_incomplete_history(self):
        turn = load_example("turn-input/match-hand-3.json")
        reply = load_example("action-response/valid/raise.json")
        del turn["match_history"][0]
        with self.assertRaisesRegex(ValueError, "every hand"):
            chips_added(turn, reply)

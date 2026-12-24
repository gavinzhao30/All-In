"""Full-match visibility and continuity at a single player's decision."""

import unittest
from copy import deepcopy
from pathlib import Path

from jsonschema import ValidationError

from scripts.validate_history import build_turn, parse_json, validate_turn


def turn_input(name: str) -> dict:
    path = Path(__file__).resolve().parents[1] / "examples" / "turn-input" / f"{name}.json"
    return parse_json(path.read_text(encoding="utf-8"))


class MatchHistoryTests(unittest.TestCase):
    def setUp(self):
        self.start = turn_input("match-start")
        self.turn = turn_input("match-hand-3")
        self.first, self.second = self.turn["match_history"]

    def test_saved_snapshots_share_the_same_first_hand(self):
        flop = turn_input("flop-facing-bet")
        for turn in (self.start, flop, self.turn):
            validate_turn(turn)
        self.assertEqual(self.start["match_history"], [])
        self.assertEqual(self.start["action_history"], self.first["action_history"][:2])
        self.assertEqual(flop["action_history"], self.first["action_history"][:5])
        self.assertEqual(flop["table"]["community_cards"], self.first["community_cards"][:3])
        self.assertEqual(self.first["opponent"]["revealed_hole_cards"], ["Kc", "Qc"])
        self.assertNotIn("revealed_hole_cards", self.second["opponent"])
        self.assertEqual(self.second["community_cards"], [])
        self.assertEqual(self.second["result"]["final_pot"], 60)

    def test_private_replay_and_later_events_cannot_change_a_saved_decision(self):
        replay = [
            {"visible": self.first, "private": {"deck": ["4d", "Jh"]}},
            {"visible": self.second, "private": {"opponent_cards": ["2c", "3h"]}},
        ]
        decision = deepcopy(self.turn)
        del decision["match_history"]
        snapshot = build_turn(decision, replay)
        self.assertEqual(snapshot, self.turn)
        replay[1]["private"]["opponent_cards"] = ["Qc", "Jc"]
        self.assertEqual(build_turn(decision, replay), snapshot)

        # Reviewing the flop from a finished match must still hide the runout.
        flop = turn_input("flop-facing-bet")
        early = deepcopy(flop)
        del early["match_history"]
        self.assertEqual(build_turn(early, replay), flop)
        replay[0]["visible"]["community_cards"].clear()
        decision["action_history"].clear()
        self.assertEqual(snapshot, turn_input("match-hand-3"))

    def test_fresh_match_has_no_history(self):
        decision = deepcopy(self.start)
        del decision["match_history"]
        self.assertEqual(build_turn(decision, []), self.start)
        self.start["match_history"] = [self.first]
        with self.assertRaises(ValidationError):
            validate_turn(self.start)

    def test_missing_duplicate_reversed_current_and_future_hands(self):
        for numbers in ([], [1], [2], [1, 1], [2, 1], [1, 3], [1, 4], [1, 2, 3]):
            turn = deepcopy(self.turn)
            turn["match_history"] = [
                dict(hand, hand_number=n)
                for n, hand in zip(numbers, [self.first, self.second, self.first])
            ]
            with self.subTest(numbers=numbers), self.assertRaises((ValueError, ValidationError)):
                validate_turn(turn)

    def test_folded_cards_and_non_observations_are_rejected(self):
        for obj, key, value in [
            (self.turn, "opponent_stats", {"vpip": 0.7}),
            (self.turn["opponent"], "hole_cards", ["Ac", "Ad"]),
            (self.first, "summary", "Usually calls"),
            (self.first["opponent"], "style", "aggressive"),
            (self.first["result"], "equity", 1),
            (self.first["action_history"][0], "suggested_action", "raise"),
            (self.second, "deck", ["3c"]),
            (self.second["opponent"], "hole_cards", ["Ac", "Ad"]),
            (self.second["opponent"], "revealed_hole_cards", ["Ac", "Ad"]),
        ]:
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(ValidationError):
                validate_turn(self.turn)
            del obj[key]

    def test_mucked_showdown_stays_hidden(self):
        del self.first["opponent"]["revealed_hole_cards"]
        validate_turn(self.turn)

    def test_short_all_in_runout_and_split_pot(self):
        # The smaller stack calls all-in. No more actions are needed to see the board.
        first = self.first
        first["player"].update(starting_stack=1060, ending_stack=1060)
        first["opponent"]["starting_stack"] = 940
        first["action_history"] = first["action_history"][:4]
        first["action_history"][2]["amount"] = 1060
        first["community_cards"] = ["2d", "3d", "4d", "5d", "6d"]
        first["result"].update(winner="split", player_net=0, final_pot=1880)
        validate_turn(self.turn)
        first["result"]["final_pot"] = 2000
        with self.assertRaisesRegex(ValueError, "matched chips"):
            validate_turn(self.turn)

    def test_no_board_or_actions_after_a_fold(self):
        self.second["community_cards"] = ["As", "Ks", "Qs"]
        with self.assertRaisesRegex(ValueError, "fold"):
            validate_turn(self.turn)
        self.second["community_cards"] = []
        self.second["action_history"].append(
            {"street": "preflop", "actor": "player", "action": "check"}
        )
        with self.assertRaisesRegex(ValueError, "fold"):
            validate_turn(self.turn)

    def test_fold_cannot_be_disguised_as_a_showdown(self):
        self.second["result"]["showdown"] = True
        self.second["community_cards"] = ["As", "Ks", "Qs", "Js", "9s"]
        self.second["opponent"]["revealed_hole_cards"] = ["8s", "7s"]
        with self.assertRaises(ValidationError):
            validate_turn(self.turn)

    def test_invalid_cards_order_chips_and_results(self):
        for obj, key, value in [
            (self.first["opponent"], "revealed_hole_cards", ["As", "Qc"]),
            (self.second["action_history"][0], "amount", 6),
            (self.first["action_history"][4], "actor", "player"),
            (self.first["action_history"][7], "street", "river"),
            (self.first["result"], "final_pot", 119),
            (self.second["result"], "winner", "opponent"),
            (self.second["result"], "player_net", 90),
            (self.second["opponent"], "ending_stack", 911),
            (self.second["player"], "starting_stack", 1000),
            (self.turn["player"], "starting_stack", 1091),
            (self.turn["table"], "pot", 131),
            (self.turn["opponent"], "remaining_stack", 821),
        ]:
            original = obj[key]
            obj[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_turn(self.turn)
            obj[key] = original

    def test_button_must_alternate_even_if_both_positions_are_valid(self):
        self.turn["player"]["position"] = "BB"
        self.turn["opponent"]["position"] = "BTN"
        with self.assertRaisesRegex(ValueError, "button"):
            validate_turn(self.turn)

    def test_full_match_includes_the_first_and_every_intermediate_hand(self):
        # The button folds each time. Each pair restores the starting stacks.
        replay = []
        for number in range(1, 151):
            hand = deepcopy(self.first if number % 2 else self.second)
            hand["hand_number"] = number
            hand["community_cards"] = []
            hand["opponent"].pop("revealed_hole_cards", None)
            button = hand["action_history"][0]["actor"]
            hand["action_history"] = hand["action_history"][:2] + [
                {"street": "preflop", "actor": button, "action": "fold"}
            ]
            for seat in ("player", "opponent"):
                start = replay[-1]["visible"][seat]["ending_stack"] if replay else 1000
                change = -5 if seat == button else 5
                hand[seat].update(starting_stack=start, ending_stack=start + change)
            hand["result"] = {
                "winner": "opponent" if button == "player" else "player",
                "final_pot": 10,
                "player_net": -5 if button == "player" else 5,
                "showdown": False,
            }
            replay.append({"visible": hand})

        del self.start["match_history"]
        self.start["game"]["hand_number"] = 151
        snapshot = build_turn(self.start, replay)
        self.assertEqual(snapshot["match_history"], [record["visible"] for record in replay])
        with self.assertRaises(ValueError):
            build_turn(self.start, replay[1:])

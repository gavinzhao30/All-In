"""Exercise the saved response examples and the boundary between format and legality."""

import unittest
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from scripts.validate_action import RESPONSE, TURN, chips_added, parse_json


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def example(path: str) -> dict:
    return parse_json((EXAMPLES / f"{path}.json").read_text(encoding="utf-8"))


class ActionResponseTests(unittest.TestCase):
    def test_schemas(self):
        for validator in (TURN, RESPONSE):
            Draft202012Validator.check_schema(validator.schema)

    def test_saved_decisions(self):
        # Pot and stack immediately after committing chips, before any refunds or payout.
        cases = [
            ("flop-facing-bet", "fold", 0, 90, 970),
            ("flop-facing-bet", "call", 30, 120, 940),
            ("flop-facing-bet", "all-in-raise", 970, 1060, 0),
            ("flop-checked-to-player", "check", 0, 60, 970),
            ("flop-checked-to-player", "bet", 37, 97, 933),
            ("preflop-facing-three-bet", "raise", 110, 240, 850),
            ("preflop-short-call", "call", 50, 150, 0),
        ]
        for position, reply, expected, pot, stack in cases:
            with self.subTest(position=position, reply=reply):
                turn = example(f"turn-input/{position}")
                response = example(f"action-response/valid/{reply}")
                before = deepcopy(turn)
                added = chips_added(turn, response)
                self.assertEqual(turn, before)
                self.assertEqual(added, expected)
                self.assertEqual(turn["table"]["pot"] + added, pot)
                self.assertEqual(turn["player"]["remaining_stack"] - added, stack)

    def test_invalid_saved_responses(self):
        turn = example("turn-input/flop-facing-bet")
        before = deepcopy(turn)
        for name in ("missing-amount", "call-with-amount"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                chips_added(turn, example(f"action-response/invalid/{name}"))

        for name, reason in [
            ("unavailable-action", "unavailable"),
            ("raise-too-small", "outside the legal range"),
            ("raise-too-large", "outside the legal range"),
        ]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, reason):
                chips_added(turn, example(f"action-response/invalid/{name}"))
        self.assertEqual(turn, before)

    def test_single_action_without_metadata(self):
        for response in [
            {},
            [{"action": "call"}],
            {"action": "all_in"},
            {"action": "bet"},
            {"action": "raise", "raise_to": 90},
            {"action": "call", "reason": "pot odds"},
            {"action": "fold", "amount": None},
            {"action": "check", "amount": 1},
        ]:
            with self.subTest(response=response), self.assertRaises(ValidationError):
                RESPONSE.validate(response)

    def test_chip_amounts(self):
        for amount in (0, -1, 1.5, "60", True, None):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                RESPONSE.validate({"action": "raise", "amount": amount})

    def test_ambiguous_or_malformed_json(self):
        for text in [
            '{"action":"call","action":"fold"}',
            '{"action":"bet","amount":1,"amount":2}',
            '{"action":"raise","amount":1.00000000000000001}',
            '{"action":"call"} {}',
            '{"action":"raise","amount":NaN}',
            'I choose {"action":"check"}',
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_json(text)

    def test_inclusive_sizing_bounds(self):
        for position, action, minimum, maximum in [
            ("flop-checked-to-player", "bet", 10, 970),
            ("flop-facing-bet", "raise", 60, 970),
            ("preflop-facing-three-bet", "raise", 140, 1000),
        ]:
            turn = example(f"turn-input/{position}")
            prior = turn["player"]["committed_this_street"]
            for amount in (minimum, minimum + 1, maximum):
                with self.subTest(position=position, amount=amount):
                    added = chips_added(turn, {"action": action, "amount": amount})
                    self.assertEqual(added, amount - prior)
            for amount in (minimum - 1, maximum + 1):
                with self.subTest(position=position, amount=amount), self.assertRaises(ValueError):
                    chips_added(turn, {"action": action, "amount": amount})

    def test_short_all_in_is_the_only_legal_raise(self):
        turn = example("turn-input/flop-facing-bet")
        turn["player"].update(starting_stack=75, remaining_stack=45)
        turn["legal_actions"].update(min_raise_amount=45, max_raise_amount=45)
        self.assertEqual(chips_added(turn, {"action": "raise", "amount": 45}), 45)
        for amount in (44, 46, 60):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                chips_added(turn, {"action": "raise", "amount": amount})

    def test_exact_all_in_call(self):
        turn = example("turn-input/preflop-short-call")
        turn["player"].update(starting_stack=90, remaining_stack=80)
        turn["legal_actions"]["call_cost"] = 80
        self.assertEqual(chips_added(turn, {"action": "call"}), 80)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            chips_added(turn, {"action": "raise", "amount": 100})

    def test_inconsistent_chip_limits(self):
        turn = example("turn-input/preflop-short-call")
        turn["legal_actions"]["call_cost"] = 80
        with self.assertRaisesRegex(ValueError, "call cost"):
            chips_added(turn, {"action": "call"})
        turn = example("turn-input/flop-facing-bet")
        turn["legal_actions"]["max_raise_amount"] = 1000
        with self.assertRaisesRegex(ValueError, "remaining stack"):
            chips_added(turn, {"action": "raise", "amount": 1000})

    def test_inconsistent_all_in_flags(self):
        turn = example("turn-input/preflop-short-call")
        turn["legal_actions"].update(call_is_all_in=False, all_in_available=False)
        with self.assertRaisesRegex(ValueError, "all-in call flag"):
            chips_added(turn, {"action": "call"})
        turn = example("turn-input/flop-checked-to-player")
        turn["legal_actions"]["all_in_available"] = False
        with self.assertRaisesRegex(ValueError, "all-in is unavailable"):
            chips_added(turn, {"action": "bet", "amount": 970})

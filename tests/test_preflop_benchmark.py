"""Regression checks for the saved preflop benchmark and its evaluation boundary."""

import itertools
import json
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from math import comb
from pathlib import Path

from jsonschema import ValidationError

from scripts.generate_preflop import DEFAULT_OUTPUT, generate, write_json
from scripts.validate_action import chips_added
from scripts.validate_benchmark import (
    MANIFEST, aces_equity_floor, check_pairs, check_preflop, check_reference, validate_benchmark,
)


def position(number):
    path = DEFAULT_OUTPUT / "preflop" / f"PF-{number:03}.json"
    return json.loads(path.read_text(encoding="utf-8"))


class PreflopBenchmarkTests(unittest.TestCase):
    def test_saved_set(self):
        MANIFEST.check_schema(MANIFEST.schema)
        entries = validate_benchmark()
        self.assertEqual(len(entries), 25)
        self.assertEqual(Counter(e["scoring"] for e in entries),
                         {"legality_only": 24, "strategy": 1})
        self.assertTrue(all(e["evaluation_only"] for e in entries))
        self.assertEqual({e["id"] for e in entries if e["strategy_reference"]}, {"PF-025"})

    def test_reproduction_in_a_clean_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generate(root)
            outputs = list(root.rglob("*.json"))
            self.assertEqual(len(outputs), 26)
            for path in outputs:
                saved = DEFAULT_OUTPUT / path.relative_to(root)
                with self.subTest(path=path.name):
                    # Normalize checkout line endings on Windows.
                    self.assertEqual(path.read_text(encoding="utf-8"),
                                     saved.read_text(encoding="utf-8"))

    def test_opening_blinds_and_limp(self):
        turn = position(1)
        self.assertEqual(chips_added(turn, {"action": "call"}), 5)
        self.assertEqual(chips_added(turn, {"action": "raise", "amount": 37}), 32)
        limp = position(7)
        self.assertEqual(limp["legal_actions"]["available"], ["check", "raise"])
        self.assertEqual(chips_added(limp, {"action": "check"}), 0)
        self.assertEqual(chips_added(limp, {"action": "raise", "amount": 20}), 10)
        with self.assertRaises(ValueError):
            chips_added(limp, {"action": "bet", "amount": 20})

    def test_minimum_reraise_uses_the_last_increment(self):
        turn = position(19)  # 27 -> 95 -> 163, last increment 68
        self.assertEqual(turn["table"]["pot"], 258)
        self.assertEqual(chips_added(turn, {"action": "call"}), 68)
        self.assertEqual(chips_added(turn, {"action": "raise", "amount": 231}), 136)
        with self.assertRaises(ValueError):
            chips_added(turn, {"action": "raise", "amount": 230})
        turn["action_history"][-1]["amount"] = 162
        turn["opponent"].update(committed_this_street=162, committed_this_hand=162,
                                remaining_stack=1638)
        turn["table"]["pot"] = 257
        turn["legal_actions"].update(amount_to_match=67, call_cost=67)
        with self.assertRaisesRegex(ValueError, "undersized prior raise"):
            check_preflop(turn)

    def test_short_and_exact_calls_and_only_possible_raise(self):
        for number, gap, cost in [(23, 80, 40), (25, 11, 11)]:
            turn = position(number)
            legal = turn["legal_actions"]
            self.assertEqual(legal["amount_to_match"], gap)
            self.assertTrue(legal["call_is_all_in"])
            self.assertEqual(chips_added(turn, {"action": "call"}), cost)
            self.assertEqual(legal["available"], ["fold", "call"])
        turn = position(24)
        self.assertEqual(chips_added(turn, {"action": "raise", "amount": 70}), 47)
        for total in (69, 71, 87):
            with self.assertRaises(ValueError):
                chips_added(turn, {"action": "raise", "amount": total})

    def test_comparison_pairs(self):
        turns = {f"PF-{i:03}": position(i) for i in (9, 10, 14, 15)}
        check_pairs(turns)
        self.assertEqual([position(i)["legal_actions"]["call_cost"] for i in (9, 10)], [12, 31])
        frequent = turns["PF-014"]["match_history"]
        infrequent = turns["PF-015"]["match_history"]
        self.assertEqual(len(frequent), 12)
        for a, b in zip(frequent, infrequent, strict=True):
            for field in ("hand_number", "player", "opponent", "result"):
                self.assertEqual(a[field], b[field])
        for history, count in [(frequent, 5), (infrequent, 1)]:
            responses = [h["action_history"][3]["action"] for h in history
                         if h["player"]["position"] == "BTN"]
            self.assertEqual(len(responses), 6)
            self.assertEqual(responses.count("raise"), count)
        turns["PF-015"]["player"]["hole_cards"] = ["Ac", "Jd"]
        with self.assertRaisesRegex(ValueError, "history pair"):
            check_pairs(turns)

    def test_rejects_prompt_leakage_and_bad_limits(self):
        for field, value in (("strategy_reference", {}), ("id", "PF-014"),
                             ("opponent_stats", {"raises": 5}), ("evaluation_only", True)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                check_preflop(dict(position(14), **{field: value}))
        for field, value in (("min_raise_amount", 45), ("max_raise_amount", 900),
                             ("call_cost", 41), ("all_in_available", False)):
            turn = position(10)
            turn["legal_actions"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_preflop(turn)

    def test_detects_tampering_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generate(root)
            path = root / "preflop-manifest.json"
            original = json.loads(path.read_text(encoding="utf-8"))
            for change, error in [
                ({"id": "PF-002"}, ValueError),
                ({"evaluation_only": False}, ValidationError),
                ({"scoring": "strategy"}, ValidationError),
                ({"sha256": original["cases"][1]["sha256"]}, ValueError),
            ]:
                manifest = deepcopy(original)
                manifest["cases"][0].update(change)
                write_json(path, manifest)
                with self.subTest(change=change), self.assertRaises(error):
                    validate_benchmark(root)
            write_json(path, original)
            turn = position(1)
            turn["player"]["hole_cards"] = ["2s", "5h"]
            write_json(root / "preflop" / "PF-001.json", turn)
            with self.assertRaisesRegex(ValueError, "digest"):
                validate_benchmark(root)

    def test_strategy_bound_and_scope(self):
        # Enumerate suit assignments independently of the closed-form count.
        count = sum(max(Counter(suits).values()) <= 2
                    for suits in itertools.product("cdhs", repeat=5))
        self.assertEqual(count, 600)
        floor = aces_equity_floor()
        self.assertEqual(floor, Fraction(184 * count, comb(48, 5)))
        self.assertGreater(floor, Fraction(11, 240))
        path = DEFAULT_OUTPUT / "preflop-manifest.json"
        entry = json.loads(path.read_text(encoding="utf-8"))["cases"][-1]
        turn = position(25)
        turn["player"]["hole_cards"] = ["Ks", "Kh"]
        with self.assertRaisesRegex(ValueError, "assumptions"):
            check_reference(entry, turn)
        entry["strategy_reference"]["frequencies"] = {"call": 0, "fold": 1}
        with self.assertRaisesRegex(ValueError, "incorrect reference"):
            check_reference(entry, position(25))

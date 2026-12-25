"""Regression tests for the 75 postflop decisions and the complete frozen baseline."""

import itertools
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from shutil import copytree

from jsonschema import ValidationError

from scripts.generate_preflop import DEFAULT_OUTPUT, digest, write_json
from scripts.postflop_cases import PAIRS, SPOTS
from scripts.validate_action import chips_added
from scripts.validate_benchmark import validate_complete
from scripts.validate_postflop import MANIFEST, check_pairs, check_proof, check_turn, read


def position(key):
    street = {"FL": "flop", "TN": "turn", "RV": "river"}[key[:2]]
    return read(DEFAULT_OUTPUT / street / f"{key}.json")


class PostflopTests(unittest.TestCase):
    def test_frozen_set(self):
        MANIFEST.check_schema(MANIFEST.schema)
        entries = validate_complete()
        self.assertEqual(len(entries), 100)
        self.assertTrue(all(e["evaluation_only"] for e in entries))
        self.assertEqual(Counter(e["id"][:2] for e in entries),
                         {"PF": 25, "FL": 25, "TN": 25, "RV": 25})
        self.assertEqual(Counter(e["scoring"] for e in entries),
                         {"legality_only": 89, "strategy": 11})
        self.assertEqual(list(Counter(e["category"] for e in entries[25:]).values()), [5] * 15)
        self.assertEqual(Counter(e["method"] for e in entries[25:]),
                         {"seeded": 45, "designed": 18, "paired": 12})

    def test_visible_card_and_event_boundaries(self):
        for spot in SPOTS:
            # Check all candidate card choices, even those not picked by this seed.
            for choice in spot.cards.split("|"):
                visible = choice.split() + spot.board.split()
                self.assertEqual(len(visible), len(set(visible)), spot.id)
        turn = position("TN-001")
        turn["table"]["community_cards"][3] = turn["player"]["hole_cards"][0]
        with self.assertRaisesRegex(ValueError, "visible card"):
            check_turn(turn)
        for field in ("hole_cards", "vpip", "style"):
            turn = position("RV-025")
            turn["opponent"][field] = ["Th", "Tc"]
            with self.assertRaises(ValidationError):
                check_turn(turn)
        for field in ("id", "comparison", "strategy_reference", "evaluation_only"):
            with self.assertRaises(ValidationError):
                check_turn(dict(position("RV-001"), **{field: "leak"}))
        turn = position("FL-001")
        turn["table"]["community_cards"].append("3c")
        with self.assertRaises(ValidationError):
            check_turn(turn)

    def test_order_pot_and_limits(self):
        for field in ("actor", "pot", "min_raise_amount", "max_raise_amount", "call_cost"):
            turn = position("RV-015")
            if field == "actor":
                turn["action_history"][-1]["actor"] = "player"
            elif field == "pot":
                turn["table"]["pot"] += 1
            else:
                turn["legal_actions"][field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_turn(turn)

    def test_bet_raise_and_short_all_in(self):
        checked = position("FL-001")
        self.assertEqual(chips_added(checked, {"action": "check"}), 0)
        self.assertEqual(chips_added(checked, {"action": "bet", "amount": 37}), 37)
        raised = position("FL-016")
        self.assertEqual(chips_added(raised, {"action": "raise", "amount": 147}), 128)
        with self.assertRaises(ValueError):
            chips_added(raised, {"action": "raise", "amount": 146})
        for key, size in [("FL-025", 60), ("TN-025", 35)]:
            turn = position(key)
            self.assertEqual(chips_added(turn, {"action": "raise", "amount": size}), size)
            for bad in (size - 1, size + 1):
                with self.assertRaises(ValueError):
                    chips_added(turn, {"action": "raise", "amount": bad})

    def test_six_isolated_pairs(self):
        turns = {k: position(k) for ids in PAIRS.values() for k in ids}
        self.assertEqual(len(turns), 12)
        check_pairs(turns)
        for left, right in PAIRS.values():
            changed = deepcopy(turns)
            changed[left]["player"]["remaining_stack"] -= 1
            with self.subTest(pair=left), self.assertRaises(ValueError):
                check_pairs(changed)
        self.assertEqual([turns[key]["legal_actions"]["call_cost"]
                          for key in PAIRS["river_price"]], [50, 150])

    def test_history_only_pairs(self):
        for name in ("flop_folds", "turn_pressure", "river_bluffs"):
            left, right = [position(i) for i in PAIRS[name]]
            a, b = left.pop("match_history"), right.pop("match_history")
            self.assertEqual(left, right)
            self.assertEqual([h["hand_number"] for h in a], list(range(1, 9)))
            self.assertEqual([h["hand_number"] for h in b], list(range(1, 9)))
            if name == "river_bluffs":
                for x, y in zip(a, b, strict=True):
                    x["opponent"].pop("revealed_hole_cards", None)
                    y["opponent"].pop("revealed_hole_cards", None)
                self.assertEqual(a, b)
            else:
                street = "flop" if name == "flop_folds" else "turn"
                for hands, expected in ((a, 3), (b, 1)):
                    self.assertEqual(sum(h["action_history"][-1]["street"] == street
                                         for h in hands[::2]), expected)

    def test_reference_scope(self):
        cases = read(DEFAULT_OUTPUT / "postflop-manifest.json")["cases"]
        refs = {e["id"]: e for e in cases if e["strategy_reference"]}
        self.assertEqual(Counter(key[:2] for key in refs), {"FL": 2, "TN": 3, "RV": 5})
        for key, entry in refs.items():
            proof = entry["strategy_reference"]
            self.assertEqual(proof["share_denominator"], {"FL": 1980, "TN": 88, "RV": 2}[key[:2]])
            proof["minimum_share_units"] = 0
            with self.assertRaisesRegex(ValueError, "unsupported call"):
                check_proof(entry, position(key))
        royal = position("RV-001")
        self.assertEqual(royal["table"]["pot"], 600)
        self.assertEqual(chips_added(royal, {"action": "call"}), 400)

    def test_freeze_detects_content_and_metadata_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = copytree(DEFAULT_OUTPUT, Path(temp) / "v1")
            file = root / "flop/FL-001.json"
            turn = read(file)
            turn["player"]["hole_cards"] = ["Ac", "Qc"]
            write_json(file, turn)
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                validate_complete(root)
            # Even replacing every manifest hash cannot silently change v1.
            post = read(root / "postflop-manifest.json")
            combined = read(root / "benchmark-manifest.json")
            post["cases"][0]["sha256"] = digest(turn)
            # Keep the texture pair valid.
            other = position("FL-002")
            other["player"]["hole_cards"] = turn["player"]["hole_cards"]
            write_json(root / "flop/FL-002.json", other)
            post["cases"][1]["sha256"] = digest(other)
            combined["parts"]["postflop"]["sha256"] = digest(post)
            combined["cases"][25:] = post["cases"]
            write_json(root / "postflop-manifest.json", post)
            write_json(root / "benchmark-manifest.json", combined)
            with self.assertRaisesRegex(ValueError, "frozen v1"):
                validate_complete(root)


@unittest.skipUnless(find_spec("pokerkit"), "Install pokerkit==0.7.9 for full replay")
class PokerKitTests(unittest.TestCase):
    def test_replay_all_100(self):
        self.assertEqual(len(validate_complete(pokerkit=True)), 100)

    def test_reproduce_all_postflop_cases_and_proofs(self):
        from scripts.generate_postflop import generate

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            generate(root)
            files = sorted(p.relative_to(root) for p in root.rglob("*.json"))
            self.assertEqual(len(files), 103)
            for file in files:
                self.assertEqual((root / file).read_text(encoding="utf-8"),
                                 (DEFAULT_OUTPUT / file).read_text(encoding="utf-8"), str(file))
            with self.assertRaises(FileExistsError):
                generate(root)

    def test_fixed_river_boards_against_independent_hand_comparisons(self):
        from pokerkit import Deck, StandardHighHand
        from scripts.verify_strategy_references import equity_extremes

        for key, expected in (("RV-001", (2, 2, 2)), ("RV-011", (1, 1, 2))):
            turn = position(key)
            board = tuple(turn["table"]["community_cards"])
            cards = tuple(turn["player"]["hole_cards"])
            hero = StandardHighHand.from_game("".join(cards), "".join(board))
            remaining = [card for card in Deck.STANDARD if repr(card) not in board + cards]
            self.assertEqual(len(remaining), 45)
            for hole in itertools.combinations(remaining, 2):
                rival = StandardHighHand.from_game(hole, "".join(board))
                self.assertEqual((hero > rival, hero == rival), (key == "RV-001", key == "RV-011"))
            self.assertEqual(equity_extremes(cards, board), expected)

"""PokerKit agreement, hand indexing, sizing and independent chip calculations."""

from copy import deepcopy
import unittest

from scripts.verify_opensolver import audit_river
from src.all_in.solvers.opensolver_client import settings
from src.all_in.solvers.position_adapter import (
    actions, check_node, node_id, postflop_script, sample_turn, state_key,
)
from src.all_in.solvers.solution import (
    canonical_hand, grouped, river_call_ev, stability, validate_strategy, vector,
)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = settings()

    def sample(self, street, i=0):
        return sample_turn(self.cfg, street, self.cfg["cases"][street]["decisions"][i])

    def test_all_pokerkit_states(self):
        for street, pot in zip(("preflop", "flop", "turn", "river"), (150, 500, 1000, 2000)):
            turns = [self.sample(street, i) for i in range(3)]
            self.assertEqual(turns[0]["table"]["pot"], pot)
            self.assertEqual([t["player"]["position"] for t in turns],
                             ["BTN", "BB", "BTN"] if street == "preflop" else ["BB", "BTN", "BTN"])
            self.assertEqual(len({node_id(t) for t in turns}), 3)
            self.assertTrue(all("range" not in t["player"] for t in turns))

    def test_preflop_uses_blinds_and_street_totals(self):
        t = self.sample("preflop", 2)
        self.assertEqual(node_id(t), "r:0:b250:b1000")
        self.assertEqual(state_key(t), ("IP", 1000, 250, 0, 10000))
        self.assertEqual(check_node(t, [node_id(t), "IP_DEC", "---", "1000 250 0"], 10000), "IP")
        with self.assertRaises(ValueError):
            check_node(t, [node_id(t), "OOP_DEC", "---", "1000 250 0"], 10000)

    def test_postflop_sizing_and_actor(self):
        t = self.sample("turn", 2)
        self.assertEqual(state_key(t), ("IP", 500, 0, 1000, 9500))
        valid = ["r:0:b500:b9500", "r:0:b500:c", "r:0:b500:f"]
        self.assertEqual(actions(t, valid), [{"action": "raise", "amount": 9500},
                                           {"action": "call"}, {"action": "fold"}])
        for invalid in (valid[1:], valid + valid, ["r:0:b500:b999", *valid[1:]],
                        ["r:0:c:b9500", *valid[1:]]):
            with self.assertRaises(ValueError):
                actions(t, invalid)

    def test_betting_tree_alternatives(self):
        t = self.sample("flop")
        base = postflop_script(self.cfg, t)
        extra = postflop_script(self.cfg, t, extra=True)
        self.assertIn("add_line 0 330 9750", base)
        self.assertNotIn("add_line 375 9750", base)
        self.assertIn("add_line 375 9750", extra)
        with self.assertRaises(ValueError):
            postflop_script(self.cfg, self.sample("river", 1))

    def test_independent_weighted_river_ev_excludes_blocked_combos(self):
        t = self.sample("river", 1)  # AcQc on As Jd 8c 6s 3h
        # Beat KK, lose to JJ, split against AQ, ignore a blocked ace.
        record = {"turn": t, "opponent_weights": {"KhKs": 2, "JhJs": 1, "AdQh": 1, "AcJc": 20}}
        self.assertAlmostEqual(river_call_ev(record), 4000 * 2.5 / 4 - 1000)
        with self.assertRaises(ValueError):
            river_call_ev(dict(record, opponent_weights={"AsQh": 1}))

    def test_strategy_validation(self):
        moves = [{"action": "bet", "frequency": v, "ev_chips": 1} for v in (0.65, 0.35)]
        validate_strategy(moves, 1e-4)
        self.assertEqual(grouped(moves), {"bet": 1.0})
        for field, value in (("frequency", 0.6), ("frequency", -1), ("ev_chips", float("nan"))):
            bad = deepcopy(moves)
            bad[0][field] = value
            with self.assertRaises(ValueError):
                validate_strategy(bad, 1e-4)
        with self.assertRaises(ValueError):
            vector("1 2")

    def test_saved_river_audit_detects_incorrect_ev(self):
        call = {"action": "call", "ev_chips": 1500}
        node = {"turn": self.sample("river", 1),
                "opponent_weights": {"KhKs": 2, "JhJs": 1, "AdQh": 1, "AcJc": 20},
                "hands": {"AcQc": {"strategy": [call]}}}
        self.assertEqual(audit_river(node), (1, 0))
        call["ev_chips"] += 0.03
        with self.assertRaisesRegex(ValueError, "Call EV differs"):
            audit_river(node)

    def test_stability_rejects_preference_flip(self):
        def record(p):
            st = [{"action": "fold", "frequency": p}, {"action": "call", "frequency": 1-p}]
            return {"turn": self.sample("preflop", 1), "hand": "7c2d",
                    "hands": {"7c2d": {"strategy": st}}}
        self.assertFalse(stability(record(.51), [record(.49)], .05)["stable"])
        self.assertFalse(stability(record(.75), [record(.95)], .05)["stable"])
        self.assertTrue(stability(record(.75), [record(.74)], .05)["stable"])
        self.assertEqual(canonical_hand("AsKs", []), canonical_hand("AcKc", []))
        self.assertNotEqual(canonical_hand("AsKs", ["Qs"]), canonical_hand("AcKc", ["Qs"]))

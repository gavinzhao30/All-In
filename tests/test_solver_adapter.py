"""PokerKit agreement, hand indexing, sizing and independent chip calculations."""

from copy import deepcopy
import unittest

from scripts.benchmark_solver import conditional_ranges
from scripts.solver_capacity import distribution
from scripts.verify_opensolver import audit_river
from src.all_in.solvers.ev import loss
from src.all_in.solvers.tree import lines
from src.all_in.solvers.opensolver_client import settings
from src.all_in.solvers.position_adapter import (
    actions, check_node, node_id, postflop_script, sample_turn, state_key,
)
from src.all_in.solvers.solution import (
    canonical_hand, grouped, river_call_ev, validate_strategy, vector,
)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = settings()

    def sample(self, street, i=0):
        return sample_turn(self.cfg, street, self.cfg["cases"][street]["decisions"][i])

    def test_all_pokerkit_states(self):
        for street, pot in zip(("preflop", "flop", "turn", "river"), (150, 500, 500, 500)):
            turns = [self.sample(street, i) for i in range(3)]
            self.assertEqual(turns[0]["table"]["pot"], pot)
            self.assertEqual([t["player"]["position"] for t in turns],
                             ["BTN", "BB", "BTN"] if street == "preflop" else ["BB", "BTN", "BTN"])
            self.assertEqual(len({node_id(t) for t in turns}), 3)
            self.assertTrue(all("range" not in t["player"] for t in turns))

    def test_stack_distribution(self):
        self.assertEqual(distribution(self.cfg),
                         [(d, 1000) for d in (12.5, 25, 50, 100, 200)])
        for depth, _ in distribution(self.cfg):
            self.cfg["stack"] = int(depth * self.cfg["big_blind"])
            for street in ("preflop", "flop", "turn", "river"):
                with self.subTest(depth=depth, street=street):
                    t = self.sample(street)
                    paid = 0 if street == "preflop" else 250
                    self.assertEqual(state_key(t)[-1], self.cfg["stack"] - paid)
        self.cfg["positions_by_stack_bb"]["25"] = 999
        with self.assertRaises(ValueError):
            distribution(self.cfg)

    def test_betting_horizon(self):
        self.assertEqual(self.cfg["preflop"]["flops"], 100)
        self.assertEqual(self.cfg["preflop"]["depth"], "flop")
        self.assertEqual(self.cfg["postflop"]["depth"],
                         {"flop": "turn", "turn": "river", "river": "river"})
        ranges = dict.fromkeys(("OOP", "IP"), [1] * 1326)
        flop = postflop_script(self.cfg, self.sample("flop"), ranges)
        self.assertIn("set_collapse_checkdowns on", flop)
        self.assertIn("add_line 0 0 250 9750", flop)
        self.assertFalse(any(cmd.startswith("add_line 0 0 0 0 ") for cmd in flop))

    def test_preflop_uses_blinds_and_street_totals(self):
        t = self.sample("preflop", 2)
        self.assertEqual(node_id(t), "r:0:b250:b1000")
        self.assertEqual(state_key(t), ("IP", 1000, 250, 0, 10000))
        self.assertEqual(check_node(t, [node_id(t), "IP_DEC", "---", "1000 250 0"], 10000), "IP")
        with self.assertRaises(ValueError):
            check_node(t, [node_id(t), "OOP_DEC", "---", "1000 250 0"], 10000)

    def test_postflop_sizing_and_actor(self):
        t = self.sample("turn", 2)
        self.assertEqual(state_key(t), ("IP", 250, 0, 500, 9750))
        valid = ["r:0:b250:b9750", "r:0:b250:c", "r:0:b250:f"]
        self.assertEqual(actions(t, valid), [{"action": "raise", "amount": 9750},
                                           {"action": "call"}, {"action": "fold"}])
        for invalid in (valid[1:], valid + valid, ["r:0:b250:b499", *valid[1:]],
                        ["r:0:c:b9750", *valid[1:]]):
            with self.assertRaises(ValueError):
                actions(t, invalid)

    def test_full_menu_only_on_starting_street(self):
        ranges = {"IP": [1]*1326, "OOP": [1]*1326}
        t = self.sample("turn")
        base = postflop_script(self.cfg, t, ranges)
        self.assertIn("add_line 125 375 9750", base)
        self.assertIn("add_line 0 0 250 9750", base)
        self.assertIn("add_line 0 0 500 9750", base)
        self.assertNotIn("add_line 0 0 125 9750", base)
        self.assertNotIn("add_line 0 0 250 750 9750", base)
        self.assertNotIn("add_line 300 9750", base)
        self.assertIn("add_line 300 9750", postflop_script(self.cfg, t, ranges, probe=300))
        with self.assertRaises(ValueError):
            postflop_script(self.cfg, self.sample("river", 1), ranges)
        with self.assertRaises(ValueError):
            postflop_script(self.cfg, t, {"IP": [0]*1326, "OOP": [0]*1326})

    def test_preflop_lookahead_and_all_in(self):
        bets = list(lines(self.cfg, 500, 10000, "flop", "flop", offset=250))
        self.assertIn("add_line 500 10000", bets)
        self.assertIn("add_line 250 750 10000", bets)
        self.assertNotIn("add_line 375 10000", bets)
        short = list(lines(self.cfg, 500, 40, "river", "river"))
        self.assertEqual(short, ["add_line 40", "add_line 0 40"])

    def test_conditioning_applies_the_final_call_once(self):
        def weights(w):
            return " ".join([str(w)] * 1326)
        source = {"commands": ["add_schematic_tree r:0:b250:c"], "replies": {
            "show_children r:0:b250": ["r:0:b250:b750", "r:0:b250:c", "r:0:b250:f"],
            "show_strategy r:0:b250": [weights(.1), weights(.3), weights(.6)],
            "show_range IP r:0:b250": [weights(.2)],
            "show_range OOP r:0:b250": [weights(.5)]}}
        actual = conditional_ranges(source, [250, "c"])
        self.assertEqual(actual["IP"], [.2]*1326)
        self.assertEqual(actual["OOP"], [.15]*1326)
        with self.assertRaises(ValueError):
            conditional_ranges(source, [250, "f"])

    def test_ev_loss(self):
        options = [{"action": "call", "ev_chips": 500},
                   {"action": "raise", "amount": 600, "ev_chips": 350},
                   {"action": "raise", "amount": 900, "ev_chips": 470}]
        self.assertEqual(loss(options, {"action": "call"}, 100, 1000)["loss_bb"], 0)
        move = {"action": "raise", "amount": 700}
        self.assertEqual(loss(options, move, 100, 1000),
                         {"method": "linear", "ev_chips": 390, "loss_bb": 1.1,
                          "loss_pct_pot": 11, "bracket": [600, 900]})
        self.assertEqual(loss(options, dict(move, amount=900), 100, 1000)["method"], "direct")
        for n in (500, 1000):
            self.assertIsNone(loss(options, dict(move, amount=n), 100, 1000)["loss_bb"])
        self.assertIsNone(loss(options, dict(move, action="bet"), 100, 1000)["loss_bb"])
        with self.assertRaises(ValueError):
            loss(options, {"action": "raise"}, 100, 1000)

    def test_independent_weighted_river_ev_excludes_blocked_combos(self):
        t = self.sample("river", 1)  # AcQc on As Jd 8c 6s 3h
        # Beat KK, lose to JJ, split against AQ, ignore a blocked ace.
        record = {"turn": t, "opponent_weights": {"KhKs": 2, "JhJs": 1, "AdQh": 1, "AcJc": 20}}
        self.assertAlmostEqual(river_call_ev(record), 1000 * 2.5 / 4 - 250)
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
        call = {"action": "call", "ev_chips": 375}
        node = {"turn": self.sample("river", 1),
                "opponent_weights": {"KhKs": 2, "JhJs": 1, "AdQh": 1, "AcJc": 20},
                "hands": {"AcQc": {"strategy": [call]}}}
        self.assertEqual(audit_river(node), (1, 0))
        call["ev_chips"] += 0.03
        with self.assertRaisesRegex(ValueError, "Call EV differs"):
            audit_river(node)

    def test_suit_equivalence(self):
        self.assertEqual(canonical_hand("AsKs", []), canonical_hand("AcKc", []))
        self.assertNotEqual(canonical_hand("AsKs", ["Qs"]), canonical_hand("AcKc", ["Qs"]))

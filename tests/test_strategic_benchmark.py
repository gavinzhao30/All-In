from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.generate_strategic_benchmark import bundle
from scripts.strategic_positions import choose, identity, moves_at, seeded, turn_at
from src.all_in.solvers.opensolver_client import settings
from src.all_in.solvers.position_adapter import sample_turn


class StrategicBenchmarkTests(unittest.TestCase):
    def test_identity_ignores_suit_permutation_and_chip_unit(self):
        cfg = settings()
        base = sample_turn(cfg, "flop", cfg["cases"]["flop"]["decisions"][2])
        swapped = deepcopy(base)
        translation = str.maketrans("cdhs", "dcsh")
        swapped["table"]["community_cards"] = [
            c.translate(translation) for c in reversed(base["table"]["community_cards"])]
        swapped["player"]["hole_cards"] = [
            c.translate(translation) for c in reversed(base["player"]["hole_cards"])]
        self.assertEqual(identity(base), identity(swapped))
        for seat in ("player", "opponent"):
            for field in ("starting_stack", "remaining_stack", "committed_this_hand",
                          "committed_this_street"):
                swapped[seat][field] *= 2
        for field in ("small_blind", "big_blind"):
            swapped["game"][field] *= 2
        for act in swapped["action_history"]:
            if "amount" in act:
                act["amount"] *= 2
        self.assertEqual(identity(base), identity(swapped))
        swapped["table"]["community_cards"][0] = "As"
        self.assertNotEqual(identity(base), identity(swapped))

    def test_paths_keep_calls_and_checks_distinct(self):
        self.assertEqual(moves_at("r:0:c:c", True), ["c", "x"])
        self.assertEqual(moves_at("r:0:c:b300:c", True), ["c", 300, "c"])
        self.assertEqual(moves_at("r:0:c:c"), ["x", "x"])
        self.assertEqual(moves_at("r:0:b125:b500:c"), [125, 500, "c"])

    def test_selection_excludes_reserved_and_replays_deterministically(self):
        cfg = settings()
        board, prior = ["Qs", "8d", "7s"], [[250, "c"]]
        nodes = []
        for node, role, path in (("r:0", "OOP", []), ("r:0:c", "IP", ["x"])):
            origin = turn_at(cfg, "flop", board, prior, path)
            nodes.append({"node": node, "actor": role, "turn": origin,
                          "opponent_weights": {"2h3h": 1.0},
                          "hands": {h: {"strategy": [], "ev_chips": 0., "reach": 1.}
                                    for h in ("KcKd", "AcAs", "TcTd", "JcJd")}})
        excluded = identity(turn_at(cfg, "flop", board, prior, [], "KcKd"))
        results = [choose(cfg, "flop", board, prior, nodes, seeded(15, "selection"),
                          {excluded}, 4, {"BTN": 2, "BB": 2}) for _ in range(2)]
        self.assertEqual(results[0], results[1])
        rows = results[0][0]
        self.assertEqual(len(rows), 4)
        self.assertNotIn(excluded, {row["reference"]["key"] for row in rows})
        self.assertEqual(sum(r["turn"]["player"]["position"] == "BTN" for r in rows), 2)

    def test_blocked_hands_do_not_consume_the_seat_quota(self):
        cfg = settings()
        board, prior = ["Qs", "8d", "7s"], [[250, "c"]]
        node = {"node": "r:0", "actor": "OOP", "turn": turn_at(cfg, "flop", board, prior, []),
                "hands": {"4h4d": {"reach": 1.}, "AcAs": {"reach": 1.}},
                "opponent_weights": {"4d4c": .5, "4h4c": .5, "QsJh": 1., "2h3h": 0.}}
        rows, rejected = choose(cfg, "flop", board, prior, [node], seeded(5), set(), 2,
                                {"BTN": 0, "BB": 2})
        self.assertEqual([row["reference"]["hand"] for row in rows], ["AcAs"])
        self.assertEqual(rejected, {"no compatible opponent": 1})

    def test_frozen_bundle_refuses_corrupted_inputs(self):
        cfg = settings()
        cfg.update(positions_by_stack_bb={"100": 4}, benchmark_positions=4)
        plan = {"per_depth_street": 1, "seed": 5}
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            depth = path / "depths/10000"
            depth.mkdir(parents=True)
            data = {st: [{"id": st, "turn": {"example": st}, "reference": {"id": st}}]
                    for st in ("preflop", "flop", "turn", "river")}
            (depth / "selected.json").write_text(json.dumps(data), encoding="utf-8")
            bundle(cfg, plan, path)
            bundle(cfg, plan, path)
            (path / "inputs.jsonl").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Frozen data"):
                bundle(cfg, plan, path)

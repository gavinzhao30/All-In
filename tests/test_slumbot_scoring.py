"""Known outcomes, partial matches and independent bootstrap comparisons."""

import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

if find_spec("pokerkit"):
    from scripts.score_slumbot import main
    from src.all_in.slumbot import decode
    from src.all_in.slumbot.scoring import _draw, score, win_rate


def record(index, outcome, run="sol"):
    session, offset = divmod(index - 1, 100)
    message = {"board": [], "hole_cards": ["As", "Ac"], "winnings": outcome}
    if outcome == 0:
        message.update(client_pos=0, action="ck/kk/kk/kk",
                       board=["2d", "3c", "4h", "9d", "Js"], bot_hole_cards=["Ad", "Ah"])
    else:
        message.update(client_pos=int(outcome < 0), action="f")
    hand = decode(message)
    hand["hand_number"] = offset + 1
    return {"run_id": run, "session_id": session + 1, "hand_number": offset + 1, "hand_id": index,
            "seat": hand["player"]["position"], "big_blind": 100, "small_blind": 50,
            "starting_stack": 20000, "visible": hand, "net_chips": outcome,
            "net_bb": outcome / 100, "status": "settled", "included": True,
            "baseline_winnings": 1000000}


@unittest.skipUnless(find_spec("pokerkit"), "requires PokerKit")
class ScoringTests(unittest.TestCase):
    def test_manual_totals_and_unequal_sessions(self):
        self.assertEqual(win_rate(150, 2500), 6)
        # One full session with 49 wins, 49 losses and two splits, then one win.
        rows = [record(i, 50 if i % 2 else -50) for i in range(1, 99)]
        rows.extend([record(99, 0), record(100, 0), record(101, 50)])
        result = score(rows)
        self.assertEqual(result["overall"]["net_chips"], 50)
        self.assertEqual(result["overall"]["net_bb"], 0.5)
        self.assertAlmostEqual(result["overall"]["bb_per_100"], 50 / 101)
        self.assertEqual(result["by_seat"]["BTN"]["bb_per_100"], -50)
        self.assertEqual(result["by_seat"]["BB"]["hands"], 52)
        self.assertEqual(result["partial_sessions"], 1)
        self.assertIsNone(result["overall"]["ci95"])
        self.assertEqual(score([record(1, 0)])["overall"]["bb_per_100"], 0)
        with patch("random.Random.choices", return_value=[[0, 100], [50, 1]]):
            import random
            self.assertEqual(_draw([[0, 100], [50, 1]], random.Random(17)), 50 / 101)

    def test_exclusions_and_duplicates(self):
        win = record(1, 50)
        excluded = dict(record(2, -50), included=False, exclusion_reason="different protocol")
        unresolved = dict(record(4, 50), status="pending", included=False, exclusion_reason="timeout")
        result = score([win, win, excluded, unresolved])
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(result["settled"], 2)
        self.assertEqual(result["unresolved"], 2)
        self.assertEqual(result["excluded"], 3)
        self.assertEqual(result["overall"]["hands"], 1)
        self.assertEqual(result["exclusions"]["missing_hand"], 1)
        self.assertIsNone(score([])["overall"]["bb_per_100"])
        for records in [[win, record(1, -50)], [dict(win, net_chips=-50)],
                        [dict(win, net_bb=50)], [dict(win, seat="BTN")],
                        [dict(win, included=False)], [dict(win, status="unresolved")]]:
            with self.assertRaises(ValueError):
                score(records)

    def test_independent_bootstrap_and_reproduction(self):
        # Identical session totals across two runs. A paired resample would always yield zero.
        a = [record(i * 100 + 1, 50 if i % 2 else -50) for i in range(10)]
        b = [dict(row, run_id="qwen") for row in a]
        result = score(b, a)
        self.assertEqual(result, score(b[::-1], a))
        self.assertEqual(result["difference"]["bb_per_100"], 0)
        lo, hi = result["difference"]["ci95"]
        self.assertLess(lo, 0)
        self.assertGreater(hi, 0)
        self.assertEqual(result["difference"]["interpretation"], "inconclusive")
        self.assertEqual(result["overall"]["ci95"], [-30, 30])
        with self.assertRaises(ValueError):
            score(a, a)

    def test_markdown_and_json(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for run, outcome in [("sol", -50), ("qwen", 50)]:
                (root / run).write_text(json.dumps(record(1, outcome, run)), encoding="utf-8")
            with patch("sys.argv", ["score", str(root / "qwen"), "--reference", str(root / "sol")]):
                main()
            saved = json.loads((root / "score.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["difference"]["bb_per_100"], 100)
            self.assertIn("+100.00 BB/100", (root / "score.md").read_text(encoding="utf-8"))

"""Check the local Windows installation and run a real three-decision river solve."""

import argparse
import json

from pokerkit import StandardHighHand

from scripts.benchmark_solver import OUTPUT, run_tree, summarize, variants
from scripts.postflop_engine import ROUNDS
from src.all_in.solvers.opensolver_client import checksum, executable, settings
from src.all_in.solvers.position_adapter import sample_turn
from src.all_in.solvers.solution import river_call_ev, validate_strategy


def audit_river(node):
    """Recalculate all river call payoffs from the opposing player's range."""
    turn = node["turn"]
    board = "".join(turn["table"]["community_cards"])
    cost = turn["legal_actions"]["call_cost"]
    paid = turn["player"]["committed_this_street"] + cost
    final_pot = turn["table"]["pot"] + cost
    opponent = node["opponent_weights"]
    ranks = {h: StandardHighHand.from_game(h, board) for h in node["hands"].keys() | opponent.keys()}
    worst = 0
    for hand, info in node["hands"].items():
        won = total = 0.0
        blocked = {hand[:2], hand[2:]}
        for other, weight in opponent.items():
            if other[:2] in blocked or other[2:] in blocked:
                continue
            total += weight
            if ranks[hand] > ranks[other]:
                won += weight
            elif ranks[hand] == ranks[other]:
                won += weight / 2
        if not total:
            raise ValueError("No compatible opponent cards.")
        expected = final_pot * won / total - paid
        call, = [a for a in info["strategy"] if a["action"] == "call"]
        worst = max(worst, abs(expected - call["ev_chips"]))
    if worst > 0.02:
        raise ValueError(f"Call EV differs by {worst} chips.")
    return len(node["hands"]), worst


def audit(output=OUTPUT, *, include_depth=False):
    cfg = settings()
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    calls, worst = 0, 0
    for street in ROUNDS:
        batch = summary["streets"][street]
        cases = cfg["cases"][street]["decisions"]
        trees = {}
        names = variants(street)
        if include_depth and street == "preflop":
            names = (*names, "deeper")
        for name in names:
            tree = json.loads((output / f"{street}-{name}.json").read_text(encoding="utf-8"))
            target = batch["runs"]["base" if name == "deeper" else name]["target_chips"]
            if (tree["signature"] != summary["signature"] or tree["street"] != street
                    or tree["variant"] != name or tree["target_chips"] != target
                    or not 0 <= tree["results"]["Exploitable for"] <= target + 0.0005):
                raise ValueError(f"Unexpected tree for {street} {name}")
            trees[name] = tree
            for node, case in zip(tree["nodes"], cases, strict=True):
                if node["turn"] != sample_turn(cfg, street, case):
                    raise ValueError("PokerKit replay differs from saved input.")
                for info in node["hands"].values():
                    validate_strategy(info["strategy"], cfg["quality"]["frequency_tolerance"])
                if street == "river" and node["turn"]["legal_actions"]["call_cost"]:
                    n, error = audit_river(node)
                    calls += n
                    worst = max(worst, error)
        if summarize({k: trees[k] for k in variants(street)}, cfg) != batch:
            raise ValueError(f"Saved summary differs from {street} extracts.")
        decisions = batch["decisions"]
        if "deeper" in trees:
            decisions = summarize(trees, cfg)["decisions"]
            print("Including the preflop depth comparison.")
            for d in decisions:
                print(d["hand"], "stable", d["stable"], "max change (points)",
                      round(100 * max(d["changes"]), 2))
        print(street, "stable candidates", sum(r["stable_candidates"] for r in decisions),
              "of", sum(r["candidates"] for r in decisions))
    print(f"Verified {calls} river call EVs. Largest error {worst:.6f} chips.")
    return calls, worst


def verify():
    cfg, path = settings(), executable()
    if checksum(path) != cfg["windows_solver_sha256"]:
        raise ValueError("Unexpected solver executable. Check release and checksum.")
    for name in ("tools/preflop.py", "tools/tree_builder.py", "flops/wsolver_25.txt"):
        if not (path.parent / name).is_file():
            raise FileNotFoundError(name)
    result = run_tree(path, cfg, "river", "base")
    print(cfg["version"], "ready. River exploitability in chips:",
          result["results"]["Exploitable for"])
    for node in result["nodes"]:
        strategy = node["hands"][node["hand"]]["strategy"]
        for option in strategy:
            if option["action"] == "call":
                expected = river_call_ev(node)
                if abs(option["ev_chips"] - expected) > 0.02:
                    raise ValueError("Independent call EV disagrees with the solver.")
                print(node["hand"], "call EV verified in chips:", round(expected, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--audit", action="store_true", help="Audit the completed local benchmark.")
    selection.add_argument("--audit-depth", action="store_true",
                           help="Audit the benchmark including the separate depth test.")
    args = parser.parse_args()
    if args.audit or args.audit_depth:
        audit(include_depth=args.audit_depth)
    else:
        verify()

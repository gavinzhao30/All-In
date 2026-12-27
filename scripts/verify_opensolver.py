"""Verify the pinned installation or audit the saved ALLIN-90 evidence."""

import argparse
import json

from pokerkit import StandardHighHand

from scripts.benchmark_solver import (
    ROUNDS, check_result, conditional_ranges, decision, probe_result, turns_for,
)
from scripts.solve_preflop import OUTPUT, checked_exe, signature
from src.all_in.solvers.opensolver_client import OpenSolverClient, preflop_script, settings
from src.all_in.solvers.position_adapter import postflop_script, state_key
from src.all_in.solvers.solution import validate_strategy, vector


def audit_ranges(source, preflop, ranges):
    """Reconstruct both reach vectors from the entire preflop path."""
    messages = source["replies"]
    node = "r:0"
    reach = {role: vector(messages[f"show_range {role} {node}"][0]) for role in ("IP", "OOP")}
    for step, move in enumerate(preflop):
        role = "IP" if step % 2 == 0 else "OOP"
        children = [s for s in messages["show_children " + node] if s.startswith("r:")]
        child = node + (":c" if move in ("c", "x") else f":b{move}")
        frequencies = vector(messages["show_strategy " + node][children.index(child)])
        reach[role] = [r * p for r, p in zip(reach[role], frequencies, strict=True)]
        node = child
    for role, numbers in reach.items():
        if any(abs(r - w) > 0.00001 for r, w in zip(numbers, ranges[role], strict=True)):
            raise ValueError(f"Preflop reach differs for {role}.")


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


def load_file(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify(cfg):
    path = checked_exe(cfg)
    commands = preflop_script(path, cfg)
    with OpenSolverClient(path, 60) as client:
        client.verify(cfg)
        print(cfg["version"], "ready.", cfg["preflop"]["flops"], "weighted flops.")
    return commands


def audit(cfg, commands, output=OUTPUT):
    summary = load_file(output / "summary.json")
    source = load_file(output / "preflop-source.json")
    if summary["configuration"] != cfg or source["commands"] != commands:
        raise ValueError("Run configuration differs from current setup.")
    expected = cfg["quality"]["preflop_bb_per_100"] * cfg["big_blind"] / 100
    if source["signature"] != signature(commands, cfg, expected):
        raise ValueError("Wrong preflop source.")
    calls, worst = 0, 0
    for street in ROUNDS:
        batch = summary["streets"][street]
        turns = turns_for(cfg, street)
        pot = state_key(turns[0])[3]
        probes = cfg["ev"]["probe_chips"].get(street, [])
        if street != "preflop":
            prior = cfg["cases"][street]["previous"][0]
            ranges = conditional_ranges(source, prior)
            audit_ranges(source, prior, ranges)
            expected = cfg["quality"]["postflop_pot_fraction"] * pot
        for index, probe in enumerate([None, *probes]):
            label = street if probe is None else f"{street}-bet-{probe}"
            tree = load_file(output / f"{label}.json")
            if (tree["street"] != street or tree["probe"] != probe
                    or tree["source"] != source["signature"] or tree["target_chips"] != expected):
                raise ValueError(f"Mismatched reference for {label}.")
            check_result(tree["results"], expected, pot)
            if street != "preflop":
                commands = postflop_script(cfg, turns[0], ranges, probe=probe)
            if tree["commands"] != commands:
                raise ValueError(f"Wrong ranges or betting tree for {label}.")
            for node, turn in zip(tree["nodes"], turns if probe is None else turns[:1], strict=True):
                if node["turn"] != turn:
                    raise ValueError("PokerKit replay differs from saved input.")
                for info in node["hands"].values():
                    validate_strategy(info["strategy"], cfg["quality"]["frequency_tolerance"])
                if street == "river" and turn["legal_actions"]["call_cost"]:
                    n, error = audit_river(node)
                    calls += n
                    worst = max(worst, error)
            if probe is None:
                base = tree
                decisions = [decision(n, cfg) for n in base["nodes"]]
                if (batch["decisions"] != decisions or batch["results"] != base["results"]
                        or batch["target_chips"] != expected):
                    raise ValueError(f"Summary disagrees with {label}.")
                print(street, sum(d["candidates"] for d in decisions), "hand/node groups")
            elif probe_result(base, tree, cfg) != batch["probes"][index-1]:
                raise ValueError(f"Interpolation error differs for {label}.")
    if not calls:
        raise ValueError("Missing river call comparisons.")
    print(f"Verified {calls} river call EVs. Largest error {worst:.6f} chips.")
    return calls, worst


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true", help="Audit the completed local benchmark.")
    args = parser.parse_args()
    cfg = settings()
    commands = verify(cfg)
    if args.audit:
        audit(cfg, commands)

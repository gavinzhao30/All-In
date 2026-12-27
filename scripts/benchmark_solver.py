"""Run the offline OpenSolver development benchmark, separate from held-out data."""

import argparse
import json
import math
from statistics import mean
import time

from scripts.postflop_engine import ROUNDS
from scripts.solve_preflop import OUTPUT, checked_exe, run_preflop, signature, write
from src.all_in.solvers.ev import loss
from src.all_in.solvers.opensolver_client import OpenSolverClient, settings
from src.all_in.solvers.position_adapter import postflop_script, sample_turn, state_key
from src.all_in.solvers.solution import (
    canonical_hand, extract, grouped, river_call_ev, vector,
)


class Replay:
    """Read the UPI messages captured in the single preflop solve."""

    def __init__(self, source):
        self.messages = source["replies"]

    def ask(self, command):
        return self.messages[command]


def conditional_ranges(source, preflop):
    """Apply the final call/check to the two player reaches at its parent node."""
    replay = Replay(source)
    if not preflop or preflop[-1] not in ("c", "x"):
        raise ValueError("Expected a completed preflop betting line.")
    node = "r:0" + "".join(":c" if a == "c" else f":b{a}" for a in preflop[:-1])
    children = [s for s in replay.ask("show_children " + node) if s.startswith("r:")]
    if "add_schematic_tree " + node + ":c" not in source["commands"]:
        raise ValueError("Missing preflop exit.")
    frequency = vector(replay.ask("show_strategy " + node)[children.index(node + ":c")])
    acting = "OOP" if len(preflop) % 2 == 0 else "IP"
    ranges = {role: vector(replay.ask(f"show_range {role} {node}")[0])
              for role in ("IP", "OOP")}
    ranges[acting] = [w * f for w, f in zip(ranges[acting], frequency, strict=True)]
    return ranges


def check_result(results, target, pot):
    if (not all(math.isfinite(v) for v in results.values())
            or not 0 <= results["Exploitable for"] <= target + 0.0005
            or not math.isclose(results["EV OOP"] + results["EV IP"], pot, abs_tol=0.02)):
        raise ValueError("Invalid convergence or tree EV totals.")


def turns_for(cfg, street):
    return [sample_turn(cfg, street, case) for case in cfg["cases"][street]["decisions"]]


def solve_street(source, cfg, street, turns, probe=None):
    started = time.perf_counter()
    pot = state_key(turns[0])[3]
    preflop = cfg["cases"][street]["previous"][0]
    ranges = conditional_ranges(source, preflop)
    commands = postflop_script(cfg, turns[0], ranges, probe=probe)
    target = cfg["quality"]["postflop_pot_fraction"] * pot
    exe = checked_exe(cfg)

    def progress(line):
        print(f"{street} {time.perf_counter()-started:.1f}s {line} chips", flush=True)

    with OpenSolverClient(exe, cfg["timeout_seconds"], progress) as client:
        client.verify(cfg)
        results = client.solve(commands, target, cfg["memory_gib"] * 1024)
        check_result(results, target, pot)
        if client.ask("show_hand_order") != source["replies"]["show_hand_order"]:
            raise ValueError("Solver hand order changed.")
        nodes = [extract(client, t, cfg["quality"]) for t in turns]
    return dict(commands=commands, target_chips=target, results=results, nodes=nodes,
                metrics=dict(client.metrics, total_seconds=time.perf_counter() - started))


def obtain(cfg, source, street, reuse, probe=None):
    """A probe adds a single exact size solely to measure interpolation error."""
    turns = turns_for(cfg, street)
    if probe is not None:
        turns = turns[:1]
    label = street if probe is None else f"{street}-bet-{probe}"
    dest = OUTPUT / f"{label}.json"
    if street == "preflop":
        result = {k: source[k] for k in ("commands", "metrics", "results", "target_chips")}
        result["nodes"] = [extract(Replay(source), t, cfg["quality"]) for t in turns]
    else:
        ranges = conditional_ranges(source, cfg["cases"][street]["previous"][0])
        commands = postflop_script(cfg, turns[0], ranges, probe=probe)
        target = cfg["quality"]["postflop_pot_fraction"] * state_key(turns[0])[3]
        key = signature(commands, cfg, target)
        if reuse and dest.exists():
            saved = json.loads(dest.read_text(encoding="utf-8"))
            if (saved.get("signature") == key and saved.get("source") == source["signature"]
                    and saved.get("commands") == commands
                    and saved.get("probe") == probe and saved.get("target_chips") == target
                    and [n["turn"] for n in saved["nodes"]] == turns):
                check_result(saved["results"], target, state_key(turns[0])[3])
                return saved
        print(f"Solving {label}", flush=True)
        result = solve_street(source, cfg, street, turns, probe)
        result["signature"] = key
    result.update(street=street, probe=probe, source=source["signature"])
    write(dest, result)
    return result


def decision(node, cfg):
    turn = node["turn"]
    info = node["hands"][node["hand"]]
    if turn["game"]["big_blind"] != cfg["big_blind"]:
        raise ValueError("Wrong EV unit.")
    probs = grouped(info["strategy"])
    preferred = max(probs, key=probs.get)
    evs = {a["action"]: a["ev_chips"] for a in info["strategy"]}
    if "fold" in evs and abs(evs["fold"] + turn["player"]["committed_this_street"]) > 0.01:
        raise ValueError("Wrong fold EV.")
    if turn["table"]["street"] == "river" and "call" in evs:
        if abs(river_call_ev(node) - evs["call"]) > 0.02:
            raise ValueError("River call EV mismatch.")
    groups = {canonical_hand(hand, turn["table"]["community_cards"]) for hand in node["hands"]}
    return dict(node=node["node"], hand=node["hand"], preferred=preferred, probabilities=probs,
                candidates=len(groups), ev_chips=info["ev_chips"])


def probe_result(base, exact, cfg):
    node, added = base["nodes"][0], exact["nodes"][0]
    if node["turn"] != added["turn"] or node["hands"].keys() != added["hands"].keys():
        raise ValueError("Probe position changed.")
    move = {"action": "bet", "amount": exact["probe"]}
    bb, pot = cfg["big_blind"], node["turn"]["table"]["pot"]
    errors, loss_errors = [], []
    for hand in sorted(node["hands"]):
        predicted = loss(node["hands"][hand]["strategy"], move, bb, pot)
        actual = loss(added["hands"][hand]["strategy"], move, bb, pot)
        if predicted["method"] != "linear" or actual["method"] != "direct":
            raise ValueError("Missing interpolation bracket or exact measurement.")
        errors.append(abs(predicted["ev_chips"] - actual["ev_chips"]) / bb)
        loss_errors.append(abs(predicted["loss_bb"] - actual["loss_bb"]))
    return dict(size=exact["probe"], hands=len(errors), mean_abs_ev_error_bb=mean(errors),
                max_abs_ev_error_bb=max(errors), mean_abs_loss_error_bb=mean(loss_errors),
                max_abs_loss_error_bb=max(loss_errors), metrics=exact["metrics"])


def run(reuse=False):
    cfg = settings()
    if cfg["ev"]["method"] != "linear":
        raise ValueError("Only bracketed linear interpolation is implemented.")
    source = run_preflop(cfg, reuse)
    summary = {"configuration": cfg, "streets": {}}
    for street in ROUNDS:
        base = obtain(cfg, source, street, reuse)
        check_result(base["results"], base["target_chips"], state_key(base["nodes"][0]["turn"])[3])
        entry = {k: base[k] for k in ("metrics", "results", "target_chips")}
        entry["decisions"] = [decision(n, cfg) for n in base["nodes"]]
        entry["probes"] = [probe_result(base, obtain(cfg, source, street, reuse, size), cfg)
                           for size in cfg["ev"]["probe_chips"].get(street, [])]
        summary["streets"][street] = entry
        print(street, entry["results"], "peak MiB", entry["metrics"]["peak_mib"], flush=True)
    if len({d["preferred"] for s in summary["streets"].values() for d in s["decisions"]}) < 2:
        raise ValueError("Expected at least two distinct preferred types.")
    write(OUTPUT / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse", action="store_true", help="Reuse matching completed solves.")
    run(parser.parse_args().reuse)

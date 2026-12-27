"""Offline ALLIN-90 benchmark. Raw results remain in ignored runs/opensolver/."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import time

from scripts.postflop_engine import ROUNDS
from src.all_in.solvers.opensolver_client import (
    ROOT, OpenSolverClient, checksum, executable, preflop_script, settings,
)
from src.all_in.solvers.position_adapter import postflop_script, sample_turn, state_key
from src.all_in.solvers.solution import extract, river_call_ev, stability


OUTPUT = ROOT / "runs/opensolver"
VARIANTS = ("base", "tight", "extra")


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def variants(street):
    return (*VARIANTS, "subset") if street == "preflop" else VARIANTS


def configuration(config, variant):
    cfg = deepcopy(config)
    if variant == "extra":
        cfg["preflop"]["open_bb"] = "2,2.5,allin"
    if variant in ("subset", "deeper"):
        cfg["preflop"]["flops"] = 10
    if variant == "deeper":
        cfg["preflop"]["depth"] = "turn"
    return cfg


def run_tree(exe, config, street, variant):
    began = time.perf_counter()
    cfg = configuration(config, variant)
    turns = [sample_turn(cfg, street, d) for d in cfg["cases"][street]["decisions"]]
    quality = cfg["quality"]
    dead = state_key(turns[0])[3]
    if street == "preflop":
        commands = preflop_script(exe, cfg)
        target = quality["preflop_bb_per_100"] * cfg["big_blind"] / 100
    else:
        commands = postflop_script(cfg, turns[0], extra=variant == "extra")
        target = quality["postflop_pot_fraction"] * dead
    if variant == "tight":
        target *= quality["tighter_factor"]
    timeout = cfg["depth_test_timeout_seconds"] if variant == "deeper" else cfg["timeout_seconds"]
    last = began

    def progress(line):
        nonlocal last
        now = time.perf_counter()
        if now - last >= 20:
            print(f"{street} {variant} {now - began:.1f}s {line} chips", flush=True)
            last = now

    with OpenSolverClient(exe, timeout, progress) as client:
        client.verify(cfg)
        final = client.solve(commands, target)
        if abs(final["EV OOP"] + final["EV IP"] - dead) > 0.02:
            raise ValueError("Tree EVs do not reconcile with dead money.")
        nodes = [extract(client, t, quality) for t in turns]
    return {"street": street, "variant": variant, "target_chips": target, "results": final,
            "metrics": dict(client.metrics, total_seconds=time.perf_counter() - began),
            "commands": client.commands, "nodes": nodes}


def summarize(trees, config):
    rows = []
    base = trees["base"]
    for i, rec in enumerate(base["nodes"]):
        variants_here = [t["nodes"][i] for name, t in trees.items() if name != "base"]
        result = stability(rec, variants_here, config["quality"]["max_frequency_change"])
        turn = rec["turn"]
        hand = rec["hands"][rec["hand"]]
        moves = {a["action"]: a for a in hand["strategy"]}
        if "fold" in moves:
            expected = -turn["player"]["committed_this_street"]
            if abs(moves["fold"]["ev_chips"] - expected) > 0.01:
                raise ValueError("Wrong fold EV.")
        if base["street"] == "river" and "call" in moves:
            computed = river_call_ev(rec)
            if abs(moves["call"]["ev_chips"] - computed) > 0.02:
                raise ValueError(f"River call EV mismatch: {computed}, {moves['call']}")
            result["independent_call_ev"] = computed
        rows.append(dict(result, node=rec["node"], hand=rec["hand"], **hand))
    return {"decisions": rows, "runs": {
        name: {k: t[k] for k in ("metrics", "target_chips", "results")} for name, t in trees.items()
    }}


def run(streets, output=OUTPUT, reuse=False, depth_test=False):
    cfg = settings()
    path = executable()
    binary = checksum(path)
    if binary != cfg["windows_solver_sha256"]:
        raise ValueError("Unexpected solver binary. Verify the release and configuration.")
    output.mkdir(parents=True, exist_ok=True)
    # Invalidate saved trees when settings, helper programs or the adapter change.
    sources = [Path(__file__), ROOT / "scripts/postflop_engine.py",
               *sorted((ROOT / "src/all_in/solvers").glob("*.py")),
               path.parent / "tools/preflop.py", path.parent / "tools/tree_builder.py",
               *sorted((path.parent / "flops").glob("wsolver_*.txt"))]
    signature = hashlib.sha256(json.dumps([cfg, [checksum(p) for p in sources]]).encode()).hexdigest()
    report = {"signature": signature, "version": cfg["version"], "streets": {}}
    for street in streets:
        trees = {}
        for variant in (("deeper",) if depth_test else variants(street)):
            dest = output / f"{street}-{variant}.json"
            tree = json.loads(dest.read_text(encoding="utf-8")) if reuse and dest.exists() else {}
            if (tree.get("signature") != signature
                    or (tree.get("street"), tree.get("variant")) != (street, variant)):
                print(f"Solving {street} {variant}", flush=True)
                tree = dict(run_tree(path, cfg, street, variant), signature=signature)
                write(dest, tree)
            trees[variant] = tree
            print(street, variant, tree["results"], tree["metrics"], flush=True)
        if depth_test:
            return trees["deeper"]
        row = summarize(trees, cfg)
        report["streets"][street] = row
        print([(d["hand"], d["preferred"], d["stable"], d["stable_candidates"])
               for d in row["decisions"]], flush=True)
    if len(report["streets"]) == len(ROUNDS):
        if len({d["preferred"] for s in report["streets"].values() for d in s["decisions"]}) < 2:
            raise ValueError("Need at least two distinct preferred action types.")
        write(output / "summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--street", choices=ROUNDS)
    selection.add_argument("--depth-test", action="store_true",
                           help="Run the more expensive preflop-to-turn stress test separately.")
    parser.add_argument("--reuse", action="store_true", help="Reuse identical saved runs.")
    args = parser.parse_args()
    streets = [args.street] if args.street else [*reversed(ROUNDS)]
    run(["preflop"] if args.depth_test else streets, reuse=args.reuse, depth_test=args.depth_test)

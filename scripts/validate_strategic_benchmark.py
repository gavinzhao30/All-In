"""Verify the private bundle and publish aggregate coverage after validation."""

import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path

from scripts.benchmark_solver import ROUNDS, check_result
from scripts.generate_strategic_benchmark import PLAN, WORK, read
from scripts.postflop_engine import replay
from scripts.solve_preflop import write
from scripts.strategic_positions import digest, excluded_inputs, has_opponent, identity, parts
from scripts.validate_action import chips_added
from scripts.validate_history import validate_turn
from src.all_in.solvers.opensolver_client import ROOT, checksum, settings
from src.all_in.solvers.position_adapter import node_id, state_key
from src.all_in.solvers.solution import grouped, river_call_ev, validate_strategy


def lines(path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def verify(work):
    cfg, plan = settings(), read(PLAN)
    manifest = read(work / "manifest.json")
    if manifest["config_sha256"] != digest(cfg) or manifest["plan"] != plan:
        raise ValueError("Solver configuration or selection plan changed.")
    ids = manifest["ordered_ids"]
    inputs = lines(work / "inputs.jsonl")
    refs = lines(work / "references.jsonl")
    if (any(list(row["id"] for row in records) != ids for records in (inputs, refs))
            or len(set(ids)) != cfg["benchmark_positions"] or len(ids) != len(set(ids))):
        raise ValueError("Input, reference and manifest IDs do not match.")
    for name in ("inputs", "references"):
        if checksum(work / f"{name}.jsonl") != manifest[name + "_sha256"]:
            raise ValueError(f"{name} hash differs.")
    seen = excluded_inputs(ROOT, cfg)
    quotas = Counter()
    trees = Counter()
    labels = Counter()
    details = {cat: Counter() for cat in ("seat", "made", "draws", "texture", "situation", "pot_type")}
    river_checks = 0
    river_checks_by_depth = Counter()
    max_error = 0.

    @lru_cache(maxsize=24)
    def tree(key):
        stack, item = key.split("/")
        return read(work / "depths" / stack / (item + ".json"))

    paired = sorted(zip(inputs, refs, strict=True), key=lambda pair: pair[1]["tree"])
    for item, ref in paired:
        turn = item["turn"]
        if set(item) != {"id", "turn"}:
            raise ValueError("Unexpected model input fields.")
        validate_turn(turn)
        bb = turn["game"]["big_blind"]
        replay(turn, bb)
        key = identity(turn)
        if key != ref["key"] or key in seen or item["id"] != "STR-" + key[:24]:
            raise ValueError(f"Duplicate, reserved or inconsistent position {item['id']}.")
        seen.add(key)
        st = turn["table"]["street"]
        stack = turn["player"]["starting_stack"]
        depth = f"{stack/bb:g}"
        quotas[(depth, st, turn["player"]["position"])] += 1
        expected_depth = ref["tree"].split("/")[0]
        node = node_id(turn)
        if str(stack) != expected_depth or node != ref["node"]:
            raise ValueError("Incorrect solver tree or node.")
        data = tree(ref["tree"])
        actor, oop, ip, pot, eff = state_key(turn)
        target = cfg["quality"]["preflop_bb_per_100"]*bb/100 if st == "preflop" else (
            cfg["quality"]["postflop_pot_fraction"] * pot)
        if target != data["target_chips"] or actor != ref["role"]:
            raise ValueError("Unexpected solver threshold or seat.")
        check_result(data["results"], target, pot)
        origin, = [r for r in data["nodes"] if r["node"] == node]
        saved = origin["hands"][ref["hand"]]
        if not has_opponent(origin, ref["hand"], turn["table"]["community_cards"]):
            raise ValueError(f"No compatible opponent for {item['id']}.")
        if (set(parts(ref["hand"])) != set(turn["player"]["hole_cards"])
                or state_key(origin["turn"]) != (actor, oop, ip, pot, eff)
                or origin["turn"]["table"] != turn["table"]
                or origin["turn"]["action_history"] != turn["action_history"]
                or origin["turn"]["legal_actions"] != turn["legal_actions"]
                or any(ref[k] != saved[k] for k in ("strategy", "ev_chips", "reach"))
                or not ref["reach"] > 0):
            raise ValueError(f"Saved solver decision differs for {item['id']}.")
        validate_strategy(ref["strategy"], cfg["quality"]["frequency_tolerance"])
        if set(grouped(ref["strategy"])) != set(turn["legal_actions"]["available"]):
            raise ValueError("Reference is missing a legal action type.")
        for option in ref["strategy"]:
            move = {k: option[k] for k in ("action", "amount") if k in option}
            chips_added(turn, move)
        trees[ref["tree"]] += 1
        probabilities = grouped(ref["strategy"])
        labels[max(probabilities, key=probabilities.get)] += 1
        details["seat"][turn["player"]["position"]] += 1
        details["made"][ref["made"]] += 1
        details["draws"].update(ref["draws"])
        details["texture"].update(ref["texture"])
        actions = turn["action_history"][2:]
        raises = sum(x["action"] == "raise" for x in actions if x["street"] == "preflop")
        details["pot_type"][("limped", "single-raised", "three-bet", "four-bet or larger")[min(3, raises)]] += 1
        last = [x for x in actions if x["street"] == st]
        situation = ("facing all-in" if turn["legal_actions"]["call_is_all_in"] else
                     "after " + last[-1]["action"] if last else "first to act")
        details["situation"][situation] += 1
        if st == "river" and "call" in probabilities:
            call, = [a for a in ref["strategy"] if a["action"] == "call"]
            err = abs(call["ev_chips"] - river_call_ev(dict(origin, turn=turn)))
            if err > .02:
                raise ValueError(f"River call mismatch for {item['id']}.")
            max_error = max(max_error, err)
            river_checks += 1
            river_checks_by_depth[depth] += 1
    if any(quotas[(d, st, seat)] != plan["per_depth_street"]//2
           for d in cfg["positions_by_stack_bb"] for st in ROUNDS for seat in ("BB", "BTN")):
        raise ValueError("Stack, street or seat quota missed.")
    if any(n > plan["positions_per_postflop_tree"] for t, n in trees.items()
           if not t.endswith("/preflop")):
        raise ValueError("Postflop tree exceeded its position cap.")
    if (set(river_checks_by_depth) != set(cfg["positions_by_stack_bb"])
            or set(labels) != {"fold", "check", "call", "bet", "raise"}):
        raise ValueError("Incomplete river audit or preferred action coverage.")
    stacks = {d: {s: sum(quotas[(d, s, seat)] for seat in ("BB", "BTN")) for s in ROUNDS}
              for d in sorted(cfg["positions_by_stack_bb"], key=float)}
    metrics = Counter()
    peaks = {}
    for key in trees:
        data = tree(key)
        street = "preflop" if key.endswith("/preflop") else key.rsplit("-", 1)[1]
        m = data["metrics"]
        peaks[street] = max(peaks.get(street, 0), m.get("peak_mib", 0))
        metrics[street] += m.get("cpu_seconds", 0)
    coverage = {"positions": len(ids), "stack_by_street": stacks, "leading_action": labels,
                "trees": len(trees), "cpu_seconds": metrics, "peak_working_set_mib": peaks,
                "river_ev_checks": river_checks, "river_ev_checks_by_stack": river_checks_by_depth,
                "max_river_ev_error_chips": max_error, **details}
    write(work / "coverage.json", coverage)
    print(json.dumps(coverage, indent=2))
    return coverage


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=WORK)
    verify(parser.parse_args().output)

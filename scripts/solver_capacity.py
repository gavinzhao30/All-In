"""Estimate flop memory with real ranges and validate a second effective stack."""

from copy import deepcopy
import argparse
import json

from scripts.benchmark_solver import (
    check_result, conditional_ranges, decision, solve_street, turns_for,
)
from scripts.solve_preflop import OUTPUT, checked_exe, run_preflop, write
from src.all_in.solvers.opensolver_client import OpenSolverClient, preflop_script, settings
from src.all_in.solvers.position_adapter import postflop_script


def street_estimate(cfg, source, line, street):
    local = deepcopy(cfg)
    local["cases"][street]["previous"][0] = line
    # Estimation only needs the root, before any street action.
    local["cases"][street]["decisions"] = local["cases"][street]["decisions"][:1]
    root = turns_for(local, street)[0]
    commands = postflop_script(local, root, conditional_ranges(source, line))
    with OpenSolverClient(checked_exe(local), 90) as client:
        client.verify(local)
        return client.estimate(commands)


def estimates(cfg, source):
    rows = []
    paths = [["c", "x"], [200, "c"], [250, "c"], [300, "c"], [250, 1000, "c"]]
    if cfg["stack"] > 2500:
        paths.append([250, 1000, 2500, "c"])
    for path in paths:
        values = {st: street_estimate(cfg, source, path, st) for st in ("flop", "turn", "river")}
        rows.append({"preflop": path, "estimated_mib": values})
    return rows


def distribution(cfg):
    quotas = cfg["positions_by_stack_bb"]
    if (sum(quotas.values()) != cfg["benchmark_positions"]
            or any(type(n) is not int or n <= 0 for n in quotas.values())):
        raise ValueError("Invalid stack allocation.")
    return sorted((float(bb), n) for bb, n in quotas.items())


def preflop_estimates(cfg):
    exe = checked_exe(cfg)
    rows = []
    for bb, n in distribution(cfg):
        chips = bb * cfg["big_blind"]
        if not chips.is_integer() or chips <= cfg["big_blind"]:
            raise ValueError("Invalid starting stack.")
        commands = preflop_script(exe, dict(cfg, stack=int(chips)))
        with OpenSolverClient(exe, 120) as client:
            client.verify(cfg)
            rows.append(dict(stack_bb=bb, positions=n, estimated_mib=client.estimate(commands)))
    return rows


def run(estimate_only=False):
    cfg = settings()
    output = OUTPUT / "short"
    deep = run_preflop(cfg, reuse=True)
    by_stack = {"preflop": preflop_estimates(cfg), "100bb": estimates(cfg, deep)}
    cfg["stack"] = 1250
    source = run_preflop(cfg, reuse=True, output=output)
    by_stack["12.5bb"] = estimates(cfg, source)
    print(json.dumps(by_stack, indent=2), flush=True)
    if estimate_only:
        return
    cfg["cases"]["flop"].update(previous=[[250, "c"]], decisions=[["Th 9h", []]])
    check_result(source["results"], source["target_chips"], 0)
    tree = solve_street(source, cfg, "flop", turns_for(cfg, "flop"))
    write(output / "flop.json", tree)
    summary = {"estimates": by_stack, "stack": cfg["stack"],
               "decision": decision(tree["nodes"][0], cfg)}
    for key, data in [("preflop", source), ("flop", tree)]:
        summary[key] = {k: data[k] for k in ("metrics", "results", "target_chips")}
    write(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--estimates", action="store_true",
                        help="Use solved preflop ranges and skip the short-stack flop solve.")
    run(parser.parse_args().estimates)

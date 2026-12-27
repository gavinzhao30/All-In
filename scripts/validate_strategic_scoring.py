"""Exercise scoring on synthetic replies and measure interpolation against development solves."""

import argparse
from statistics import mean

from scripts.benchmark_solver import check_result, probe_result
from scripts.generate_strategic_benchmark import read
from scripts.score_strategic import evaluate, load_cases, load_rules
from scripts.solve_preflop import OUTPUT, checked_exe, write
from scripts.strategic_positions import encoded
from scripts.validate_action import chips_added
from src.all_in.solvers.ev import loss
from src.all_in.solvers.opensolver_client import ROOT, OpenSolverClient, settings
from src.all_in.solvers.position_adapter import state_key
from src.all_in.solvers.solution import extract, grouped


def synthetic(cases, policy):
    threshold = load_rules()["support_threshold"]
    records = []
    for key, (_, ref) in cases.items():
        strategy = ref["strategy"]
        probabilities = grouped(strategy)
        if policy == "best_ev":
            option = max(strategy, key=lambda a: a["ev_chips"])
        else:
            kinds = [kind for kind, freq in probabilities.items() if freq >= threshold]
            choose = max if policy == "preferred" else min
            kind = choose(kinds, key=probabilities.get)
            option = max((a for a in strategy if a["action"] == kind),
                         key=lambda a: a["frequency"])
        action = {k: option[k] for k in ("action", "amount") if k in option}
        records.append({"id": key, "raw_reply": encoded(action).decode()})
    return records


def validate_policies():
    cases = load_cases()
    results = {}
    for policy in ("preferred", "supported", "best_ev"):
        rows, report = evaluate(cases, synthetic(cases, policy))
        totals = report["overall"]
        if not report["complete"] or totals["direct"]["count"] != len(cases):
            raise ValueError(f"Incomplete synthetic policy {policy}.")
        if policy == "best_ev":
            if any(row["ev"]["loss_bb"] != 0 or row["ev"]["loss_pct_pot"] != 0 for row in rows):
                raise ValueError("Best available action must have zero loss.")
        elif totals[policy]["hits"] != len(cases):
            raise ValueError(f"Failed synthetic policy {policy}.")
        for field in ("stack_bb", "street", "reference_action"):
            groups = report["by_" + field].values()
            if sum(group["evaluated"] for group in groups) != len(cases):
                raise ValueError(f"Inconsistent totals by {field}.")
        results[policy] = totals
        if policy == "preferred":
            losses = [row["ev"]["loss_bb"] for row in rows]
            large = [v for v in losses if v > 10]
            totals["above_10_bb"] = {"count": len(large), "sum_bb": sum(large),
                                    "fraction_of_loss": sum(large)/sum(losses) if sum(losses) else None}
        print(policy, totals["evaluated"], totals["preferred"]["hits"],
              totals["supported"]["hits"], totals["direct"]["loss_bb"], flush=True)
    return results


def raise_probe(base, amount, cfg):
    """Add one raise total to an existing river line and retain the all-in response."""
    node = next(n for n in base["nodes"] if n["node"] == "r:0:b250")
    turn = node["turn"]
    move = {"action": "raise", "amount": amount}
    chips_added(turn, move)
    _, _, _, pot, stack = state_key(turn)
    commands = base["commands"].copy()
    if commands[-1] != "build_tree" or f"add_line 250 625 {stack}" not in commands:
        raise ValueError("Unexpected river development tree.")
    commands.insert(-1, f"add_line 250 {amount} {stack}")
    with OpenSolverClient(checked_exe(cfg), cfg["timeout_seconds"]) as client:
        client.verify(cfg)
        results = client.solve(commands, base["target_chips"], cfg["memory_gib"] * 1024)
        check_result(results, base["target_chips"], pot)
        exact = extract(client, turn, cfg["quality"])
    errors, loss_errors = [], []
    bb = cfg["big_blind"]
    if node["hands"].keys() != exact["hands"].keys():
        raise ValueError("River hand sets differ.")
    for hand, info in node["hands"].items():
        predicted = loss(info["strategy"], move, bb, turn["table"]["pot"])
        actual = loss(exact["hands"][hand]["strategy"], move, bb, turn["table"]["pot"])
        if predicted["method"] != "linear" or actual["method"] != "direct":
            raise ValueError("Missing raise bracket or exact value.")
        errors.append(abs(actual["ev_chips"] - predicted["ev_chips"]) / bb)
        loss_errors.append(abs(actual["loss_bb"] - predicted["loss_bb"]))
    return dict(size=amount, hands=len(errors), mean_abs_ev_error_bb=mean(errors),
                max_abs_ev_error_bb=max(errors), mean_abs_loss_error_bb=mean(loss_errors),
                max_abs_loss_error_bb=max(loss_errors))


def validate_sizes():
    cfg = settings()
    comparisons = []
    for street, sizes in cfg["ev"]["probe_chips"].items():
        base = read(OUTPUT / f"{street}.json")
        check_result(base["results"], base["target_chips"], state_key(base["nodes"][0]["turn"])[3])
        for size in sizes:
            exact = read(OUTPUT / f"{street}-bet-{size}.json")
            if exact["source"] != base["source"] or exact["probe"] != size:
                raise ValueError("Unexpected development reference.")
            check_result(exact["results"], base["target_chips"], state_key(base["nodes"][0]["turn"])[3])
            result = probe_result(base, exact, cfg)
            result.pop("metrics")
            comparisons.append(dict(result, street=street, action="bet"))
    river = read(OUTPUT / "river.json")
    for amount in (700, 875):
        comparisons.append(dict(raise_probe(river, amount, cfg), street="river", action="raise"))
    for row in comparisons:
        print(row, flush=True)
    return comparisons


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", action="store_true", help="Also run local exact-size probes.")
    args = parser.parse_args()
    data = {"synthetic": validate_policies()}
    if args.sizes:
        data["comparisons"] = validate_sizes()
    write(ROOT / "runs/strategic-scoring-validation.json", data)

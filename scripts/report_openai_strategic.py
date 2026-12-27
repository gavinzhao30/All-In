"""Audit saved strategic journals and publish aggregate results, entirely offline."""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from math import isclose
from statistics import mean

from scripts.generate_strategic_benchmark import output_lines, read
from scripts.run_openai_pilot import has_reply
from scripts.run_openai_strategic import ROOT, RUNS, prepare
from scripts.score_strategic import digest, evaluate, first_replies, lines, load_rules
from src.all_in.clients.budget import Budget, Usage
from src.all_in.clients.decision import validate_reply
from src.all_in.scoring.aggregate import aggregate, distribution, summarize
from src.all_in.scoring.strategic import score_position


def audit(directory, settings, cases, plan, mode):
    if read(directory / "plan.json") != plan or plan["ids"] != list(cases):
        raise ValueError("Run schedule changed.")
    budget = Budget(settings)
    signature = digest(plan)
    entries, replies, response_ids = {}, {}, set()
    for i in range(plan["shards"]):
        name = f"decisions-{i:03d}"
        journal = lines(directory / (name + ".jsonl"))
        header = journal[0]
        if (header["event"] != "run" or header["run_id"] != name or header["mode"] != mode
                or header["suite_digest"] != signature or header["settings"] != plan["settings"]
                or hashlib.sha256(header["instructions"].encode()).hexdigest() != plan["prompt_sha256"]):
            raise ValueError("Journal header mismatch.")
        expected = {k: cases[k] for k in plan["ids"][i::plan["shards"]]}
        batch = first_replies(journal, expected)
        if batch.keys() != expected.keys():
            raise ValueError("Incomplete journal.")
        for entry in journal[1:]:
            if not has_reply(entry):
                continue
            key = entry["decision_id"]
            if key in entries or entry["case_id"] != key:
                raise ValueError("Duplicate or mismatched reply.")
            if mode == "live":
                rid = entry["response_id"]
                if not rid or rid in response_ids or entry["returned_model"] != settings.model:
                    raise ValueError("Missing or duplicate response ID or unexpected model.")
                response_ids.add(rid)
            actual = validate_reply(cases[key][0], batch[key])
            if actual != (entry["status"], entry["action"], entry["chips_added"]):
                raise ValueError("Saved validation disagrees with replay.")
            if (entry["billing_uncertain"] or not entry["usage"]
                    or budget.cost(Usage(**entry["usage"])) != Decimal(entry["cost_usd"])):
                raise ValueError("Unverified usage or cost.")
            entries[key] = entry
        replies.update(batch)
    return entries, replies


def accounting(records, settings):
    tokens = {k: sum(r["usage"][k] for r in records) for k in Usage.__annotations__}
    cached = tokens["cached_tokens"]
    usd = ((tokens["input_tokens"] - cached) * Decimal(settings.input_per_million_usd)
           + cached * Decimal(settings.cached_per_million_usd)
           + tokens["output_tokens"] * Decimal(settings.output_per_million_usd)) / 1_000_000
    if usd != sum(Decimal(r["cost_usd"]) for r in records):
        raise ValueError("Token totals do not reproduce recorded cost.")
    return dict(replies=len(records), tokens=tokens, cost_usd=str(usd),
                latency_ms=distribution([r["latency_ms"] for r in records]))


def cross_check(cases, entries, rows, overall, rules):
    """Recompute frequencies and size EV from raw strategy rows without scorer helpers."""
    counts, losses, percentages = Counter(), [], []
    if len(rows) != len(cases) or list(cases) != [r["id"] for r in rows]:
        raise ValueError("Incomplete or reordered scores.")
    for row in rows:
        key = row["id"]
        turn, ref = cases[key]
        if entries[key]["status"] != "valid":
            if row["outcome"] != "invalid" or row["ev"] is not None:
                raise ValueError("Invalid reply received credit.")
            continue
        move = json.loads(entries[key]["raw_reply"])
        action = move["action"]
        options = ref["strategy"]
        weights = Counter()
        for option in options:
            weights[option["action"]] += option["frequency"]
        preferred = max(weights.values()) - weights[action] <= rules["frequency_tolerance"]
        supported = preferred or weights[action] >= rules["support_threshold"]
        counts.update(legal=1, preferred=int(preferred), supported=int(supported))
        if (preferred, supported) != (row["preferred"], row["supported"]):
            raise ValueError("Frequency verification failed.")
        grid = {a.get("amount", 0): a["ev_chips"] for a in options if a["action"] == action}
        size = move.get("amount", 0)
        if size in grid:
            method, value = "direct", grid[size]
        elif min(grid) < size < max(grid):
            left = max(x for x in grid if x < size)
            right = min(x for x in grid if x > size)
            method = "linear"
            value = ((right-size)*grid[left] + (size-left)*grid[right]) / (right-left)
        else:
            method, value = "unavailable", None
        counts[method] += 1
        if method != row["ev"]["method"]:
            raise ValueError("EV method mismatch.")
        if value is not None:
            delta = max(a["ev_chips"] for a in options) - value
            losses.append(delta / turn["game"]["big_blind"])
            percentages.append(delta * 100 / turn["table"]["pot"])
            if not (isclose(losses[-1], row["ev"]["loss_bb"], abs_tol=1e-9)
                    and isclose(percentages[-1], row["ev"]["loss_pct_pot"], abs_tol=1e-9)):
                raise ValueError("EV verification failed.")
    if (overall["evaluated"] != len(cases) or overall["legal"] != counts["legal"]
            or overall["ev_coverage"]["unavailable"] != counts["unavailable"]
            or overall["ev_coverage"]["available"] != len(losses)
            or any(overall[m]["count"] != counts[m] for m in ("direct", "linear"))
            or any(overall[m]["hits"] != counts[m] for m in ("preferred", "supported"))):
        raise ValueError("Metric counts disagree.")
    for unit, values in (("loss_bb", losses), ("loss_pct_pot", percentages)):
        if values and not isclose(mean(values), overall["combined"][unit]["mean"], abs_tol=1e-9):
            raise ValueError("Aggregate EV mismatch.")


def report(directory, settings, cases, plan, mode):
    entries, replies = audit(directory, settings, cases, plan, mode)
    rules = load_rules()
    rows = [score_position(turn, ref, replies[k], rules) for k, (turn, ref) in cases.items()]
    depths = sorted({r["stack_bb"] for r in rows}, key=float)
    result = aggregate(rows, depths)
    if not result["complete"]:
        raise ValueError("Missing decisions or excluded references.")
    cross_check(cases, entries, rows, result["overall"], rules)
    # A compact file carries text only. Do not discard envelope-level failure information.
    compact = all(reply.status == "completed" and isinstance(reply.text, str) for reply in replies.values())
    if compact:
        records = [dict(id=k, input_sha256=e["input_sha256"], raw_reply=e["raw_reply"])
                   for k, e in entries.items()]
        if evaluate(cases, records)[0] != rows:
            raise ValueError("Model-independent replay differs from journal scoring.")
    pilot = plan["pilot"]
    flagged = set(plan["sensitivity_ids"])
    records = [entries[key] for key in cases]
    result.update(mode=mode, settings=plan["settings"], benchmark=plan["benchmark"],
                  plan_sha256=digest(plan), prompt_sha256=plan["prompt_sha256"],
                  scoring_sha256=digest(rules), compact_replay_verified=compact,
                  accounting=accounting(records, settings),
                  pilot=accounting(records[:pilot], settings),
                  remaining=accounting(records[pilot:], settings),
                  pilot_metrics=summarize(rows[:pilot]),
                  sensitivity_sha256=digest(plan["sensitivity_ids"]),
                  flagged=summarize([r for r in rows if r["id"] in flagged]),
                  without_flagged=summarize([r for r in rows if r["id"] not in flagged]),
                  invalid_reasons=dict(Counter(r["reason"] for r in rows if r["outcome"] == "invalid")))
    checkpoint = read(directory / "pilot.json")
    if (checkpoint["overall"] != result["pilot_metrics"]
            or Decimal(checkpoint["pilot_usd"]) != Decimal(result["pilot"]["cost_usd"])
            or checkpoint["tokens"] != result["pilot"]["tokens"]):
        raise ValueError("Pilot did not replay.")
    for street, group in result["by_street"].items():
        group["accounting"] = accounting([entries[r["id"]] for r in rows if r["street"] == street], settings)
    for row in rows:
        turn, ref = cases[row["id"]]
        row["choice"] = row.get("action", {}).get("action", "invalid")
        row["seat"] = turn["player"]["position"]
        row["made"] = ref["made"]
        row["call_is_all_in"] = turn["legal_actions"]["call_is_all_in"]
    for field in ("choice", "seat", "made", "call_is_all_in", "outcome"):
        result["by_" + field] = {
            str(label): summarize([r for r in rows if r[field] == label])
            for label in sorted({r[field] for r in rows})
        }
    result["action_matrix"] = {
        label: dict(Counter(r["choice"] for r in rows if r["reference_action"] == label))
        for label in result["by_reference_action"]
    }
    result["all_in"] = summarize([r for r in rows if r.get("all_in")])
    result["unsupported_matrix"] = {
        label: dict(Counter(r["choice"] for r in rows
                            if r["reference_action"] == label and r["outcome"] == "unsupported"))
        for label in result["by_reference_action"]
    }
    losses = [r["ev"]["loss_bb"] for r in rows if r["ev"] and r["ev"]["loss_bb"] is not None]
    result["loss_tail"] = dict(zero=losses.count(0), above_10_bb=sum(v > 10 for v in losses),
                               share_of_loss_above_10_bb=(sum(v for v in losses if v > 10)/sum(losses)
                                                         if sum(losses) else None))
    missing = Counter()
    for row in rows:
        if row["ev"] and row["ev"]["method"] == "unavailable":
            strategy = cases[row["id"]][1]["strategy"]
            minimum = min(a["amount"] for a in strategy if a["action"] == row["choice"])
            side = "below" if row["action"]["amount"] < minimum else "above"
            missing[row["choice"] + "_" + side + "_grid"] += 1
    result["unavailable_reasons"] = dict(missing)
    output_lines(directory / "scores.jsonl", rows)
    result["scores_sha256"] = digest(rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Export aggregate live results to reports.")
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    if args.mock and args.publish:
        parser.error("Cannot publish mock decisions.")
    mode = "mock" if args.mock else "live"
    directory = RUNS / mode
    data = report(directory, *prepare(), mode)
    path = ROOT / "reports/openai_strategic_v1.json" if args.publish else directory / "summary.json"
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(path, data["accounting"], data["overall"])

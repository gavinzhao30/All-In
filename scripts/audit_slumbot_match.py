"""Verify and score one complete chronological Slumbot dataset, including session one."""

import argparse
import gzip
import hashlib
import json
import shutil
from collections import Counter
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from statistics import median

from src.all_in.clients import Settings
from src.all_in.clients.budget import Budget, Usage
from src.all_in.clients.decision import TRANSIENT_ERRORS
from src.all_in.slumbot import Session
from src.all_in.slumbot.journal import hand_key, write_json
from src.all_in.slumbot.scoring import load_hands, score


def require(condition, message):
    if not condition:
        raise ValueError(message)


def export(source, target):
    """Copy only the public records. Compress the input-heavy decision stream."""
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    require(manifest["stop_reason"] != "running", "Run is still active.")
    target.mkdir(exist_ok=True, parents=True)
    for name in ("manifest.json", "hands.jsonl", "messages.jsonl"):
        shutil.copyfile(source / name, target / name)
    log = source / (manifest["plan"]["run_id"] + ".jsonl")
    with log.open("rb") as raw, gzip.GzipFile(target / "decisions.jsonl.gz", "wb", mtime=0) as out:
        shutil.copyfileobj(raw, out)


def verify_action(stream, event, view, session, budget, usage, latency, statuses, deal):
    key = event["decision_id"]
    sid, n = hand_key(event["hand_id"])
    suffix = f"-deal{deal}" if deal > 1 else ""
    require(key == f"s{sid}-h{n}-a{len(view['action_history'])}{suffix}", "Wrong decision ID.")
    expected = json.dumps(view, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(expected.encode()).hexdigest()
    attempt = 0
    while True:
        attempt += 1
        start = json.loads(next(stream))
        result = json.loads(next(stream))
        require(start["event"] == "start" and start["input"] == expected, "Incorrect visible input.")
        require(result["event"] == "result", "Missing model result.")
        for row in (start, result):
            require(row["decision_id"] == key and row["input_sha256"] == digest
                    and row["match_id"] == f"s{sid}" and row["hand_number"] == n
                    and row["attempt"] == attempt and row["run_id"] == event["run_id"],
                    "Inconsistent model request.")
        statuses[result["status"]] += 1
        latency.append(result["latency_ms"])
        budget.reserved += Decimal(start["maximum_usd"])
        cost = None
        if result["usage"] is not None:
            usage.update(result["usage"])
            cost = budget.cost(Usage(**result["usage"]))
            require(cost == Decimal(result["cost_usd"]), "Incorrect API cost.")
        budget.settle(Decimal(start["maximum_usd"]), cost)
        require(budget.spent == Decimal(result["cumulative_usd"]), "Incorrect cumulative cost.")
        if result["status"] not in TRANSIENT_ERRORS and result["status"] != "http_403":
            break
    require(result["status"] == "valid" and json.loads(result["raw_reply"]) == result["action"],
            "Invalid or altered model choice.")
    require(session.encode(result["action"]) == event["increment"], "Incorrect submitted move.")


def audit(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    plan = manifest["plan"]
    settings = Settings(**plan["settings"])
    budget = Budget(settings)
    hands = list(load_hands(folder / "hands.jsonl"))
    require(len(hands) == manifest["completed"] and len(hands) > 0, "Incomplete settlement ledger.")
    usage, statuses = Counter(), Counter()
    latency = []
    checks = requests = decisions = completed = 0
    view = None
    session = None
    interruptions = []
    interrupted_decisions = 0
    interrupted_cost = Decimal(0)
    actions = Counter()
    deal = 1
    before_deal = None
    server_total = server_count = 0
    with gzip.open(folder / "decisions.jsonl.gz", "rt", encoding="utf-8") as stream:
        header = json.loads(next(stream))
        require(header["settings"] == plan["settings"] and header["run_id"] == plan["run_id"]
                and hashlib.sha256(header["instructions"].encode()).hexdigest() == plan["prompt_sha256"],
                "Decision configuration differs from the manifest.")
        for event in load_hands(folder / "messages.jsonl"):
            requests += 1
            sid, number = hand_key(completed + 1)
            require(event["request_id"] == requests and event["hand_id"] == completed + 1
                    and event["session_id"] == sid and event["hand_number"] == number
                    and event["run_id"] == plan["run_id"], "Nonconsecutive request.")
            if view is None:
                require(event["increment"] is None and event["decision_id"] is None, "Expected a deal.")
                if number == 1 and deal == 1:
                    session = Session()
                    # The continuation connected to a fresh server session after hand 50.
                    if sid == 2:
                        server_count = server_total = 0
                if "excluded_attempt" in event:
                    before_deal = deepcopy(session)
            else:
                prior = budget.spent
                verify_action(stream, event, view, session, budget, usage, latency, statuses, deal)
                decisions += 1
                if "excluded_attempt" in event:
                    interrupted_decisions += 1
                    interrupted_cost += budget.spent - prior
                else:
                    actions[event["increment"][0]] += 1
            response = event["response"]
            if response is None:
                require(event.get("excluded_attempt") == requests and before_deal is not None,
                        "Unexplained interruption.")
                interruptions.append({"request_id": requests, "hand_id": completed + 1,
                                      "reason": "unconfirmed_slumbot_request"})
                session, before_deal, view = before_deal, None, None
                server_total = server_count = 0
                deal += 1
                continue
            require(not {"token", "baseline_winnings", "session_baseline_total"}.intersection(response),
                    "Unexpected private server field.")
            view = session.receive(number, response)
            if "result" in view:
                require("excluded_attempt" not in event, "Excluded a settled hand.")
                deal = 1
                row = hands[completed]
                require(row["visible"] == view and row["included"] and row["status"] == "settled"
                        and row["hand_id"] == completed + 1 and row["run_id"] == plan["run_id"],
                        "Incorrect hand or settlement.")
                server_total += view["result"]["player_net"]
                server_count += 1
                if "session_total" in response:
                    require(response["session_total"] == server_total
                            and response["session_num_hands"] == server_count, "Server totals differ.")
                    checks += 1
                completed += 1
                view = None
        require(next(stream, None) is None and view is None and completed == len(hands),
                "Unmatched request or incomplete hand.")
    require(usage == manifest["tokens"] and budget.spent == Decimal(manifest["metered_usd"])
            and decisions == manifest["decisions"] and len(latency) == manifest["attempts"],
            "Incorrect usage totals.")
    extras = Decimal(0)
    pending = {}
    for row in load_hands(folder / "excluded" / (plan["run_id"] + ".jsonl")):
        if row["event"] == "start":
            pending[row["decision_id"]] = Decimal(row["maximum_usd"])
        elif row["event"] == "result" and row["usage"]:
            extras += budget.cost(Usage(**row["usage"]))
            del pending[row["decision_id"]]
    outside = extras + sum(pending.values())
    require(outside == Decimal(manifest["excluded_cost_and_reservation_usd"])
            and budget.reserved + outside == Decimal(manifest["reserved_usd"]), "Reservation mismatch.")
    result = score(hands)
    sessions = Counter()
    for row in hands:
        sessions[row["session_id"]] += row["net_chips"]
    result.update(
        manifest=manifest, requests=requests, server_checks=checks, responses=statuses,
        interrupted_deals=interruptions,
        interrupted_decisions=interrupted_decisions, interrupted_cost_usd=str(interrupted_cost),
        scored_actions=dict(actions),
        median_latency_ms=median(latency), session_net_chips=list(sessions.values()),
        excluded_spend_usd=str(extras), total_metered_usd=str(budget.spent + extras),
        unknown_charge_reserve_usd=str(budget.reserved + sum(pending.values())),
        shortfall=plan["protocol"]["target_hands"] - completed,
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--export-from", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.export_from:
        export(args.export_from, args.dataset)
    result = audit(args.dataset)
    write_json(args.output, result)
    print(result["overall"], result["total_metered_usd"])

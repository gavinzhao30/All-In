"""Reproduce the one-session Slumbot pilot budget from sanitized logs, offline."""

import argparse
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from src.all_in.clients import Settings
from src.all_in.clients.budget import Budget, Usage
from src.all_in.slumbot import HANDS_PER_SESSION, Session
from src.all_in.slumbot.scoring import load_hands


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    plan = manifest["plan"]
    run_id = plan["run_id"]
    budget = Budget(Settings(**plan["settings"]))
    journal = load_hands(folder / (run_id + ".jsonl"))
    header = next(journal)
    require(header["settings"] == plan["settings"] and header["run_id"] == run_id
            and hashlib.sha256(header["instructions"].encode()).hexdigest() == plan["prompt_sha256"],
            "Decision settings or instructions differ from the plan.")
    inputs = {}
    valid = {}
    counts = Counter()
    costs = Counter()
    latency = []
    attempts = 0
    unmetered = 0
    for entry in journal:
        key = entry["decision_id"]
        require(entry["run_id"] == run_id, "Unexpected run ID.")
        if entry["event"] == "start":
            raw = entry["input"]
            require(hashlib.sha256(raw.encode()).hexdigest() == entry["input_sha256"],
                    "Incorrect input hash.")
            require(inputs.setdefault(key, raw) == raw, "Retry changed model input.")
            attempts += 1
            continue
        require(entry["event"] == "result" and key in inputs, "Missing decision or unexpected block.")
        latency.append(entry["latency_ms"])
        if entry["usage"] is None:
            unmetered += 1
        else:
            usage = Usage(**entry["usage"])
            charge = budget.cost(usage)
            require(charge == Decimal(entry["cost_usd"]), "Incorrect token cost.")
            costs[entry["hand_number"]] += charge
            counts.update(entry["usage"])
        if entry["status"] == "valid":
            require(key not in valid and json.loads(entry["raw_reply"]) == entry["action"],
                    "Decision repeated or action changed.")
            valid[key] = entry["action"]

    session = Session()
    hands = list(load_hands(folder / "hands.jsonl"))
    require(len(hands) == HANDS_PER_SESSION == manifest["completed"], "Expected one full session.")
    seats = Counter()
    total = 0
    server_checks = 0
    view = None
    for event in load_hands(folder / "messages.jsonl"):
        n = event["hand_number"]
        require(event["session_id"] == 1 and event["run_id"] == run_id and event["hand_id"] == n,
                "Unexpected hand key.")
        if view is not None:
            key = event["decision_id"]
            require(json.loads(inputs.pop(key)) == view, "Model view differs from public history.")
            require(session.encode(valid.pop(key)) == event["increment"], "Move changed in transit.")
        else:
            require(event["increment"] is None, "New hand expected.")
        reply = event["response"]
        view = session.receive(n, reply)
        if "result" in view:
            hand = hands[n - 1]
            require(view == hand["visible"] and view["result"]["player_net"] == hand["net_chips"]
                    and hand["included"] and hand["status"] == "settled", "Settlement mismatch.")
            seats[view["player"]["position"]] += 1
            total += hand["net_chips"]
            if "session_total" in reply:
                require(reply["session_total"] == total and reply["session_num_hands"] == n,
                        "Server totals differ.")
                server_checks += 1
            view = None
    require(not inputs and not valid and len(session.history) == len(hands) and len(seats) == 2,
            "Incomplete replay or seat coverage.")
    spent = sum(costs.values())
    require(spent == Decimal(manifest["metered_usd"]) and dict(counts) == manifest["tokens"],
            "Usage does not reconcile.")
    forecast = spent * plan["protocol"]["sessions"]
    padded = forecast * Decimal("1.05")
    extra = Decimal(0)
    pending = {}
    for row in load_hands(folder / "excluded" / (run_id + ".jsonl")):
        if row["event"] == "start":
            pending[row["decision_id"]] = Decimal(row["maximum_usd"])
        elif row["event"] == "result" and row["usage"]:
            extra += budget.cost(Usage(**row["usage"]))
            del pending[row["decision_id"]]
    reserve = sum(pending.values(), Decimal(0))
    require(extra + reserve == Decimal(manifest["excluded_cost_and_reservation_usd"]),
            "Excluded charges and pending requests do not reconcile.")
    allocation = padded + extra + reserve
    return {
        "hands": len(hands), "seats": seats, "server_checks": server_checks,
        "decisions": manifest["decisions"], "attempts": attempts, "unmetered_attempts": unmetered,
        "tokens": counts, "mean_latency_ms": sum(latency) / len(latency),
        "elapsed_seconds": manifest["elapsed_seconds"], "metered_usd": str(spent),
        "cost_per_hand_usd": str(spent / len(hands)),
        "cost_per_25_hands_usd": [str(sum(costs[i] for i in range(start, start + 25)))
                                  for start in range(1, len(hands) + 1, 25)],
        "forecast_usd": str(forecast), "forecast_with_5pct_usd": str(padded),
        "excluded_usd": str(extra), "pending_reserve_usd": str(reserve),
        "allocation_usd": str(allocation), "headroom_usd": str(budget.limit - allocation),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder), indent=2))

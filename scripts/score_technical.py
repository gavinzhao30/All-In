"""First-reply scoring and shareable data for the v1 technical evaluation."""

import hashlib
import math
import statistics
from collections import Counter
from dataclasses import asdict
from decimal import Decimal

from scripts.generate_preflop import digest
from scripts.validate_benchmark import FROZEN_V1
from scripts.validate_history import parse_json
from src.all_in.clients.budget import Usage


STAGES = ("completion", "json", "schema", "action", "amount")
FAILED = {
    "incomplete": "completion", "unexpected_output": "completion", "refusal": "completion",
    "invalid_json": "json", "invalid_schema": "schema", "unavailable_action": "action",
    "illegal_amount": "amount",
}


def score(key, turn, replies, batch):
    """Score one position. All returned replies count toward usage, only one toward quality."""
    first = replies[0]
    status = first["status"]
    failure = None if status == "valid" else FAILED[status]
    action = first["action"]
    name = action["action"] if action else None
    checks = dict.fromkeys(STAGES)
    for stage in STAGES:
        if stage == failure:
            checks[stage] = False
            break
        if stage != "amount" or name in ("bet", "raise"):
            checks[stage] = True
    # Invalid amounts have no accepted action, but the schema and action passed.
    if failure == "amount":
        name = parse_json(first["raw_reply"])["action"]
    metered = [r for r in replies if r["usage"] is not None]
    cost = sum((Decimal(r["cost_usd"]) for r in metered), Decimal(0))
    return {
        "id": key, "street": turn["table"]["street"], "batch": batch,
        "input_sha256": digest(turn), "history_hands": len(turn["match_history"]),
        "status": status, "checks": checks, "action": action, "sizing_type": (
            name if name in ("bet", "raise") else None),
        "chips_added": first["chips_added"],
        "all_in": first["chips_added"] == turn["player"]["remaining_stack"],
        "latency_ms": first["latency_ms"], "model_replies": len(replies),
        "last_status": replies[-1]["status"], "unmetered_replies": len(replies) - len(metered),
        "tokens": {k: sum(r["usage"][k] for r in metered) for k in Usage.__annotations__},
        "cost_usd": format(cost, "f"),
    }


def counts(values):
    applicable = [value for value in values if value is not None]
    return {"passed": sum(applicable), "applicable": len(applicable)}


def summary(rows):
    latency = sorted(r["latency_ms"] for r in rows)
    actions = Counter(r["action"]["action"] for r in rows if r["action"])
    all_ins = Counter(r["action"]["action"] for r in rows if r["all_in"])
    return {
        "positions": len(rows),
        "passed": sum(r["status"] == "valid" for r in rows),
        "checks": {s: counts(r["checks"][s] for r in rows) for s in STAGES},
        "sizing": {a: counts(r["checks"]["amount"] for r in rows if r["sizing_type"] == a)
                   for a in ("bet", "raise")},
        "actions": {a: actions[a] for a in ("fold", "check", "call", "bet", "raise")},
        "all_in": {a: all_ins[a] for a in ("call", "bet", "raise")},
        "latency_ms": {
            "mean": round(statistics.mean(latency), 3),
            "median": round(statistics.median(latency), 3),
            "p95": latency[math.ceil(.95 * len(rows)) - 1],
        },
        "model_replies": sum(r["model_replies"] for r in rows),
        "unmetered_replies": sum(r["unmetered_replies"] for r in rows),
        "tokens": {k: sum(r["tokens"][k] for r in rows) for k in Usage.__annotations__},
        "cost_usd": format(sum(Decimal(r["cost_usd"]) for r in rows), "f"),
    }


def build_report(settings, prompt, turns, pilot, grouped, mode):
    if set(grouped) != set(turns) or len(turns) != 100 or not all(grouped.values()):
        raise ValueError("Expected one or more replies for each of the 100 distinct positions.")
    rows = [score(k, t, grouped[k], "pilot" if k in pilot else "main") for k, t in turns.items()]
    return {
        "suite_sha256": FROZEN_V1, "mode": mode, "settings": asdict(settings),
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "scoring": "First model reply per ID. Null checks are inapplicable or unreached.",
        "accounting": "Usage across all metered model replies. Latency of first reply in ms.",
        "overall": summary(rows),
        "by_batch": {b: summary([r for r in rows if r["batch"] == b]) for b in ("pilot", "main")},
        "by_street": {s: summary([r for r in rows if r["street"] == s])
                      for s in ("preflop", "flop", "turn", "river")},
        "positions": rows,
    }

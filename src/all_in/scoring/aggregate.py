"""Aggregate first responses, keeping unavailable EVs out of loss statistics."""

from collections import Counter
from math import ceil
from statistics import mean, median

from scripts.postflop_engine import ROUNDS


def distribution(values):
    if not values:
        return None
    return {"mean": mean(values), "median": median(values),
            "p95": sorted(values)[ceil(.95 * len(values)) - 1]}


def rate(count, denominator):
    return count / denominator if denominator else None


def summarize(rows):
    outcomes = Counter(r["outcome"] for r in rows)
    legal = [r for r in rows if r["ev"] is not None]
    evaluated = len(legal) + outcomes["invalid"]
    result = {"selected": len(rows), "evaluated": evaluated, "legal": len(legal),
              "legal_rate": rate(len(legal), evaluated), "outcomes": dict(outcomes)}
    for name in ("preferred", "supported"):
        hits = sum(r[name] for r in legal)
        result[name] = {"hits": hits, "of_evaluated": rate(hits, evaluated),
                        "of_legal": rate(hits, len(legal))}

    available = [r["ev"] for r in legal if r["ev"]["method"] != "unavailable"]
    result["ev_coverage"] = {"available": len(available),
                             "unavailable": len(legal) - len(available),
                             "of_legal": rate(len(available), len(legal)),
                             "of_evaluated": rate(len(available), evaluated)}
    for method in ("direct", "linear", "combined"):
        group = [ev for ev in available if method == "combined" or ev["method"] == method]
        result[method] = {"count": len(group),
                          "loss_bb": distribution([ev["loss_bb"] for ev in group]),
                          "loss_pct_pot": distribution([ev["loss_pct_pot"] for ev in group])}
    return result


def aggregate(rows, depths):
    pending = [r["id"] for r in rows if r["outcome"] == "pending"]
    excluded = {r["id"]: r["reason"] for r in rows if r["outcome"] == "excluded"}
    result = {"complete": bool(rows) and not pending and not excluded,
              "pending_ids": pending, "excluded_ids": excluded, "overall": summarize(rows)}
    for field, groups in (("stack_bb", depths), ("street", ROUNDS),
                          ("reference_action", ("fold", "check", "call", "bet", "raise"))):
        result["by_" + field] = {
            key: summarize([r for r in rows if r[field] == key]) for key in groups
        }
    return result

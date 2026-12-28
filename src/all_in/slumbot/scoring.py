"""Offline Slumbot settlement audit and independent session bootstrap."""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from statistics import quantiles

from jsonschema import Draft202012Validator

from scripts.postflop_engine import replay
from scripts.validate_history import TURN, _check_hand
from .adapter import BIG_BLIND, HANDS_PER_SESSION, STACK, _RULES
from .journal import hand_key

HAND = Draft202012Validator({"$defs": TURN.schema["$defs"], "$ref": "#/$defs/completedHand"})
SEED = _RULES["bootstrap_seed"]
SAMPLES = _RULES["bootstrap_samples"]
MIN_SESSIONS = _RULES["minimum_sessions_for_interval"]


def win_rate(net_bb, count):
    return 100 * net_bb / count if count else None


def _verify(row):
    hand = row["visible"]
    HAND.validate(hand)
    if (hand["hand_number"] != row["hand_number"] or row["seat"] != hand["player"]["position"]
            or any(hand[seat]["starting_stack"] != STACK for seat in ("player", "opponent"))
            or type(row["net_chips"]) is not int or row["net_chips"] != hand["result"]["player_net"]
            or type(row["net_bb"]) not in (float, int) or row["net_bb"] != row["net_chips"] / BIG_BLIND):
        raise ValueError("Settlement and public hand disagree.")
    _check_hand(hand, row)
    replay(hand, BIG_BLIND)


def _audit(rows):
    seen = {}
    runs = set()
    duplicates = 0
    for row in rows:
        index = row["hand_id"]
        if (type(index) is not int or not 1 <= index <= _RULES["target_hands"]
                or type(row["session_id"]) is not int or type(row["hand_number"]) is not int
                or hand_key(index) != (row["session_id"], row["hand_number"])
                or row["big_blind"] != BIG_BLIND or row["small_blind"] != BIG_BLIND // 2
                or row["starting_stack"] != STACK or type(row["included"]) is not bool):
            raise ValueError("Unexpected hand key, game settings or inclusion flag.")
        runs.add(row["run_id"])
        if len(runs) > 1:
            raise ValueError("Expected a single run per input.")
        if index in seen:
            if seen[index] != row:
                raise ValueError("Conflicting records for the same hand.")
            duplicates += 1
        seen[index] = row

    exclusions = Counter()
    included = []
    unresolved = 0
    settled = 0
    for index, row in sorted(seen.items()):
        if row["status"] in ("pending", "unresolved"):
            if row["included"]:
                raise ValueError("Cannot score an unsettled hand.")
            unresolved += 1
        elif row["status"] == "settled":
            _verify(row)
            settled += 1
        else:
            raise ValueError("Unknown settlement status.")
        if row["included"]:
            if row.get("exclusion_reason"):
                raise ValueError("Included hand has an exclusion reason.")
            included.append(row)
        elif row.get("exclusion_reason"):
            exclusions[row["exclusion_reason"]] += 1
        else:
            raise ValueError("Missing exclusion reason.")
    missing = max(seen, default=0) - len(seen)
    if missing:
        exclusions["missing_hand"] += missing
    return included, {
        "run_id": next(iter(runs), None), "duplicates": duplicates, "settled": settled,
        "unresolved": unresolved + missing, "exclusions": dict(exclusions),
        "excluded": sum(exclusions.values()),
    }


def _draw(groups, rng):
    sample = rng.choices(groups, k=len(groups))
    chips, hands = map(sum, zip(*sample))
    return win_rate(chips / BIG_BLIND, hands)


def _interval(groups, seed, reference=None):
    if len(groups) < MIN_SESSIONS or (reference is not None and len(reference) < MIN_SESSIONS):
        return {"ci95": None, "interpretation": "inconclusive (too few sessions)"}
    rng = random.Random(seed)
    values = []
    for _ in range(SAMPLES):
        value = _draw(groups, rng)
        if reference is not None:
            value -= _draw(reference, rng)
        values.append(value)
    cuts = quantiles(values, n=40, method="inclusive")
    low, high = cuts[0], cuts[-1]
    label = "positive" if low > 0 else "negative" if high < 0 else "inconclusive"
    if low == high:
        label = "inconclusive (no bootstrap variation)"
    return {"ci95": [low, high], "interpretation": label}


def _groups(rows):
    totals = defaultdict(lambda: [0, 0])
    for row in rows:
        pair = totals[row["session_id"]]
        pair[0] += row["net_chips"]
        pair[1] += 1
    return list(totals.values())


def _summary(groups, seed):
    chips = sum(pair[0] for pair in groups)
    count = sum(pair[1] for pair in groups)
    return {"hands": count, "sessions": len(groups), "net_chips": chips,
            "net_bb": chips / BIG_BLIND, "bb_per_100": win_rate(chips / BIG_BLIND, count),
            **_interval(groups, seed)}


def score(rows, reference=None):
    """With a reference, estimate candidate minus reference on independent deals."""
    hands, audit = _audit(rows)
    groups = _groups(hands)
    result = {
        **audit, "overall": _summary(groups, SEED),
        "partial_sessions": sum(n < HANDS_PER_SESSION for _, n in groups),
        "bootstrap": {"seed": SEED, "samples": SAMPLES, "unit": "session",
                      "method": "95% percentile, linear interpolation", "minimum_sessions": MIN_SESSIONS},
        "by_seat": {seat: _summary(_groups(r for r in hands if r["seat"] == seat), SEED)
                    for seat in ("BTN", "BB")},
    }
    if reference is not None:
        other, other_audit = _audit(reference)
        if audit["run_id"] and audit["run_id"] == other_audit["run_id"]:
            raise ValueError("Comparison requires independent runs.")
        other_groups = _groups(other)
        baseline = _summary(other_groups, SEED)
        a, b = result["overall"]["bb_per_100"], baseline["bb_per_100"]
        result["reference"] = {**other_audit, "overall": baseline}
        result["difference"] = {
            "bb_per_100": a - b if a is not None and b is not None else None,
            **_interval(groups, SEED, other_groups)}
    return result


def load_hands(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)

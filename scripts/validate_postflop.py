"""Audit postflop positions and bind both manifests to the published v1 snapshot."""

from collections import Counter
from copy import deepcopy

if __package__:
    from .generate_preflop import digest
    from .postflop_cases import HISTORY_PAIRS, PAIRS, REFERENCES, SEED, SPOTS, STREETS
    from .validate_history import parse_json, validate_turn, validator
else:
    from generate_preflop import digest
    from postflop_cases import HISTORY_PAIRS, PAIRS, REFERENCES, SEED, SPOTS, STREETS
    from validate_history import parse_json, validate_turn, validator


MANIFEST = validator("postflop-manifest.schema.json")
# Canonical JSON hashes cover content without depending on checkout line endings.
FROZEN_V1 = "254ead0c9a5fecdb171bceba23465704f28d2985bb21932d981dbffa047a1cad"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return parse_json(path.read_text(encoding="utf-8"))


def check_turn(turn):
    """Reconcile the ledger, then derive postflop limits without using PokerKit."""
    validate_turn(turn)
    street = turn["table"]["street"]
    require(street in STREETS.values(), "expected a postflop decision")
    bb = turn["game"]["big_blind"]
    require(2 * turn["game"]["small_blind"] == bb, "unexpected blind structure")
    minimum = bb
    for hand in [*turn["match_history"], turn]:
        spent = {"player": 0, "opponent": 0}
        round_name = None
        for action in hand["action_history"]:
            if round_name != action["street"]:
                round_name = action["street"]
                level, increment = 0, bb
                paid = {"player": 0, "opponent": 0}
            actor = action["actor"]
            kind = action["action"]
            if kind in ("check", "fold"):
                continue
            limit = hand[actor]["starting_stack"] - spent[actor] + paid[actor]
            total = min(limit, level) if kind == "call" else action["amount"]
            if kind in ("bet", "raise"):
                require(total >= level + increment or total == limit, "incomplete non-all-in wager")
                increment = max(increment, total - level)
            spent[actor] += total - paid[actor]
            paid[actor] = total
            level = max(level, total)
        if hand is turn and round_name == street:
            minimum = level + increment

    hero, rival = turn["player"], turn["opponent"]
    legal = turn["legal_actions"]
    gap = rival["committed_this_street"] - hero["committed_this_street"]
    remaining = hero["remaining_stack"]
    cost = min(gap, remaining)
    require(legal["call_cost"] == cost and legal["call_is_all_in"] == (remaining == cost),
            "wrong call cost or all-in flag")
    actions = ["fold", "call"] if gap else ["check"]
    wager = "raise" if gap else "bet"
    if remaining > cost and rival["remaining_stack"]:
        actions.append(wager)
        maximum = remaining + hero["committed_this_street"]
        require(legal.get(f"min_{wager}_amount") == min(minimum, maximum)
                and legal.get(f"max_{wager}_amount") == maximum, "incorrect wager bounds")
    require(legal["available"] == actions, "wrong available actions")
    require(legal["all_in_available"] == (remaining == cost or wager in actions),
            "incorrect all-in availability")


def check_pairs(turns):
    for name, (left, right) in PAIRS.items():
        a, b = deepcopy(turns[left]), deepcopy(turns[right])
        require(a != b, f"{name}: identical inputs")
        if name in HISTORY_PAIRS:
            for case in (a, b):
                require(len(case.pop("match_history")) == 8, f"{name}: incomplete history")
        elif name == "flop_texture":
            for case in (a, b):
                case["table"].pop("community_cards")
        elif name == "turn_card":
            for case in (a, b):
                case["table"]["community_cards"].pop()
        elif name == "river_price":
            for case, size in ((a, 50), (b, 150)):
                last = case["action_history"].pop()
                require(last == {"actor": "opponent", "street": "river",
                                 "action": "bet", "amount": size}, "unexpected river price")
                case["table"]["pot"] -= size
                seat = case["opponent"]
                seat["remaining_stack"] += size
                seat["committed_this_hand"] -= size
                seat["committed_this_street"] -= size
                # These fields were already verified from the wager in check_turn.
                case.pop("legal_actions")
        require(a == b, f"{name}: another variable changed")


def check_proof(entry, turn):
    proof = entry["strategy_reference"]
    if entry["id"] not in REFERENCES:
        require(proof is None, "unexpected reference")
        return
    require(proof is not None, "missing reference")
    legal = turn["legal_actions"]
    require(legal["available"] == ["fold", "call"], "nonterminal reference")
    cost = legal["call_cost"]
    pot = turn["table"]["pot"] + cost - (legal["amount_to_match"] - cost)
    low, high, denominator = (proof[k] for k in (
        "minimum_share_units", "maximum_share_units", "share_denominator"
    ))
    require(0 <= low <= high <= denominator, "invalid equity interval")
    require((cost, pot) == (proof["call_cost"], proof["contested_pot"]), "wrong price")
    require(low * pot > cost * denominator and proof["frequencies"] == {"call": 1, "fold": 0},
            "unsupported call")


def validate_postflop(root, *, pokerkit=False):
    if pokerkit:
        if __package__:
            from .postflop_engine import replay
        else:
            from postflop_engine import replay

    post = read(root / "postflop-manifest.json")
    MANIFEST.validate(post)
    require(post["seed"] == SEED, "unexpected postflop seed")
    turns = {}
    for prefix, street in STREETS.items():
        group = [e for e in post["cases"] if e["id"].startswith(prefix)]
        ids = {f"{prefix}-{i:03}" for i in range(1, 26)}
        require({p.stem for p in (root / street).glob("*.json")} == ids, f"{street}: file set")
        require({e["id"] for e in group} == ids, f"{street}: missing IDs")
        require(Counter(e["method"] for e in group) == {"seeded": 15, "designed": 6, "paired": 4},
                f"{street}: generation mix")
        for lo, hi, count in [(5, 15, 5), (20, 40, 5), (50, 75, 4), (100, 100, 7), (150, 250, 4)]:
            require(sum(lo <= e["effective_bb"] <= hi for e in group) == count,
                    f"{street}: depth outside quota for {lo}-{hi} BB")

    for entry, spot in zip(post["cases"], SPOTS, strict=True):
        key = spot.id
        require(entry["id"] == key and entry["file"] == f"{spot.street}/{key}.json",
                f"{key}: incorrect file mapping")
        for field in ("category", "method", "comparison", "skill"):
            require(entry[field] == getattr(spot, field), f"{key}: wrong {field}")
        turn = read(root / entry["file"])
        require(turn["table"]["street"] == spot.street, f"{key}: incorrect street")
        try:
            check_turn(turn)
            if pokerkit:
                for hand in [*turn["match_history"], turn]:
                    replay(hand, turn["game"]["big_blind"])
            check_proof(entry, turn)
        except ValueError as error:
            raise ValueError(f"{key}: {error}") from error
        stack = min(turn[seat]["starting_stack"] for seat in ("player", "opponent"))
        require(stack == entry["effective_bb"] * turn["game"]["big_blind"], f"{key}: depth")
        require(entry["sha256"] == digest(turn), f"{key}: digest mismatch")
        turns[key] = turn
    check_pairs(turns)
    return post

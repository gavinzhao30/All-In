"""Inspect solved UPI nodes for the acting hand, not a whole-range average."""

from collections import defaultdict
from itertools import permutations
import math

from scripts.postflop_engine import showdown
from .position_adapter import actions, check_node, node_id


def vector(line):
    values = list(map(float, line.split()))
    if len(values) != 1326:
        raise ValueError("Expected 1,326 two-card combinations.")
    return values


def grouped(strategy):
    totals = defaultdict(float)
    for item in strategy:
        totals[item["action"]] += item["frequency"]
    return dict(totals)


def validate_strategy(strategy, tolerance):
    values = [a["frequency"] for a in strategy]
    if (not all(0 <= x <= 1 for x in values)
            or abs(sum(values) - 1) > tolerance
            or not all(math.isfinite(a["ev_chips"]) for a in strategy)):
        raise ValueError("Invalid hand strategy, frequency sum or EV.")


def hand_index(order, cards):
    if len(order) != 1326 or len(set(order)) != 1326:
        raise ValueError("Wrong solver hand ordering.")
    for i, hand in enumerate(order):
        if {hand[:2], hand[2:]} == set(cards):
            return i
    raise ValueError("Missing hole cards.")


def extract(client, turn, quality):
    node = node_id(turn)
    role = check_node(turn, client.ask("show_node " + node),
                      int(client.ask("show_effective_stack")[0]))
    other = "IP" if role == "OOP" else "OOP"
    order = " ".join(client.ask("show_hand_order")).split()
    index = hand_index(order, turn["player"]["hole_cards"])
    children = [s for s in client.ask("show_children " + node) if s.startswith("r:")]
    choices = actions(turn, children)
    weights = vector(client.ask(f"show_range {role} {node}")[0])
    facing = vector(client.ask(f"show_range {other} {node}")[0])
    freqs = [vector(row) for row in client.ask("show_strategy " + node)]
    ev, matchups = map(vector, client.ask(f"calc_ev {role} {node}"))
    option_evs = [vector(client.ask(f"calc_ev {role} {kid}")[0]) for kid in children]
    if len(choices) != len(freqs):
        raise ValueError("Strategy rows disagree with child actions.")
    hands = {}
    board = set(turn["table"]["community_cards"])
    for i, hand in enumerate(order):
        if ({hand[:2], hand[2:]} & board or weights[i] < quality["min_hand_reach"]
                or matchups[i] <= 0 or not math.isfinite(ev[i])):
            continue
        strategy = [dict(action, frequency=freqs[j][i], ev_chips=option_evs[j][i])
                    for j, action in enumerate(choices)]
        validate_strategy(strategy, quality["frequency_tolerance"])
        hands[hand] = {"strategy": strategy, "ev_chips": ev[i], "reach": weights[i]}
    if order[index] not in hands:
        raise ValueError(f"Unreachable test hand {order[index]} at {node}")
    return {"turn": turn, "node": node, "actor": role, "hand": order[index],
            "hands": hands, "opponent_weights": {h: w for h, w in zip(order, facing) if w > 0}}


def river_call_ev(record):
    """Enumerate compatible opponent hands. A river call ends the betting."""
    turn = record["turn"]
    cards = turn["player"]["hole_cards"]
    board = turn["table"]["community_cards"]
    cost = turn["legal_actions"]["call_cost"]
    if len(board) != 5 or not cost:
        raise ValueError("Expected a river decision facing a bet.")
    pot = turn["table"]["pot"] + cost
    blocked = set(cards + board)
    total = share = 0.0
    for hand, weight in record["opponent_weights"].items():
        pair = [hand[:2], hand[2:]]
        if not blocked.intersection(pair):
            winner = showdown(cards, pair, board)
            share += weight * {"player": 1, "split": 0.5, "opponent": 0}[winner]
            total += weight
    if not total:
        raise ValueError("No compatible opponent hands.")
    # Postflop EV is measured from the start of this street.
    return pot * share / total - cost - turn["player"]["committed_this_street"]


def canonical_hand(hand, board):
    """Collapse suits interchangeable on this board for the yield estimate."""
    ranks = "23456789TJQKA"
    def key(card):
        return ranks.index(card[0]), card[1]
    fixed = {card[1] for card in board}
    free = sorted(set("cdhs") - fixed)
    cards = (hand[:2], hand[2:])
    candidates = []
    for perm in permutations(free):
        m = dict(zip(free, perm))
        converted = [c[0] + m.get(c[1], c[1]) for c in cards]
        candidates.append("".join(sorted(converted, key=key)))
    return min(candidates)


def stability(reference, alternatives, limit):
    """Only compare the same exact hand and node. Ignore splits between sizes."""
    if any(r["turn"] != reference["turn"] for r in alternatives):
        raise ValueError("Comparison requires identical position inputs.")
    board = reference["turn"]["table"]["community_cards"]
    candidates, accepted = set(), set()
    sample = None
    for hand, item in reference["hands"].items():
        key = canonical_hand(hand, board)
        candidates.add(key)
        if any(hand not in r["hands"] for r in alternatives):
            continue
        base = grouped(item["strategy"])
        others = [grouped(r["hands"][hand]["strategy"]) for r in alternatives]
        deltas = [max(abs(base[k] - alt[k]) for k in base) for alt in others]
        preferred = max(base, key=base.get)
        ok = max(deltas) <= limit and all(max(alt, key=alt.get) == preferred for alt in others)
        if ok:
            accepted.add(key)
        if hand == reference["hand"]:
            sample = {"preferred": preferred, "changes": deltas, "stable": ok}
    if sample is None:
        raise ValueError("Sample hand missing from comparison.")
    return dict(sample, candidates=len(candidates), stable_candidates=len(accepted))

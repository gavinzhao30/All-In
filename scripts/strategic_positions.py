"""Seeded selection and PokerKit validation for the held-out strategy set."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import permutations
import hashlib
import json
from random import Random

from pokerkit import StandardHighHand

from src.all_in.solvers.position_adapter import sample_turn

DECK = tuple(rank + suit for rank in "23456789TJQKA" for suit in "cdhs")
SUITS = tuple(dict(zip("cdhs", p, strict=True)) for p in permutations("cdhs"))


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def seeded(seed, *key):
    return Random(int(digest([seed, *key]), 16))


def parts(hand):
    return [hand[:2], hand[2:]]


def identity(turn):
    """Normalize suit names, flop/card order and absolute chip units."""
    board = turn["table"]["community_cards"]
    hand = turn["player"]["hole_cards"]
    def renamed(cards, suits):
        return tuple(c[0] + suits[c[1]] for c in cards)
    cards = min((sorted(renamed(hand, suits)), sorted(renamed(board[:3], suits)),
                 renamed(board[3:], suits)) for suits in SUITS)
    bb = turn["game"]["big_blind"]
    def units(chips):
        return str(Fraction(chips, bb))
    action = [(a["street"], a["actor"], a["action"], units(a.get("amount", 0)))
              for a in turn["action_history"]]
    return digest([turn["player"]["position"], cards, action,
                   units(turn["player"]["starting_stack"]), units(turn["opponent"]["starting_stack"])])


def turn_at(cfg, street, board, prior, moves, hand=None):
    if hand is None:
        hand = [c for c in DECK if c not in board][:2]
    else:
        hand = parts(hand)
    return sample_turn(dict(cfg, cases={street: {"board": board, "previous": prior}}),
                       street, [" ".join(hand), moves])


def moves_at(node, preflop=False):
    tokens = node.split(":")[2:]
    moves = []
    for i, token in enumerate(tokens):
        if token.startswith("b"):
            moves.append(int(token[1:]))
        elif token == "c":
            facing_wager = (preflop and i == 0) or (i > 0 and tokens[i-1].startswith("b"))
            moves.append("c" if facing_wager else "x")
        else:
            raise ValueError(f"Invalid decision path: {node}")
    return moves


def texture(board):
    if not board:
        return []
    vals = sorted({"23456789TJQKA".index(c[0]) for c in board[:3]})
    suits = len({c[1] for c in board[:3]})
    return [{1: "monotone", 2: "two-tone", 3: "rainbow"}[suits],
            "paired" if len(vals) < 3 else "unpaired",
            "connected" if max(vals)-min(vals) <= 4 else "spread"]


def strength(hand, board):
    cards = parts(hand)
    if not board:
        rank = max("23456789TJQKA".index(c[0]) for c in cards)
        if cards[0][0] == cards[1][0]:
            return "pocket pair", []
        return ("high cards" if rank >= 10 else "lower cards"), (
            ["suited"] if cards[0][1] == cards[1][1] else [])
    made = StandardHighHand.from_game(hand, "".join(board)).entry.label.name.lower().replace("_", " ")
    draws = []
    if len(board) < 5:
        holding = cards + board
        if any(sum(c[1] == suit for c in holding) == 4 for suit in "cdhs"):
            draws.append("flush draw")
        ranks = {"23456789TJQKA".index(c[0]) for c in holding}
        if 12 in ranks:
            ranks.add(-1)
        if any(len(ranks & set(range(k, k+5))) == 4 for k in range(-1, 9)):
            draws.append("straight draw")
        if not draws and len(board) == 3:
            if any(sum(c[1] == suit for c in holding) == 3 for suit in "cdhs"):
                draws.append("possible backdoor flush")
    return made, draws


def excluded_inputs(root, cfg):
    """Read tracked examples and any structured turn inputs in local corpora."""
    result = set()
    def visit(item):
        if isinstance(item, list):
            for value in item:
                visit(value)
        elif isinstance(item, dict):
            if all(key in item for key in ("game", "table", "player", "action_history")):
                result.add(identity(item))
            else:
                for value in item.values():
                    if isinstance(value, (list, dict)):
                        visit(value)
                    elif isinstance(value, str) and value.startswith("{"):
                        try:
                            visit(json.loads(value))
                        except json.JSONDecodeError:
                            pass
    for name in ("benchmarks/v1", "examples", "prompts", "data/raw", "data/processed", "datasets"):
        for path in (root / name).rglob("*"):
            if not path.is_file() or path.suffix not in {".json", ".jsonl", ".txt"}:
                continue
            raw = path.read_text(encoding="utf-8-sig")
            try:
                visit(json.loads(raw))
            except json.JSONDecodeError:
                for line in raw.splitlines():
                    try:
                        visit(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    for street, case in cfg["cases"].items():
        for decision in case["decisions"]:
            result.add(identity(sample_turn(cfg, street, decision)))
    for file in (root / "runs/opensolver-v2/short", root / "runs/opensolver-v2"):
        for street in ("preflop", "flop", "turn", "river"):
            path = file / f"{street}.json"
            if path.exists():
                visit(json.loads(path.read_text(encoding="utf-8")))
    return result


def has_opponent(record, hand, board):
    """Require a positive-weight opponent combination after card removal."""
    blocked = set(board).union(parts(hand))
    return any(weight > 0 and blocked.isdisjoint(parts(other))
               for other, weight in record["opponent_weights"].items())


def choose(cfg, street, board, prior, nodes, rng, seen, limit, seat_limits):
    """Alternate seats and sample across nodes and made-hand categories."""
    buckets = defaultdict(list)
    for j, rec in enumerate(nodes):
        for hand, ref in rec["hands"].items():
            made, draws = strength(hand, board)
            buckets[(rec["turn"]["player"]["position"], j, made)].append((hand, draws, ref))
    for entries in buckets.values():
        rng.shuffle(entries)
    keys = list(buckets)
    rng.shuffle(keys)
    output = []
    rejected = Counter()
    seats = ["BB", "BTN"]
    if seat_limits["BTN"] > seat_limits["BB"]:
        seats.reverse()
    while len(output) < limit:
        before = len(output)
        for seat in seats:
            if seat_limits[seat] <= 0:
                continue
            for key in [k for k in keys if k[0] == seat and buckets[k]]:
                entries = buckets[key]
                while entries:
                    hand, draws, ref = entries.pop()
                    rec = nodes[key[1]]
                    if not has_opponent(rec, hand, board):
                        rejected["no compatible opponent"] += 1
                        continue
                    t = turn_at(cfg, street, board, prior, moves_at(rec["node"], street == "preflop"), hand)
                    tag = identity(t)
                    if tag in seen:
                        rejected["duplicate or reserved"] += 1
                        continue
                    pos_id = "STR-" + tag[:24]
                    reference = dict(ref, id=pos_id, key=tag, hand=hand, node=rec["node"],
                                     role=rec["actor"], made=key[2], draws=draws, texture=texture(board))
                    seen.add(tag)
                    output.append({"id": pos_id, "turn": t, "reference": reference})
                    seat_limits[seat] -= 1
                    keys.remove(key)
                    keys.append(key)
                    break
                else:
                    continue
                break
            if len(output) == limit:
                break
        if len(output) == before:
            break
    return output, rejected

"""Audit the frozen v1 benchmark. This script never queries a model."""

import argparse
from collections import Counter
from fractions import Fraction
from itertools import combinations, combinations_with_replacement
from math import comb
from pathlib import Path

from jsonschema import ValidationError

if __package__:
    from .generate_preflop import CATEGORIES, DEFAULT_OUTPUT, SEED, digest
    from .validate_postflop import FROZEN_V1, read, validate_postflop
    from .validate_history import parse_json, validate_turn, validator
else:
    from generate_preflop import CATEGORIES, DEFAULT_OUTPUT, SEED, digest
    from validate_postflop import FROZEN_V1, read, validate_postflop
    from validate_history import parse_json, validate_turn, validator


MANIFEST = validator("benchmark-manifest.schema.json")
DEPTHS = {(5, 15): 5, (20, 40): 5, (50, 75): 4, (100, 100): 7, (150, 250): 4}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def preflop_limits(hand, big_blind):
    """Return the current wager and last full increment after a legal prefix."""
    level = increment = big_blind
    for action in hand["action_history"][2:]:
        if action["street"] != "preflop":
            break
        if action["action"] == "raise":
            total = action["amount"]
            stack = hand[action["actor"]]["starting_stack"]
            require(total >= level + increment or total == stack, "undersized prior raise")
            increment, level = max(increment, total - level), total
    return level, increment


def check_preflop(turn):
    """Reconstruct opening and reraise limits, including a short final raise."""
    validate_turn(turn)
    require(turn["table"]["street"] == "preflop", "expected a preflop decision")
    game = turn["game"]
    require(0 < game["small_blind"] < game["big_blind"], "invalid blinds")
    for hand in turn["match_history"]:
        preflop_limits(hand, game["big_blind"])
    level, increment = preflop_limits(turn, game["big_blind"])

    player, other = turn["player"], turn["opponent"]
    remaining = player["remaining_stack"]
    gap = level - player["committed_this_street"]
    legal = turn["legal_actions"]
    options = {"call", "fold"} if gap else {"check"}
    if remaining > gap and other["remaining_stack"] > 0:
        options.add("raise")
        maximum = player["starting_stack"]
        require(legal.get("max_raise_amount") == maximum, "incorrect maximum raise")
        require(legal.get("min_raise_amount") == min(maximum, level + increment),
                "incorrect minimum raise")
    require(set(legal["available"]) == options, "incorrect action choices")
    require(legal["call_cost"] == min(gap, remaining), "incorrect call cost")
    require(legal["call_is_all_in"] == (remaining <= gap), "incorrect all-in call flag")
    require(legal["all_in_available"] == (remaining <= gap or "raise" in options),
            "incorrect all-in option")


def replay_with_pokerkit(turn):
    """Independently replay the current decision without inventing opponent cards."""
    from pokerkit import Automation, Mode, NoLimitTexasHoldem

    game = turn["game"]
    # PokerKit's heads-up seat 0 posts the big blind and seat 1 has the button.
    seats = sorted(("player", "opponent"), key=lambda seat: turn[seat]["position"] == "BTN")
    state = NoLimitTexasHoldem.create_state(
        (Automation.ANTE_POSTING, Automation.BET_COLLECTION, Automation.BLIND_OR_STRADDLE_POSTING),
        True, 0, (game["small_blind"], game["big_blind"]), game["big_blind"],
        [turn[seat]["starting_stack"] for seat in seats], 2, mode=Mode.CASH_GAME,
    )
    for seat in seats:
        state.deal_hole("".join(turn[seat]["hole_cards"]) if seat == "player" else "????")
    for action in turn["action_history"][2:]:
        require(seats[state.actor_index] == action["actor"], "PokerKit actor mismatch")
        if action["action"] == "raise":
            state.complete_bet_or_raise_to(action["amount"])
        else:
            state.check_or_call()

    require(state.actor_index == seats.index("player"), "PokerKit decision seat mismatch")
    require(state.total_pot_amount == turn["table"]["pot"], "PokerKit pot mismatch")
    for index, seat in enumerate(seats):
        require(state.stacks[index] == turn[seat]["remaining_stack"], "PokerKit stack mismatch")
        require(state.bets[index] == turn[seat]["committed_this_street"], "PokerKit bet mismatch")
    legal = turn["legal_actions"]
    require(state.checking_or_calling_amount == legal["call_cost"], "PokerKit call mismatch")
    require(state.min_completion_betting_or_raising_to_amount == legal.get("min_raise_amount"),
            "PokerKit minimum raise mismatch")
    require(state.max_completion_betting_or_raising_to_amount == legal.get("max_raise_amount"),
            "PokerKit maximum raise mismatch")


def aces_equity_floor():
    """Count a guaranteed subset of wins or ties. See docs/preflop-benchmark.md."""
    ranks = "23456789TJQKA"
    straights = [set(ranks[i:i + 5]) for i in range(9)] + [set("A2345")]
    # Five distinct ranks with suit patterns 2-2-1 or 2-1-1-1.
    suit_assignments = 360 + 240
    worst = Fraction(1)
    for first, second in combinations_with_replacement(ranks, 2):
        opponent = {first, second}
        available = sorted(set(ranks) - opponent - {"A"})
        safe = 0
        for board in combinations(available, 5):
            rival = opponent.union(board)
            if not any(straight <= rival for straight in straights):
                safe += 1
        divisor = 2 if opponent == {"A"} else 1
        worst = min(worst, Fraction(safe * suit_assignments, divisor * comb(48, 5)))
    return worst


def check_reference(entry, turn):
    reference = entry["strategy_reference"]
    if entry["id"] != "PF-025":
        require(reference is None, "no verified strategy reference for this case")
        return
    require(reference is not None, "missing PF-025 proof")
    require(reference["source"] == "docs/preflop-benchmark.md#pf-025-strategy-reference"
            and reference["method"] == "guaranteed_equity_bound"
            and reference["frequencies"] == {"call": 1, "fold": 0}, "incorrect reference")
    legal = turn["legal_actions"]
    require(all(card[0] == "A" for card in turn["player"]["hole_cards"])
            and legal["call_is_all_in"] and turn["opponent"]["remaining_stack"] == 0
            and legal["call_cost"] == legal["amount_to_match"], "reference assumptions violated")
    call = legal["call_cost"]
    require(aces_equity_floor() > Fraction(call, turn["table"]["pot"] + call),
            "the guaranteed equity no longer establishes a profitable call")


def check_pairs(turns):
    a, b = turns["PF-009"], turns["PF-010"]
    require(a["game"] == b["game"] and a["player"] == b["player"]
            and a["opponent"]["starting_stack"] == b["opponent"]["starting_stack"]
            and a["action_history"][:2] == b["action_history"][:2]
            and len(a["action_history"]) == len(b["action_history"]) == 3
            and a["action_history"][2]["action"] == b["action_history"][2]["action"] == "raise"
            and a["action_history"][2]["amount"] != b["action_history"][2]["amount"]
            and a["match_history"] == b["match_history"] == [], "broken opening-size pair")
    a, b = turns["PF-014"], turns["PF-015"]
    require(dict(a, match_history=[]) == dict(b, match_history=[])
            and a["match_history"] != b["match_history"], "broken history pair")


def validate_benchmark(root: Path = DEFAULT_OUTPUT, *, pokerkit=False):
    manifest = parse_json((root / "preflop-manifest.json").read_text(encoding="utf-8"))
    MANIFEST.validate(manifest)
    entries = manifest["cases"]
    ids = [f"PF-{n:03}" for n in range(1, 26)]
    require(manifest["seed"] == SEED, "unexpected seed")
    require([e["id"] for e in entries] == ids, "expected PF-001 through PF-025 in order")
    require({p.stem for p in (root / "preflop").glob("*.json")} == set(ids),
            "unexpected or missing position files")
    require(Counter(e["method"] for e in entries) == {"seeded": 15, "designed": 6, "paired": 4},
            "incorrect generation mix")
    require(len({e["sha256"] for e in entries}) == len(entries), "duplicate position")
    turns = {}
    for index, entry in enumerate(entries):
        key = entry["id"]
        try:
            require(entry["file"] == f"preflop/{key}.json", "incorrect file mapping")
            require(entry["category"] == CATEGORIES[index // 5], "incorrect category")
            pair = {9: "open_size", 10: "open_size", 14: "history", 15: "history"}.get(index + 1)
            require(entry["comparison"] == pair and (entry["method"] == "paired") == bool(pair),
                    "incorrect comparison metadata")
            turn = parse_json((root / entry["file"]).read_text(encoding="utf-8"))
            check_preflop(turn)
            if pokerkit:
                replay_with_pokerkit(turn)
            effective = min(turn[seat]["starting_stack"] for seat in ("player", "opponent"))
            require(effective == entry["effective_bb"] * turn["game"]["big_blind"],
                    "incorrect effective stack")
            check_reference(entry, turn)
            require(digest(turn) == entry["sha256"], "position differs from recorded digest")
            turns[key] = turn
        except (ValueError, ValidationError) as error:
            raise ValueError(f"{key}: {error}") from error
    for (low, high), count in DEPTHS.items():
        require(sum(low <= e["effective_bb"] <= high for e in entries) == count,
                f"incorrect count for {low} to {high} BB")
    check_pairs(turns)
    return entries


def validate_complete(root: Path = DEFAULT_OUTPUT, *, pokerkit=False):
    validate_benchmark(root, pokerkit=pokerkit)
    pre = read(root / "preflop-manifest.json")
    post = validate_postflop(root, pokerkit=pokerkit)
    combined = read(root / "benchmark-manifest.json")
    entries = pre["cases"] + post["cases"]
    require(len({e["id"] for e in entries}) == len({e["sha256"] for e in entries}) == 100,
            "expected 100 unique IDs and inputs")
    require(combined["cases"] == entries, "combined index differs from the two parts")
    for name, part in (("preflop", pre), ("postflop", post)):
        require(combined["parts"][name]["sha256"] == digest(part), f"{name} manifest drift")
    require(digest(combined) == FROZEN_V1, "frozen v1 digest mismatch")
    return entries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--pokerkit", action="store_true", help="also replay with PokerKit")
    parser.add_argument("--preflop-only", action="store_true", help="audit just the 25 preflop files")
    args = parser.parse_args()
    try:
        audit = validate_benchmark if args.preflop_only else validate_complete
        entries = audit(args.root, pokerkit=args.pokerkit)
    except (OSError, ValueError, ValidationError, ImportError) as error:
        parser.error(str(error))
    references = sum(e["scoring"] == "strategy" for e in entries)
    print(f"Verified {len(entries)} unique evaluation-only positions. "
          f"Strategy references: {references}. Legality only: {len(entries) - references}.")
    if args.pokerkit:
        print(f"PokerKit replay passed for all {len(entries)} decisions.")

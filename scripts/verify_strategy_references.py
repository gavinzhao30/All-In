"""Verify terminal call/fold decisions against every possible opposing hand."""

import argparse
from collections import Counter
from functools import lru_cache
from itertools import combinations
from math import comb
from pathlib import Path

if __package__:
    from .generate_preflop import DEFAULT_OUTPUT
    from .validate_history import parse_json
else:
    from generate_preflop import DEFAULT_OUTPUT
    from validate_history import parse_json


@lru_cache(maxsize=16)
def equity_extremes(hole: tuple, board: tuple) -> tuple[int, int, int]:
    """Count wins twice and ties once for each opposing holding, in arbitrary ranges."""
    from pokerkit import Card, Deck, StandardHighHand

    hero = tuple(Card.parse("".join(hole)))
    public = tuple(Card.parse("".join(board)))
    unseen = [card for card in Deck.STANDARD if card not in hero + public]
    missing = 5 - len(board)
    if not 0 <= missing <= 2 or len(unseen) != 50 - len(board):
        raise ValueError("Expected two hole cards and a distinct flop, turn or river.")

    lookup = StandardHighHand.lookup.get_entry

    def best(seven):
        return max(lookup(five).index for five in combinations(seven, 5))

    # The rival's best seven-card hand depends on the union of their cards and
    # the runout. Evaluate it once, then try every split of that union.
    scores = {run: best(hero + public + run) for run in combinations(unseen, missing)}
    indices = range(2 + missing)
    splits = [(i, j, [k for k in indices if k not in (i, j)])
              for i, j in combinations(indices, 2)]
    totals = Counter()
    for extra in combinations(unseen, 2 + missing):
        opponent = best(public + extra)
        for i, j, remaining in splits:
            value = scores[tuple(extra[k] for k in remaining)]
            totals[extra[i], extra[j]] += 2 if value > opponent else int(value == opponent)
    if len(totals) != comb(len(unseen), 2):
        raise ValueError("Incomplete opponent coverage.")
    return min(totals.values()), max(totals.values()), 2 * comb(len(unseen) - 2, missing)


def reference(turn):
    legal = turn["legal_actions"]
    if set(legal["available"]) != {"fold", "call"} or not (
        legal["call_is_all_in"] or turn["opponent"]["remaining_stack"] == 0
    ):
        raise ValueError("A terminal all-in with only fold and call is required.")
    low, high, denominator = equity_extremes(
        tuple(turn["player"]["hole_cards"]), tuple(turn["table"]["community_cards"])
    )
    cost = legal["call_cost"]
    refund = legal["amount_to_match"] - cost
    pot = turn["table"]["pot"] - refund + cost
    if low * pot > cost * denominator:
        action = "call"
    elif high * pot < cost * denominator:
        action = "fold"
    else:
        raise ValueError("No strict best action across all opponent holdings.")
    return {
        "source": "docs/postflop-benchmark.md#strategy-references",
        "method": "all_holdings_and_runouts",
        "assumptions": "Uniform remaining deck, no rake, chip EV, no further decisions.",
        "frequencies": {"call": int(action == "call"), "fold": int(action == "fold")},
        "minimum_share_units": low,
        "maximum_share_units": high,
        "share_denominator": denominator,
        "call_cost": cost,
        "contested_pot": pot,
    }


def verify(root):
    manifest = parse_json((root / "postflop-manifest.json").read_text(encoding="utf-8"))
    count = 0
    for case in manifest["cases"]:
        if case["scoring"] == "strategy":
            turn = parse_json((root / case["file"]).read_text(encoding="utf-8"))
            if reference(turn) != case["strategy_reference"]:
                raise ValueError(f"Incorrect strategy reference for {case['id']}.")
            count += 1
    if count != 10:
        raise ValueError("Expected ten postflop references.")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_OUTPUT)
    print(f"Verified {verify(parser.parse_args().root)} postflop strategy references.")

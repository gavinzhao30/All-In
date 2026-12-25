"""Reproduce the 25 evaluation-only preflop decisions without model calls."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from random import Random

if __package__:
    from .preflop_history import blinds, event, prior_hands
else:
    from preflop_history import blinds, event, prior_hands


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "benchmarks" / "v1"
SEED = 90517
CATEGORIES = ("opening", "big_blind", "three_bet", "advanced", "short_stack")


@dataclass(frozen=True)
class Case:
    number: int
    skill: str
    cards: str
    bb: int
    player_stack: int
    opponent_stack: int
    # Street totals in acting order after the blinds. A leading None is a limp.
    line: tuple[int | None, ...] = ()
    method: str = "designed"
    comparison: str | None = None


def draw(number, skill, hands, depths, line=(), *, extra=0):
    """Draw inside one stratum. Each ID owns a separate random stream."""
    rng = Random(f"{SEED}:PF-{number:03}")
    hand = rng.choice(hands.split())
    first, second = rng.sample("cdhs", 2)
    if hand.endswith("s"):
        second = first
    cards = f"{hand[0]}{first} {hand[1]}{second}"
    bb = rng.choice((4, 10, 20))
    depth = rng.randint(*depths)
    # Signed extra BB vary which seat covers the effective stack.
    player = (depth + max(0, extra)) * bb
    opponent = (depth + max(0, -extra)) * bb
    totals = tuple(None if step is None else rng.randint(step[0] * bb, step[1] * bb)
                   for step in line)
    return Case(number, skill, cards, bb, player, opponent, totals, "seeded")


def cases():
    medium, regular, full, deep = (20, 40), (50, 75), (100, 100), (150, 250)
    opening = (2, 3)
    yield draw(1, "Suited ace on the button", "A2s A4s A5s", medium, extra=16)
    yield draw(2, "Suited connector open", "65s 76s 98s", regular)
    yield draw(3, "Weak offsuit open", "72o 83o 92o", full)
    yield draw(4, "Premium pair at depth", "AA KK", deep, extra=-40)
    yield draw(5, "Offsuit broadway open", "KJo QTo KQo", full)
    yield draw(6, "Defend a minimum open", "22 33 44", medium, ((2, 2),))
    yield draw(7, "Check or isolate a limp", "J4o 94o T6o", regular, (None,), extra=25)
    yield draw(8, "Deep defense against a large open", "K7o Q8o J8o", deep, ((3, 5),))
    for number, price in ((9, 22), (10, 41)):
        yield Case(number, "Opening price sensitivity", "8s 7s", 10, 1000, 1000,
                   (price,), "paired", "open_size")
    yield Case(11, "Suited broadway facing a three-bet", "As Qs", 10, 1000, 1000, (30, 90))
    yield draw(12, "Shallow three-bet defense", "K9s KTs QJs", medium,
               (opening, (7, 9)), extra=-22)
    yield draw(13, "Middle pair facing a three-bet", "77 88 99", regular,
               (opening, (9, 12)))
    for number in (14, 15):
        yield Case(number, "Response to earlier play", "Ad Js", 10, 1000, 1000,
                   (25, 80), "paired", "history")
    yield draw(16, "Limp facing isolation", "A7o K9o Q9o", medium,
               (None, (3, 5)))
    yield draw(17, "Big blind facing a limp-reraise", "JTs T9s 87s", medium,
               (None, (3, 4), (9, 12)), extra=18)
    yield draw(18, "Big blind facing a four-bet", "TT JJ QQ", regular,
               (opening, (7, 9), (19, 23)))
    yield Case(19, "Deep minimum four-bet", "Ah 5h", 10, 2170, 1800, (27, 95, 163))
    yield Case(20, "Button facing a five-bet", "Kh Kc", 4, 800, 1000, (11, 38, 94, 211))
    yield draw(21, "Short button with a shove option", "A8o KTo QJo", (5, 10), extra=-12)
    yield draw(22, "Short blind facing a small open", "55 66 77", (9, 15),
               (opening,), extra=-20)
    yield Case(23, "Call capped by the smaller stack", "Qh Jd", 10, 50, 90, (90,))
    yield Case(24, "Only a short all-in raise fits", "9h 9c", 10, 70, 200, (23, 55))
    yield Case(25, "Exact all-in call facing a short raise", "As Ah", 10, 120, 120,
               (25, 109, 120))


def make_turn(case: Case) -> dict:
    history = []
    if case.comparison == "history":
        history = prior_hands(frequent_reraises=case.number == 14)

    # The button acts first preflop. End the prefix just before the player acts.
    p, o = "player", "opponent"
    button, blind = (p, o) if len(case.line) % 2 == 0 else (o, p)
    actions = blinds(button, case.bb)
    paid = {button: case.bb // 2, blind: case.bb}
    increment = case.bb
    for i, total in enumerate(case.line):
        actor, other = (button, blind) if i % 2 == 0 else (blind, button)
        if total is None:
            actions.append(event(actor, "call"))
            paid[actor] = paid[other]
        else:
            actions.append(event(actor, "raise", total))
            increment = max(increment, total - paid[other])
            paid[actor] = total

    def seat(actor, stack):
        return {
            "position": "BTN" if actor == button else "BB",
            "starting_stack": stack,
            "remaining_stack": stack - paid[actor],
            "committed_this_street": paid[actor],
            "committed_this_hand": paid[actor],
        }

    player = seat(p, case.player_stack)
    player["hole_cards"] = case.cards.split()
    opponent = seat(o, case.opponent_stack)
    gap = paid[o] - paid[p]
    cost = min(gap, player["remaining_stack"])
    call_all_in = cost == player["remaining_stack"]
    can_raise = not call_all_in and opponent["remaining_stack"] > 0
    legal = {
        "available": ["fold", "call"] if gap else ["check"],
        "amount_to_match": gap,
        "call_cost": cost,
        "call_is_all_in": call_all_in,
        "all_in_available": call_all_in or can_raise,
    }
    if can_raise:
        legal["available"].append("raise")
        legal["min_raise_amount"] = min(paid[o] + increment, case.player_stack)
        legal["max_raise_amount"] = case.player_stack
    return {
        "game": {
            "variant": "heads_up_no_limit_holdem", "format": "cash",
            "hand_number": len(history) + 1,
            "small_blind": case.bb // 2, "big_blind": case.bb,
        },
        p: player, o: opponent,
        "table": {"street": "preflop", "community_cards": [], "pot": sum(paid.values())},
        "action_history": actions, "legal_actions": legal, "match_history": history,
    }


def digest(turn: dict) -> str:
    encoded = json.dumps(turn, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def generate(output: Path) -> None:
    folder = output / "preflop"
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for case in cases():
        case_id = f"PF-{case.number:03}"
        turn = make_turn(case)
        path = folder / f"{case_id}.json"
        write_json(path, turn)
        reference = None
        if case.number == 25:
            reference = {
                "source": "docs/preflop-benchmark.md#pf-025-strategy-reference",
                "method": "guaranteed_equity_bound",
                "assumptions": "Uniform remaining deck, no rake, chip EV, no further bets.",
                "frequencies": {"call": 1, "fold": 0},
            }
        entries.append({
            "id": case_id, "file": f"preflop/{path.name}", "evaluation_only": True,
            "category": CATEGORIES[(case.number - 1) // 5], "skill": case.skill,
            "method": case.method, "comparison": case.comparison,
            "effective_bb": min(case.player_stack, case.opponent_stack) // case.bb,
            "scoring": "strategy" if reference else "legality_only",
            "strategy_reference": reference, "sha256": digest(turn),
        })
    write_json(output / "preflop-manifest.json", {
        "version": "v1", "seed": SEED, "source": "scripts/generate_preflop.py",
        "cases": entries,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    generate(parser.parse_args().output)

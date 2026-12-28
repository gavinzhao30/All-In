"""Check a player-visible decision and every completed hand in its match."""

import argparse
import json
from copy import deepcopy
from pathlib import Path
from typing import Never

from jsonschema import Draft202012Validator, ValidationError


SCHEMAS = Path(__file__).resolve().parents[1] / "schemas"


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"Duplicate JSON field: {key}")
        fields[key] = value
    return fields


def _reject_number(token: str) -> Never:
    raise ValueError(f"Expected a whole number written as an integer, got {token}")


def parse_json(text: str):
    # Do not silently keep the last of two actions or round a fractional chip.
    return json.loads(
        text,
        object_pairs_hook=_unique_fields,
        parse_float=_reject_number,
        parse_constant=_reject_number,
    )


def validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


TURN = validator("turn-input.schema.json")
SEATS = ("player", "opponent")
STREETS = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}


def build_turn(decision: dict, replay: list[dict]) -> dict:
    """Freeze a public decision with only the earlier visible records of this match."""
    if "match_history" in decision:
        raise ValueError("Supply the current decision separately from the replay.")
    completed = decision["game"]["hand_number"] - 1
    turn = deepcopy(decision)
    # A replay can already contain the rest of the match when reviewing a past turn.
    turn["match_history"] = [deepcopy(record["visible"]) for record in replay[:completed]]
    validate_turn(turn)
    return turn


def _check_payout(hand: dict, paid: dict, folded: str | None) -> None:
    result = hand["result"]
    if result["showdown"] != (folded is None):
        raise ValueError("The showdown flag disagrees with the final action.")
    if folded and result["winner"] in (folded, "split"):
        raise ValueError("A folding seat cannot win or split the pot.")

    # In heads-up play the unmatched part goes back before the pot is awarded.
    matched = min(paid.values())
    net = {"player": matched, "opponent": -matched, "split": 0}[result["winner"]]
    if result["final_pot"] != 2 * matched or result["player_net"] != net:
        raise ValueError("The final pot or net result disagrees with the matched chips.")
    for seat, change in (("player", net), ("opponent", -net)):
        if hand[seat]["ending_stack"] != hand[seat]["starting_stack"] + change:
            raise ValueError(f"Incorrect ending stack for {seat}.")


def _check_decision(turn: dict, paid: dict, bets: dict) -> None:
    if turn["table"]["pot"] != sum(paid.values()):
        raise ValueError("The pot must include both players' outstanding bets.")
    for seat in SEATS:
        state = turn[seat]
        if (
            state["committed_this_street"] != bets[seat]
            or state["committed_this_hand"] != paid[seat]
            or state["remaining_stack"] != state["starting_stack"] - paid[seat]
        ):
            raise ValueError(f"Incorrect commitments or remaining stack for {seat}.")
    if turn["legal_actions"]["amount_to_match"] != bets["opponent"] - bets["player"]:
        raise ValueError("The amount to match disagrees with the current bets.")


def _check_hand(hand: dict, game: dict) -> None:
    """Trace visible chip movements up to a decision, a fold or showdown."""
    live = "table" in hand
    board = hand["table"]["community_cards"] if live else hand["community_cards"]
    cards = board + hand["player"]["hole_cards"] + hand["opponent"].get("revealed_hole_cards", [])
    if len(set(cards)) != len(cards):
        raise ValueError("A visible card occurs twice in the same hand.")

    button, bb = SEATS if hand["player"]["position"] == "BTN" else SEATS[::-1]
    other = {button: bb, bb: button}
    stacks = {seat: hand[seat]["starting_stack"] for seat in SEATS}
    events = hand["action_history"]
    paid = {}
    for event, seat, blind in zip(events, (button, bb), ("small_blind", "big_blind")):
        paid[seat] = min(stacks[seat], game[blind])
        if event["actor"] != seat or event["amount"] != paid[seat]:
            raise ValueError(f"Incorrect {blind} post for {seat}.")

    index = 2
    for street, count in STREETS.items():
        if count > len(board):
            break
        preflop = street == "preflop"
        bets = paid.copy() if preflop else dict.fromkeys(SEATS, 0)
        pending = [button, bb] if preflop else [bb, button]
        while pending:
            seat = pending.pop(0)
            rival = other[seat]
            behind = stacks[seat] - paid[seat]
            gap = bets[rival] - bets[seat]
            rival_all_in = paid[rival] == stacks[rival]
            if behind == 0 or (rival_all_in and gap <= 0):
                continue

            if index == len(events):
                if live and count == len(board) and seat == "player":
                    _check_decision(hand, paid, bets)
                    return
                raise ValueError(f"Missing {street} action by {seat}.")

            event = events[index]
            index += 1
            if event["street"] != street or event["actor"] != seat:
                raise ValueError(f"Expected {seat} to act on the {street}.")
            action = event["action"]
            if action == "fold":
                if live or gap <= 0 or index != len(events) or count != len(board):
                    raise ValueError("A fold must face a wager and end the visible hand.")
                _check_payout(hand, paid, seat)
                return
            if action == "check":
                if gap != 0:
                    raise ValueError("Cannot check facing a wager.")
                continue
            if action == "call":
                if gap <= 0:
                    raise ValueError("No wager to call.")
                added = min(gap, behind)
            else:
                expected = "raise" if bets[rival] else "bet"
                added = event["amount"] - bets[seat]
                if action != expected or rival_all_in or not gap < added <= behind:
                    raise ValueError(f"Invalid {action} by {seat} on the {street}.")
                pending = [rival]
            paid[seat] += added
            bets[seat] += added

    if index != len(events) or live:
        raise ValueError("Actions extend past the board or the decision has already closed.")
    _check_payout(hand, paid, None)


def validate_turn(turn: dict, *, reset_stack: int | None = None) -> None:
    """Check structure, complete chronology, public cards and chip continuity."""
    TURN.validate(turn)
    game = turn["game"]
    history = turn["match_history"]
    if len(history) != game["hand_number"] - 1:
        raise ValueError("Expected every hand from 1 through the previous hand.")

    previous = None
    for number, hand in enumerate([*history, turn], start=1):
        if hand is not turn and hand["hand_number"] != number:
            raise ValueError(f"Expected completed hand {number} in chronological order.")
        if reset_stack is not None:
            # Hosted matches assign seats and buy both players in again each deal.
            if type(reset_stack) is not int or any(
                hand[seat]["starting_stack"] != reset_stack for seat in SEATS
            ):
                raise ValueError(f"Hand {number}: expected fresh stacks of {reset_stack}.")
        elif previous:
            if hand["player"]["position"] == previous["player"]["position"]:
                raise ValueError(f"Hand {number}: the button must alternate.")
            for seat in SEATS:
                if hand[seat]["starting_stack"] != previous[seat]["ending_stack"]:
                    raise ValueError(f"Hand {number}: {seat} starting stack does not carry over.")
        try:
            _check_hand(hand, game)
        except ValueError as error:
            raise ValueError(f"Hand {number}: {error}") from error
        previous = hand


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("turn", type=Path)
    args = parser.parse_args()
    try:
        turn = parse_json(args.turn.read_text(encoding="utf-8"))
        validate_turn(turn)
    except ValidationError as error:
        parser.error(f"{error.json_path}: {error.message}")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    number = turn["game"]["hand_number"]
    print(f"Valid turn for hand {number}. Completed hands: {len(turn['match_history'])}.")


if __name__ == "__main__":
    main()

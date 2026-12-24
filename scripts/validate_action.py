"""Check a saved action against a turn without applying it to a game."""

import argparse
import json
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


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


TURN = _validator("turn-input.schema.json")
RESPONSE = _validator("action-response.schema.json")


def chips_added(turn: dict, response: dict) -> int:
    """Validate both objects and return the additional chips for this decision."""
    TURN.validate(turn)
    RESPONSE.validate(response)
    legal = turn["legal_actions"]
    action = response["action"]
    if action not in legal["available"]:
        raise ValueError(f"{action} is unavailable. Choose from {', '.join(legal['available'])}.")

    if action in ("fold", "check"):
        return 0
    player = turn["player"]
    stack = player["remaining_stack"]
    if action == "call":
        if legal["call_cost"] != min(legal["amount_to_match"], stack):
            raise ValueError("The call cost conflicts with the gap or remaining stack.")
        if legal["call_is_all_in"] != (legal["call_cost"] == stack):
            raise ValueError("The all-in call flag conflicts with the remaining stack.")
        return legal["call_cost"]

    amount = response["amount"]
    minimum = legal[f"min_{action}_amount"]
    maximum = legal[f"max_{action}_amount"]
    if not minimum <= amount <= maximum:
        raise ValueError(f"{action} amount {amount} is outside the legal range {minimum}..{maximum}.")

    added = amount - player["committed_this_street"]
    if not legal["amount_to_match"] < added <= stack:
        raise ValueError("The wager conflicts with the turn's commitments or remaining stack.")
    if added == stack and not legal["all_in_available"]:
        raise ValueError("An all-in is unavailable on this turn.")
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("turn", type=Path)
    parser.add_argument("response", type=Path)
    args = parser.parse_args()
    try:
        turn = parse_json(args.turn.read_text(encoding="utf-8"))
        response = parse_json(args.response.read_text(encoding="utf-8"))
        added = chips_added(turn, response)
    except ValidationError as error:
        parser.error(f"{error.json_path}: {error.message}")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Valid {response['action']}. Chips added: {added}.")


if __name__ == "__main__":
    main()

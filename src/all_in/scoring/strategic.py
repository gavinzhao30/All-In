"""Score an individual saved response against a verified private reference."""

from math import isclose

from src.all_in.clients.decision import validate_reply
from src.all_in.clients.openai_client import Reply
from src.all_in.solvers.ev import loss
from src.all_in.solvers.solution import grouped, validate_strategy


def score_position(turn, reference, reply, rules):
    """Use one reference group for reporting, but award credit to every tied leader."""
    key = reference["id"]
    bb = turn["game"]["big_blind"]
    row = {"id": key, "street": turn["table"]["street"],
           "stack_bb": f"{turn['player']['starting_stack']/bb:g}",
           "reference_action": None, "preferred": None, "supported": None, "ev": None}
    if key in rules["excluded_references"]:
        return dict(row, outcome="excluded", reason=rules["excluded_references"][key])

    strategy = reference["strategy"]
    tolerance = rules["frequency_tolerance"]
    validate_strategy(strategy, tolerance)
    frequencies = grouped(strategy)
    if set(frequencies) != set(turn["legal_actions"]["available"]):
        raise ValueError(f"Reference does not cover legal actions for {key}.")
    leader = max(frequencies, key=frequencies.get)
    row["reference_action"] = leader
    if reply is None:
        return dict(row, outcome="pending")

    status, move, added = validate_reply(turn, reply)
    if status != "valid":
        return dict(row, outcome="invalid", reason=status, preferred=False, supported=False)

    frequency = frequencies[move["action"]]
    preferred = isclose(frequency, frequencies[leader], rel_tol=0, abs_tol=tolerance)
    supported = preferred or frequency >= rules["support_threshold"]
    outcome = "preferred" if preferred else "supported" if supported else "unsupported"
    return dict(row, outcome=outcome, preferred=preferred, supported=supported,
                action=move, all_in=added == turn["player"]["remaining_stack"],
                action_frequency=frequency,
                ev=loss(strategy, move, bb, turn["table"]["pot"]))

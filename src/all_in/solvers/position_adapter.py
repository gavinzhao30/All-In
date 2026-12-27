"""Bridge between PokerKit turns and a preflop or single-street-rooted UPI tree."""

from scripts.postflop_engine import ROUNDS, legal_actions, play, replay, seats
from scripts.validate_action import chips_added
from scripts.validate_history import validate_turn


def sample_turn(config, street, decision):
    """Build a fresh development example. Private solver ranges never enter the turn."""
    data = config["cases"][street]
    hand, line = decision
    board = data["board"]
    bb = config["big_blind"]
    if config["rake"] or config["ante"] or bb % 2:
        raise ValueError("Expected no rake, no antes and an even big blind.")
    button_acts = (street == "preflop") == (len(line) % 2 == 0)
    order = seats("player" if button_acts else "opponent")
    stacks = dict.fromkeys(order, config["stack"])
    state, events = play(bb, order, stacks, hand.split(), board, [*data["previous"], line])
    if state.actor_index != order.index("player") or state.street_index != ROUNDS.index(street):
        raise ValueError("Script did not reach the specified decision.")
    turn = {
        "game": {"variant": "heads_up_no_limit_holdem", "format": "cash",
                 "hand_number": 1, "small_blind": bb // 2, "big_blind": bb},
        "action_history": events, "match_history": [],
        "table": {"street": street, "community_cards": board, "pot": state.total_pot_amount},
        "legal_actions": legal_actions(state),
    }
    for i, seat in enumerate(order):
        turn[seat] = {
            "position": "BTN" if i else "BB", "starting_stack": stacks[seat],
            "remaining_stack": state.stacks[i], "committed_this_street": state.bets[i],
            "committed_this_hand": stacks[seat] - state.stacks[i],
        }
    turn["player"]["hole_cards"] = hand.split()
    validate_turn(turn)
    replay(turn, bb)
    return turn


def node_id(turn):
    """The postflop solver root is the start of the decision street."""
    parts = ["r", "0"]
    for action in turn["action_history"][2:]:
        if action["street"] == turn["table"]["street"]:
            parts.append(f"b{action['amount']}" if "amount" in action else "c")
    return ":".join(parts)


def state_key(turn):
    order = ("player", "opponent") if turn["player"]["position"] == "BB" else ("opponent", "player")
    bets = [turn[s]["committed_this_street"] for s in order]
    stacks = [turn[s]["remaining_stack"] + b for s, b in zip(order, bets)]
    pot = turn["table"]["pot"] - sum(bets)
    return ("OOP" if order[0] == "player" else "IP", *bets, pot, min(stacks))


def check_node(turn, info, stack):
    """Check actor, public cards, effective stack, both wagers and dead money."""
    role, oop, ip, pot, effective = state_key(turn)
    board = " ".join(turn["table"]["community_cards"]) or "---"
    if (info[:3] != [node_id(turn), role + "_DEC", board] or
            list(map(int, info[3].split())) != [oop, ip, pot] or stack != effective):
        raise ValueError(f"PokerKit and solver disagree at {node_id(turn)}: {info[:4]}, {stack}")
    return role


def actions(turn, children):
    legal = turn["legal_actions"]["available"]
    result = []
    for child in children:
        parent, token = child.rsplit(":", 1)
        if parent != node_id(turn):
            raise ValueError("Wrong child node")
        if token == "c":
            action = {"action": "call" if "call" in legal else "check"}
        elif token == "f":
            action = {"action": "fold"}
        elif token.startswith("b"):
            action = {"action": "bet" if "bet" in legal else "raise", "amount": int(token[1:])}
        else:
            raise ValueError(f"Unexpected child {child}")
        chips_added(turn, action)
        result.append(action)
    if set(legal) != {a["action"] for a in result} or len(set(children)) != len(children):
        raise ValueError("Missing or duplicated solver actions.")
    return result


def postflop_script(config, root, ranges, *, probe=None):
    """Start a new street with solver-derived, preflop-conditional reach vectors."""
    from .tree import lines

    street = root["table"]["street"]
    _, oop, ip, pot, stack = state_key(root)
    if oop or ip or node_id(root) != "r:0" or street == "preflop":
        raise ValueError("Expected a fresh postflop street.")
    commands = []
    for role in ("OOP", "IP"):
        values = ranges[role]
        if (len(values) != 1326 or not all(0 <= x <= 1 for x in values) or not any(values)):
            raise ValueError(f"Invalid {role} range.")
        commands.append(f"set_range {role} " + " ".join(f"{w:.10g}" for w in values))
    commands.extend(["set_board " + "".join(root["table"]["community_cards"]),
                     f"set_pot 0 0 {pot}", f"set_eff_stack {stack}", "small_strats on"])
    # Fold forced checkdowns into their expected showdown values.
    if config["postflop"]["depth"][street] != "river":
        commands.append("set_collapse_checkdowns on")
    commands.extend(lines(config, pot, stack, street, config["postflop"]["depth"][street], probe=probe))
    return commands + ["build_tree"]

"""Play scripted prefixes and independently replay the public JSON through PokerKit."""

from pokerkit import Automation, Mode, NoLimitTexasHoldem, StandardHighHand

if __package__:
    from .preflop_history import blinds, event
else:
    from preflop_history import blinds, event


ROUNDS = ("preflop", "flop", "turn", "river")
PLAYER, OPPONENT = "player", "opponent"


def seats(button):
    # PokerKit posts the heads-up big blind in seat zero.
    return (OPPONENT, PLAYER) if button == PLAYER else (PLAYER, OPPONENT)


def start(bb, order, stacks, cards, shown=()):
    state = NoLimitTexasHoldem.create_state(
        (Automation.ANTE_POSTING, Automation.BET_COLLECTION, Automation.BLIND_OR_STRADDLE_POSTING),
        True, 0, (bb // 2, bb), bb, [stacks[seat] for seat in order], 2, mode=Mode.CASH_GAME,
    )
    for seat in order:
        hand = cards if seat == PLAYER else shown
        state.deal_hole("".join(hand) if hand else "????")
    return state


def deal(state, index, board):
    if index:
        state.burn_card("??")
        state.deal_board("".join(board[:3]) if index == 1 else board[index + 1])


def play(bb, order, stacks, cards, board, lines, shown=()):
    state = start(bb, order, stacks, cards, shown)
    history = blinds(order[1], bb)
    for index, tokens in enumerate(lines):
        deal(state, index, board)
        for token in tokens:
            if state.actor_index is None:
                raise ValueError("Action after betting closed.")
            actor = order[state.actor_index]
            amount = None
            if token in ("x", "c"):
                action = "call" if state.checking_or_calling_amount else "check"
                if (token == "x") != (action == "check"):
                    raise ValueError("Invalid check or call in template.")
                state.check_or_call()
            elif token == "f":
                if not state.checking_or_calling_amount:
                    raise ValueError("Cannot fold when checking is free.")
                action = "fold"
                state.fold()
            else:
                action = "raise" if max(state.bets) else "bet"
                amount = state.max_completion_betting_or_raising_to_amount if token == "!" else token
                state.complete_bet_or_raise_to(amount)
            history.append(event(actor, action, amount, ROUNDS[index]))
    return state, history


def legal_actions(state):
    actor = state.actor_index
    gap = max(state.bets) - state.bets[actor]
    cost = state.checking_or_calling_amount
    minimum = state.min_completion_betting_or_raising_to_amount
    maximum = state.max_completion_betting_or_raising_to_amount
    call_all_in = cost == state.stacks[actor]
    legal = {
        "available": ["fold", "call"] if gap else ["check"],
        "amount_to_match": gap, "call_cost": cost, "call_is_all_in": call_all_in,
        "all_in_available": call_all_in or maximum == state.bets[actor] + state.stacks[actor],
    }
    if minimum is not None:
        action = "raise" if max(state.bets) else "bet"
        legal["available"].append(action)
        legal[f"min_{action}_amount"] = minimum
        legal[f"max_{action}_amount"] = maximum
    return legal


def snapshot(spot, history):
    bb, stacks, cards, board, lines = spot.deal()
    stacks = dict(zip((PLAYER, OPPONENT), stacks, strict=True))
    order = seats(PLAYER if len(lines[-1]) % 2 else OPPONENT)
    state, actions = play(bb, order, stacks, cards, board, lines)
    if state.actor_index != order.index(PLAYER) or state.street_index != ROUNDS.index(spot.street):
        raise ValueError(f"{spot.id}: wrong decision point")
    return decision_view(state, order, stacks, bb, cards, board, actions, history)


def decision_view(state, order, stacks, bb, cards, board, actions, history):
    """Build the shared player view at a verified PokerKit decision point."""
    turn = {
        "game": {
            "variant": "heads_up_no_limit_holdem", "format": "cash",
            "hand_number": len(history) + 1, "small_blind": bb // 2, "big_blind": bb,
        },
        "table": {"street": ROUNDS[state.street_index], "community_cards": board,
                  "pot": state.total_pot_amount},
        "action_history": actions, "legal_actions": legal_actions(state), "match_history": history,
    }
    for index, seat in enumerate(order):
        turn[seat] = {
            "position": "BB" if index == 0 else "BTN",
            "starting_stack": stacks[seat], "remaining_stack": state.stacks[index],
            "committed_this_street": state.bets[index],
            "committed_this_hand": stacks[seat] - state.stacks[index],
        }
    turn[PLAYER]["hole_cards"] = cards
    return turn


def showdown(cards, shown, board):
    hero = StandardHighHand.from_game("".join(cards), "".join(board))
    rival = StandardHighHand.from_game("".join(shown), "".join(board))
    return PLAYER if hero > rival else OPPONENT if hero < rival else "split"


def replay(hand, bb):
    """Consume stored events rather than generator templates. Also check prior hands."""
    order = (PLAYER, OPPONENT) if hand[PLAYER]["position"] == "BB" else (OPPONENT, PLAYER)
    cards = hand[PLAYER]["hole_cards"]
    shown = hand[OPPONENT].get("revealed_hole_cards", [])
    board = hand.get("table", hand)["community_cards"]
    stacks = {seat: hand[seat]["starting_stack"] for seat in order}
    state = start(bb, order, stacks, cards, shown)
    events = hand["action_history"]
    for index, seat in enumerate(order):
        post = events[1 - index]
        if post["actor"] != seat or post["amount"] != state.bets[index]:
            raise ValueError("Blind mismatch")
    street = 0
    for item in events[2:]:
        target = ROUNDS.index(item["street"])
        while street < target:
            street += 1
            deal(state, street, board)
        if state.actor_index != order.index(item["actor"]):
            raise ValueError("Actor mismatch")
        action = item["action"]
        if action in ("bet", "raise"):
            if (action == "raise") != bool(max(state.bets)):
                raise ValueError("Bet/raise mismatch")
            state.complete_bet_or_raise_to(item["amount"])
        elif action == "fold":
            state.fold()
        else:
            if (action == "call") != bool(state.checking_or_calling_amount):
                raise ValueError("Call/check mismatch")
            state.check_or_call()
    if "result" in hand:
        result = hand["result"]
        if state.actor_index is not None:
            raise ValueError("Unfinished prior hand")
        if shown and showdown(cards, shown, board) != result["winner"]:
            raise ValueError("Wrong showdown winner")
        return
    if street < ROUNDS.index(hand["table"]["street"]):
        deal(state, street + 1, board)
    if state.actor_index != order.index(PLAYER) or state.street_index != ROUNDS.index(hand["table"]["street"]):
        raise ValueError("Wrong decision point")
    if state.total_pot_amount != hand["table"]["pot"] or legal_actions(state) != hand["legal_actions"]:
        raise ValueError("PokerKit pot, actions or limits disagree")
    for index, seat in enumerate(order):
        if (state.stacks[index] != hand[seat]["remaining_stack"]
                or state.bets[index] != hand[seat]["committed_this_street"]):
            raise ValueError("PokerKit chip mismatch")

"""Raw observation pairs for flop folds, second barrels and river showdowns."""

if __package__:
    from .postflop_engine import PLAYER, OPPONENT, play, seats, showdown
else:
    from postflop_engine import PLAYER, OPPONENT, play, seats, showdown


# Four comparable opportunities interleaved with other hands at the opposite seat.
FLOPS = (
    ("Ad 7s", "Kh 8c 3d 5h", 25, 15),
    ("8d 7d", "Qs 9h 2s 6h", 20, 14),
    ("Jh Tc", "Kd 7s 4s 2h", 30, 20),
    ("Ac 4c", "Qd 8c 3s Ks", 25, 22),
)
TURNS = (
    ("9d 8d", "9h 5h 2c As 4c", 25, 18, 55),
    ("4d 4s", "Jc 6c 2h Kd 9s", 20, 22, 40),
    ("Qc Jc", "Kc Tc 3s 2d 6h", 30, 30, 95),
    ("Kh 7h", "As 7c 5d 2s Td", 25, 17, 50),
)
# The player wins either way. Only the cards actually shown by the opponent differ.
RIVERS = (
    ("Qh 9h", "Qd 7c 2d 4s 9c", "Ad 5d", "Qs Ks", "25 c/x 15 c/x x/x 55 c"),
    ("8h 8c", "Th 8s 3s 4d Jc", "7s 6s", "As Jh", "20 c/x x/x 24 c/x 80 c"),
    ("Kh 6s", "Kc 6d 2h 9d 3c", "Qd Jd", "Ks Qh", "25 c/x 22 c/x 58 c/x 125 c"),
    ("Jc Qh", "Jh 6c 4c Qs 3d", "Ac 8c", "Kd Qc", "30 c/x 25 c/x x/x 75 c"),
)
OTHER = (
    ("Ad 3c", "", "25 85 f"),
    ("7s 6s", "Kc 9d 2h", "25 c/31 f"),
    ("Kc Qc", "", "30 95 214 f"),
    ("5d 5h", "Ah Tc 4h Qs", "20 c/x x/32 f"),
)


def opportunity(pair, index, frequent):
    if pair == "flop_folds":
        cards, board, opening, bet = FLOPS[index]
        line = f"{opening} c/x {bet}"
        if frequent:
            return cards, board[:-3], line + " f", ""
        return cards, board, line + " c/x 48 f", ""
    if pair == "turn_pressure":
        cards, board, opening, flop, bet = TURNS[index]
        line = f"{opening} c/x {flop} c/x"
        if frequent:
            return cards, board[:-3], line + f" {bet} f", ""
        return cards, board, line + f" x/x {bet} f", ""
    cards, board, bluff, value, line = RIVERS[index]
    return cards, board, line, bluff if frequent else value


def prior_hands(spot):
    pair = spot.comparison
    if pair not in ("flop_folds", "turn_pressure", "river_bluffs"):
        return []
    button = PLAYER if pair == "flop_folds" else OPPONENT
    opposite = OPPONENT if button == PLAYER else PLAYER
    high = spot.id in ("FL-004", "TN-014", "RV-024")
    records = []
    for i, other in enumerate(OTHER):
        # Three occurrences versus one, with both variants showing counterexamples.
        frequent = i == 0 or (high and i in (1, 2))
        records.append((button, *opportunity(pair, i, frequent)))
        records.append((opposite, *other, ""))

    # Work backward from the identical 100 BB stacks at the target decision.
    # No historical bet is stack-limited. Replay again with the resulting real stacks.
    balance = 1000
    history = []
    for number, record in reversed(list(enumerate(records, 1))):
        btn, cards, board, line, shown = record
        lines = [[int(v) if v.isdigit() else v for v in group.split()] for group in line.split("/")]
        order = seats(btn)
        state, actions = play(10, order, {PLAYER: 1000, OPPONENT: 1000},
                              cards.split(), board.split(), lines, shown.split())
        matched = min(1000 - stack for stack in state.stacks)
        if shown:
            winner = showdown(cards.split(), shown.split(), board.split())
        else:
            winner = OPPONENT if actions[-1]["actor"] == PLAYER else PLAYER
        net = {PLAYER: matched, OPPONENT: -matched, "split": 0}[winner]
        hand = {
            "hand_number": number,
            PLAYER: {"position": "BTN" if btn == PLAYER else "BB", "hole_cards": cards.split(),
                     "starting_stack": balance - net, "ending_stack": balance},
            OPPONENT: {"position": "BTN" if btn == OPPONENT else "BB",
                       "starting_stack": 2000 - balance + net, "ending_stack": 2000 - balance},
            "community_cards": board.split(), "action_history": actions,
            "result": {"winner": winner, "player_net": net, "showdown": bool(shown),
                       "final_pot": matched * 2},
        }
        if shown:
            hand[OPPONENT]["revealed_hole_cards"] = shown.split()
        history.append(hand)
        balance -= net
    return history[::-1]

"""Two synthetic 12-hand histories with identical chip outcomes and different betting lines."""


def event(actor, action, amount=None, street="preflop"):
    item = {"street": street, "actor": actor, "action": action}
    if amount is not None:
        item["amount"] = amount
    return item


def blinds(button, big_blind):
    other = "opponent" if button == "player" else "player"
    return [
        event(button, "post_small_blind", big_blind // 2),
        event(other, "post_big_blind", big_blind),
    ]


def prior_hands(*, frequent_reraises: bool) -> list[dict]:
    """Hold cards, seats and payouts fixed across twelve completed hands."""
    p, o = "player", "opponent"
    hands = []
    balance = 1000

    def finish(cards, actions, net, board="", shown=""):
        nonlocal balance
        number = len(hands) + 1
        button = p if number % 2 else o
        hand = {
            "hand_number": number,
            p: {"position": "BTN" if button == p else "BB", "hole_cards": cards.split(),
                "starting_stack": balance, "ending_stack": balance + net},
            o: {"position": "BTN" if button == o else "BB", "starting_stack": 2000 - balance,
                "ending_stack": 2000 - balance - net},
            "community_cards": board.split(),
            "action_history": blinds(button, 10) + actions,
            "result": {"winner": p if net > 0 else o, "final_pot": 2 * abs(net),
                       "player_net": net, "showdown": bool(shown)},
        }
        if shown:
            hand[o]["revealed_hole_cards"] = shown.split()
        hands.append(hand)
        balance += net

    def defend(cards, opening, reraise, board, lead):
        line = [event(p, "raise", opening)]
        if frequent_reraises:
            line += [event(o, "raise", reraise), event(p, "fold")]
            finish(cards, line, -opening)
        else:
            line += [event(o, "call"), event(o, "bet", lead, "flop"),
                     event(p, "fold", street="flop")]
            finish(cards, line, -opening, board)

    defend("Jc 6c", 25, 80, "Kh 9s 3d", 32)
    finish("Ac Qs", [event(o, "raise", 25), event(p, "raise", 79), event(o, "fold")], 25)
    defend("8d 7h", 20, 72, "As Qh 4c", 25)
    checks = [event(actor, "check", street=street)
              for street in ("flop", "turn", "river") for actor in (p, o)]
    finish("6d 3s", [event(o, "call"), event(p, "check"), *checks], -10,
           "Qs 8h 4d 4c 7s", "Kc 2c")
    finish("Ks Kd", [event(p, "raise", 25), event(o, "raise", 80),
                     event(p, "raise", 180), event(o, "fold")], 80)
    finish("9s 8s", [event(o, "raise", 30), event(p, "call"),
                     event(p, "check", street="flop"), event(o, "bet", 34, "flop"),
                     event(p, "fold", street="flop")], -30, "Ad Kh 3c")
    defend("Qd 5s", 25, 85, "Jc 9h 7h", 21)
    finish("7h 2s", [event(o, "fold")], 5)
    finish("Ah Tc", [event(p, "raise", 25), event(o, "call"),
                     event(o, "check", street="flop"), event(p, "bet", 18, "flop"),
                     event(o, "fold", street="flop")], 25, "As 6c 2d")
    finish("Jh Js", [event(o, "raise", 30), event(p, "raise", 100), event(o, "fold")], 30)
    defend("Ts 7s", 25, 91, "Ac Kd 4h", 29)
    finish("5c 5d", [event(o, "raise", 30), event(p, "call"), *checks[:2],
                     event(p, "check", street="turn"), event(o, "bet", 42, "turn"),
                     event(p, "fold", street="turn")], -30, "Qd 9d 2h Ks")
    return hands

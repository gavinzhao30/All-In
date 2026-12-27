"""Legal whole-chip branches shared by preflop lookahead and postflop subgames."""

from scripts.postflop_engine import ROUNDS


def lines(config, pot, stack, first, last, offset=0, probe=None):
    """Enumerate UPI totals from tree root. Allow one sized raise, then shoves."""
    menu = config["postflop"]
    later = config["future_streets"]
    if (menu["max_non_all_in_raises"] != 1 or not menu["include_all_in"] or not later["include_all_in"]
            or first == "preflop" or ROUNDS.index(last) < ROUNDS.index(first)):
        raise ValueError("Unsupported betting tree.")
    bb = config["big_blind"]
    end = ROUNDS.index(last)

    def walk(prefix, paid, street):
        if street < end:
            yield from walk(prefix + [paid, paid], paid, street + 1)
        # Preflop exits have an initial investment. Every street there is future.
        sizes = later if offset or prefix else menu
        current = pot + 2 * (paid - offset)
        left = stack - paid
        bets = {min(left, max(bb, round(current * pct / 100)))
                for pct in sizes["bets_percent"]} | {left}
        if not prefix and probe is not None:
            if not min(bb, left) <= probe <= left or probe in bets:
                raise ValueError("Expected a legal off-grid opening bet.")
            bets.add(probe)
        for start in (prefix, prefix + [paid]):
            for bet in sorted(bets):
                branch = start + [paid + bet]
                if bet == left or street == end:
                    yield branch
                else:
                    yield from walk(branch + [paid + bet], paid + bet, street + 1)
                if bet == left:
                    continue
                raises = {min(left, max(2 * bet, round(bet * x)))
                          for x in sizes["raise_multiples"]} | {left}
                for size in sorted(raises):
                    raised = branch + [paid + size]
                    if size < left:
                        yield raised + [stack]
                        if street < end:
                            yield from walk(raised + [paid + size], paid + size, street + 1)
                    else:
                        yield raised

    for path in walk([], offset, ROUNDS.index(first)):
        yield "add_line " + " ".join(map(str, path))

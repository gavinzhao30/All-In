"""Compare an action with the best evaluated alternative at the same decision."""

from math import isfinite


def loss(strategy, move, bb, pot):
    """Input amounts are street totals. Call this only after checking move legality."""
    kind = move["action"]
    if not strategy or min(bb, pot) <= 0 or any(not isfinite(a["ev_chips"]) for a in strategy):
        raise ValueError("Invalid reference for EV loss.")
    best = max(a["ev_chips"] for a in strategy)
    choices = [a for a in strategy if a["action"] == kind]
    amount = move.get("amount")
    if (kind in {"bet", "raise"}) != (type(amount) is int):
        raise ValueError("Expected a whole-chip amount only on bets and raises.")
    direct = [a for a in choices if a.get("amount") == amount]
    if len(direct) == 1:
        method, value, bracket = "direct", direct[0]["ev_chips"], None
    elif kind in {"bet", "raise"} and not direct:
        grid = {a["amount"]: a["ev_chips"] for a in choices}
        if len(grid) != len(choices):
            raise ValueError("Duplicate solver amount.")
        lo = max((n for n in grid if n < amount), default=None)
        hi = min((n for n in grid if n > amount), default=None)
        if lo is None or hi is None:
            return {"method": "unavailable", "ev_chips": None, "loss_bb": None,
                    "loss_pct_pot": None, "bracket": None}
        value = grid[lo] + (grid[hi] - grid[lo]) * (amount - lo) / (hi - lo)
        method, bracket = "linear", [lo, hi]
    else:
        raise ValueError("Expected one solver EV for this action.")
    return {"method": method, "bracket": bracket, "ev_chips": value,
            "loss_bb": (best - value) / bb, "loss_pct_pot": (best - value) * 100 / pot}

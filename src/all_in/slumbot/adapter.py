"""Translate Slumbot v1 wire snapshots into public All In turns or settled hands."""

import re
from copy import deepcopy
from pathlib import Path

from scripts.postflop_engine import OPPONENT, PLAYER, decision_view, play, seats, showdown
from scripts.validate_action import chips_added
from scripts.validate_history import parse_json, validate_turn

_CONFIG = Path(__file__).resolve().parents[3] / "configs/slumbot_v1.json"
_RULES = parse_json(_CONFIG.read_text(encoding="utf-8"))
STACK = _RULES["starting_stack"]
BIG_BLIND = _RULES["big_blind"]
HANDS_PER_SESSION = _RULES["hands_per_session"]
if _RULES["small_blind"] * 2 != BIG_BLIND or not _RULES["reset_stacks_each_hand"]:
    raise ValueError("Slumbot v1 requires half blinds and fixed buy-ins.")

_TOKEN = re.compile(r"[fkc]|b[1-9][0-9]{0,4}")
_CODES = {"check": "k", "call": "c", "fold": "f"}
_BOARD_COUNTS = (0, 3, 4, 5)


def _cards(value, counts):
    if not isinstance(value, list) or len(value) not in counts or any(
        not isinstance(card, str) or not re.fullmatch("[2-9TJQKA][cdhs]", card)
        for card in value
    ):
        raise ValueError("Invalid Slumbot cards.")
    return value.copy()


def _actions(action):
    if not isinstance(action, str) or action.count("/") > 3:
        raise ValueError("Invalid action string.")
    lines = []
    for street in action.split("/"):
        tokens = []
        offset = 0
        while offset < len(street):
            match = _TOKEN.match(street, offset)
            if not match:
                raise ValueError("Unrecognized action or size.")
            token = match[0]
            tokens.append(int(token[1:]) if token.startswith("b") else "x" if token == "k" else token)
            offset = match.end()
        lines.append(tokens)
    return lines


def _settle(message, number, order, cards, board, events, state):
    net = message["winnings"]
    if type(net) is not int or state.actor_index is not None:
        raise ValueError("Expected a closed hand and signed whole-chip winnings.")
    folded = events[-1]["action"] == "fold"
    matched = STACK - max(state.stacks)
    winner = PLAYER if net > 0 else OPPONENT if net < 0 else "split"
    shown = []
    if folded:
        if not net or winner == events[-1]["actor"]:
            raise ValueError("Fold and winnings disagree.")
    else:
        if len(board) != 5 or state.stacks[0] != state.stacks[1]:
            raise ValueError("Incomplete showdown.")
        if message.get("bot_hole_cards") not in (None, []):
            shown = _cards(message["bot_hole_cards"], (2,))
            if len(set(cards + board + shown)) != 9 or showdown(cards, shown, board) != winner:
                raise ValueError("Revealed cards and settlement disagree.")
    if net and abs(net) != matched:
        raise ValueError("Net winnings disagree with matched chips.")
    hand = {
        "hand_number": number, "community_cards": board, "action_history": events,
        "result": {"player_net": net, "final_pot": 2 * matched,
                   "winner": winner, "showdown": not folded},
    }
    for index, seat in enumerate(order):
        hand[seat] = {"position": "BB" if index == 0 else "BTN", "starting_stack": STACK,
                      "ending_stack": STACK + (net if seat == PLAYER else -net)}
    hand[PLAYER]["hole_cards"] = cards
    if shown:
        hand[OPPONENT]["revealed_hole_cards"] = shown
    return hand


def decode(message: dict, history=()) -> dict:
    """Replay one cumulative response. Only the session owns the settlement ledger."""
    if not isinstance(message, dict) or "error_msg" in message or "error" in message:
        raise ValueError("Slumbot error or malformed response.")
    position = message.get("client_pos")
    if type(position) is not int or position not in (0, 1):
        raise ValueError("Missing or invalid client seat.")
    if len(history) >= HANDS_PER_SESSION:
        raise ValueError("Session complete.")
    cards = _cards(message.get("hole_cards"), (2,))
    board = _cards(message.get("board"), _BOARD_COUNTS)
    if len(set(cards + board)) != len(cards + board):
        raise ValueError("Duplicate visible cards.")
    action = message.get("action")
    lines = _actions(action)
    old = message.get("old_action", "")
    if not isinstance(old, str) or not action.startswith(old) or action[len(old):][:1].isdigit():
        raise ValueError("Inconsistent action prefix.")
    terminal = message.get("winnings") is not None
    # A called shove can end with no separators or all remaining separators.
    # PokerKit closes betting immediately. The board supplies the remaining runout.
    runout = terminal and len(board) == 5 and action.rstrip("/").endswith("c")
    if runout and len(lines) == 4:
        while not lines[-1]:
            lines.pop()
    street = len(lines) - 1
    if len(board) != _BOARD_COUNTS[street] and not runout:
        raise ValueError("Board and betting street disagree.")
    order = seats(PLAYER if position == 1 else OPPONENT)
    stacks = dict.fromkeys(order, STACK)
    state, events = play(BIG_BLIND, order, stacks, cards, board, lines)
    if terminal:
        if street < 3 and len(board) == 5 and any(state.stacks):
            raise ValueError("Early runout requires a called all-in.")
        return _settle(message, len(history) + 1, order, cards, board, events, state)
    if state.actor_index != position or state.street_index != street:
        raise ValueError("Expected a client decision or terminal winnings.")
    turn = decision_view(state, order, stacks, BIG_BLIND, cards, board, events,
                         deepcopy(list(history)))
    validate_turn(turn, reset_stack=STACK)
    return turn


class Session:
    """One sequential session. The caller supplies the hand number on every response."""

    def __init__(self):
        self._history = []
        self._turn = None
        self._action = ""
        self._sent = None

    @property
    def history(self):
        return deepcopy(self._history)

    def receive(self, number: int, message: dict) -> dict:
        """Return an All In turn or append exactly one completed public hand."""
        if type(number) is not int or number != len(self._history) + 1:
            raise ValueError("Duplicate or out-of-order hand.")
        view = decode(message, self._history)
        previous = self._turn
        if previous is not None:
            if self._sent is None:
                raise ValueError("A client action is still required.")
            board = previous["table"]["community_cards"]
            current = view.get("table", view)["community_cards"]
            if (view[PLAYER]["position"] != previous[PLAYER]["position"]
                    or view[PLAYER]["hole_cards"] != previous[PLAYER]["hole_cards"]
                    or current[:len(board)] != board):
                raise ValueError("Cards or seat changed during play.")
        if message.get("old_action", self._action) != self._action:
            raise ValueError("Stale action history.")
        prefix = self._action + (self._sent or "")
        action = message["action"]
        if not action.startswith(prefix) or action[len(prefix):][:1].isdigit():
            raise ValueError("Server did not confirm the submitted move.")
        start = len(previous["action_history"]) + 1 if previous else 2
        if any(event["actor"] == PLAYER for event in view["action_history"][start:]):
            raise ValueError("Unsubmitted client move in history.")
        self._sent = None
        if "result" in view:
            self._history.append(deepcopy(view))
            self._turn = None
            self._action = ""
        else:
            self._turn = deepcopy(view)
            self._action = action
        return view

    def encode(self, move: dict) -> str:
        """Validate against the last trusted snapshot and return one action increment."""
        if self._turn is None or self._sent is not None:
            raise ValueError("No pending client decision.")
        chips_added(self._turn, move, reset_stack=STACK)
        if "amount" in move:
            if type(move["amount"]) is not int:
                raise ValueError("Use whole chips.")
            self._sent = f"b{move['amount']}"
        else:
            self._sent = _CODES[move["action"]]
        return self._sent

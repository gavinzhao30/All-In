# Turn input

A turn input is the information available to the player who must act next. The same JSON object can represent a saved benchmark position or a decision during a live hand. It stops immediately before the player chooses a move.

Open the [sample hand](../examples/turn-input/flop-facing-bet.json) alongside this guide. The player holds **A♠ K♠** on the button and faces a 30-chip bet on **K♦ 7♣ 2♠**. The pot already includes that bet.

## Reconstruct the hand

Both seats start with 1,000 chips. In heads-up play the button posts the small blind and acts first before the flop. The big blind acts first after the flop.

| Event | Chips added | Player stack | Opponent stack | Pot |
| --- | ---: | ---: | ---: | ---: |
| Start | 0 | 1,000 | 1,000 | 0 |
| Player posts the small blind | 5 | 995 | 1,000 | 5 |
| Opponent posts the big blind | 10 | 995 | 990 | 15 |
| Player raises to 30 | 30 − 5 = 25 | 970 | 990 | 40 |
| Opponent calls | 30 − 10 = 20 | 970 | 970 | 60 |
| Flop is dealt | 0 | 970 | 970 | 60 |
| Opponent bets 30 | 30 | 970 | 940 | 90 |

On the flop, both players’ new street commitments start at zero. The opponent’s bet takes their hand total to 60 and their street total to 30. The player has put in 30 for the hand and zero on the flop. All 2,000 chips are accounted for in the two stacks and the pot (970 + 940 + 90).

The player can **fold**, **call** for 30, or **raise** to any whole-chip total from 60 through 970. The [action response guide](action-response.md#valid-decisions) pairs this turn with example replies for all three choices.

- **Call.** Matching the opponent costs 30 − 0 = 30. Calling would leave 940 chips and bring the pot to 120.
- **Minimum raise.** The opening flop bet is 30. A full raise must add at least another 30 to that level, giving a minimum total of 60.
- **Maximum raise.** The player can commit 0 + 970 = 970 on this street. The opponent can match that total with 30 already in and 940 left. Raising to 970 puts the player all-in.

## Field reference

All chip values are whole numbers in the same unit. `player` always means the seat making the decision. The two seat labels stay fixed throughout this snapshot, including past actions.

### Game and seats

| Field | Meaning |
| --- | --- |
| `game.variant`, `game.format` | `heads_up_no_limit_holdem` and `cash` |
| `game.hand_number` | Hand number within this match, starting at 1 |
| `game.small_blind`, `game.big_blind` | Blind amounts configured for the match |
| `position` | `BTN` is the button and small blind. `BB` is the big blind. Each seat has one of these positions. |
| `player.hole_cards` | Exactly two private cards belonging to the acting player |
| `starting_stack` | Chips at the beginning of this hand, before posting blinds |
| `remaining_stack` | Chips still available to the seat at this decision |
| `committed_this_street` | Chips the seat has contributed since this betting round started, including blinds preflop |
| `committed_this_hand` | Chips the seat has contributed across all streets of this hand |

Both seats have the same public fields. Only `player` has `hole_cards`. Each seat’s remaining stack plus its hand commitment equals its starting stack at this decision.

### Table and cards

- `table.street` is `preflop`, `flop`, `turn`, or `river`. The corresponding `table.community_cards` array contains 0, 3, 4, or 5 cards in deal order.
- `table.pot` includes **all chips committed by both seats**, including blinds and outstanding bets. The cost of calling is still in the player’s stack.
- A card is a rank (`2`–`9`, `T`, `J`, `Q`, `K`, `A`) followed by a suit (`c` clubs, `d` diamonds, `h` hearts, `s` spades). For example, `Th` is the ten of hearts. Each visible card may appear only once in the hand.

### Action and match history

`action_history` records the current hand in chronological order. Each event includes `street`, `actor` (`player` or `opponent`), and `action`.

| Action | How to read the event |
| --- | --- |
| `post_small_blind`, `post_big_blind` | The first two events. Each `amount` records the chips posted. |
| `bet`, `raise` | `amount` is the actor’s **total on this street after acting**. Subtract their previous street commitment to find the chips added. |
| `check`, `call` | Omit `amount`. Checking adds zero. Calling closes the gap up to the caller’s remaining stack. |

A fold ends a heads-up hand, so it can be a current choice but cannot precede another decision in the same hand.

`match_history` contains every completed hand in this match, oldest first. On hand 1 it is `[]`. On hand N it contains exactly hands 1 through N − 1. Each completed hand includes the player’s own cards, any opponent cards shown at showdown, the visible board, all actions and the result. A final fold can occur in a completed hand. See the [match history guide](match-history.md) and [hand 3 example](../examples/turn-input/match-hand-3.json).

Keep the opponent’s unrevealed cards, the deck, future actions, and the current hand’s result in the private game record. Keep strategy references, equity calculations, and target actions outside the input so the model makes its own decision.

### Legal actions

The engine supplies `legal_actions` before the model acts. All bounds are inclusive street totals in chips.

| Field | Meaning |
| --- | --- |
| `available` | The choices open to this player from `fold`, `check`, `call`, `bet`, and `raise` |
| `amount_to_match` | Opponent’s street commitment minus the player’s, floored at zero |
| `call_cost` | The smaller of `amount_to_match` and `player.remaining_stack` |
| `call_is_all_in` | True when calling uses every remaining chip, including an exact match |
| `min_raise_amount`, `max_raise_amount` | Lowest and highest legal raise totals. Include both only when `raise` is available. |
| `min_bet_amount`, `max_bet_amount` | Lowest and highest legal opening bets. Include both only when `bet` is available. |
| `all_in_available` | True if a legal call, bet, or raise can commit the player’s entire remaining stack |

For example, if matching a bet requires 80 chips and the player has 50 left, `amount_to_match` is 80 and `call_cost` is 50. Both all-in flags are true. Only fold and call are available, so the raise bounds are absent. If a short all-in is the only legal raise in a different hand, both raise bounds equal that all-in total.

## Validate a saved input

The [schema](../schemas/turn-input.schema.json) uses JSON Schema Draft 2020-12. From the repository root, install the optional validator and start Python. Use your virtual environment’s Python in both commands (`.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS and Linux).

```sh
python -m pip install "jsonschema>=4.18,<5"
python
```

Paste this into the Python prompt. To check another position, change the path assigned to `sample`.

```python
import json
from pathlib import Path
from jsonschema import validate

sample = Path("examples/turn-input/flop-facing-bet.json")
schema = Path("schemas/turn-input.schema.json")
validate(json.loads(sample.read_text()), json.loads(schema.read_text()))
```

Success returns you to the prompt without an error. Use `exit()` to leave Python. The schema checks field names, types, card notation, board length, event shapes, and the presence of sizing bounds. It rejects extra fields such as `opponent.hole_cards`.

Run the [history checker](match-history.md#validate-a-snapshot) to check chronology, visible card uniqueness, action order, the pot and stack balances across hands. The rules engine must still confirm the exact legal sizes and showdown winners.

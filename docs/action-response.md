# Action response

For each [turn input](turn-input.md), the model returns **one JSON object**. Use a lowercase `action`. Include `amount` only for a bet or raise. Keep explanations, probabilities, history and other metadata out of the reply.

## Valid decisions

Each row is an independent choice. Open a turn and its response together to see why the action is legal.

| Turn | Response | Chips added |
| --- | --- | ---: |
| [Facing a 30-chip bet](../examples/turn-input/flop-facing-bet.json) | [`{"action":"fold"}`](../examples/action-response/valid/fold.json) | 0 |
| [Opponent checked](../examples/turn-input/flop-checked-to-player.json) | [`{"action":"check"}`](../examples/action-response/valid/check.json) | 0 |
| [Facing a 30-chip bet](../examples/turn-input/flop-facing-bet.json) | [`{"action":"call"}`](../examples/action-response/valid/call.json) | 30 |
| [Opponent checked](../examples/turn-input/flop-checked-to-player.json) | [`{"action":"bet","amount":37}`](../examples/action-response/valid/bet.json) | 37 |
| [Raised to 40, facing 90](../examples/turn-input/preflop-facing-three-bet.json) | [`{"action":"raise","amount":150}`](../examples/action-response/valid/raise.json) | 110 |
| [All-in raise on the flop](../examples/turn-input/flop-facing-bet.json) | [`{"action":"raise","amount":970}`](../examples/action-response/valid/all-in-raise.json) | 970 |
| [80 to match, only 50 left](../examples/turn-input/preflop-short-call.json) | [`{"action":"call"}`](../examples/action-response/valid/call.json) | 50 |

## How to count chips

For `bet` and `raise`, **`amount` is the player’s total commitment on this street after acting**. Write it in whole chips. Include blinds on the preflop street. Start counting again at zero on each new street.

```text
chips added = amount − player.committed_this_street
```

In the [preflop example](../examples/turn-input/preflop-facing-three-bet.json), both players start with 1,000. The button posts 5 and opens to 40. The big blind posts 10 and reraises to 90. Those totals already include the blinds. The pot is 130. The last full raise increased the wager by 50, so the minimum reraise is 90 + 50 = 140. The button chooses 150.

| Quantity | Calculation | Result |
| --- | --- | ---: |
| Chips the button adds | 150 − 40 | 110 |
| Button’s remaining stack | 960 − 110 | 850 |
| Pot after the raise | 130 + 110 | 240 |
| Big blind’s cost to call | 150 − 90 | 60 |

Sending 110 as `amount` would request a raise **to 110**, which falls below the minimum of 140. The correct response is `{"action":"raise","amount":150}`.

### Calls and all-ins

- **Call.** Send `{"action":"call"}`. The input’s `call_cost` already caps the gap at the remaining stack. `call_is_all_in` is true for both exact and short all-in calls. In the [short call](../examples/turn-input/preflop-short-call.json), the player has posted 10 and faces 90. Calling adds the last 50. The opponent gets 30 unmatched chips back, leaving 120 to contest.
- **Bet or raise all-in.** Use the usual action and set `amount` to `player.committed_this_street + player.remaining_stack` when that total is legal. In the preflop example an all-in raise would be to 1,000, even though only 960 chips remain behind.
- **Short all-in raise.** If the only legal raise uses the entire stack and falls short of a full raise, the supplied minimum and maximum are equal. Use that exact total. There is no separate `all_in` action.

## Why a response can fail

The [response schema](../schemas/action-response.schema.json) checks the object’s fields and values. A second check uses the turn’s [legal actions](turn-input.md#legal-actions). The action must appear in `available`. Bet and raise totals must fall within their respective inclusive bounds. Every whole-chip size within those bounds is available.

All five examples below use the same [flop facing a bet](../examples/turn-input/flop-facing-bet.json). The player may fold, call for 30 or raise to a total from 60 through 970.

| Response | Check that fails | Reason |
| --- | --- | --- |
| [`{"action":"raise"}`](../examples/action-response/invalid/missing-amount.json) | Format | A raise requires a positive integer `amount`. |
| [`{"action":"call","amount":30}`](../examples/action-response/invalid/call-with-amount.json) | Format | The engine supplies the call cost. Omit `amount` even when it matches that cost. |
| [`{"action":"check"}`](../examples/action-response/invalid/unavailable-action.json) | Availability | There are 30 chips to match. Checking is unavailable. |
| [`{"action":"raise","amount":59}`](../examples/action-response/invalid/raise-too-small.json) | Sizing | 59 is one chip below the minimum. |
| [`{"action":"raise","amount":971}`](../examples/action-response/invalid/raise-too-large.json) | Sizing | 971 exceeds the player’s available chips by one. |

## Check a response locally

Run these commands from the repository root with the [virtual environment](../README.md#quick-start) active. The [checker](../scripts/validate_action.py) uses the same optional `jsonschema` package as the turn input guide.

```sh
python -m pip install "jsonschema>=4.18,<5"
python scripts/validate_action.py examples/turn-input/preflop-facing-three-bet.json examples/action-response/valid/raise.json
```

Expected output is `Valid raise. Chips added: 110.` Try the rejection below. It should exit with an error showing the legal range of 60 through 970.

```sh
python scripts/validate_action.py examples/turn-input/flop-facing-bet.json examples/action-response/invalid/raise-too-small.json
```

The checker reads both files without changing the hand. It rejects duplicate fields, extra text and numbers written with decimal points or exponents. It relies on the supplied legal bounds. Replaying the hand and deriving those bounds are the simulator’s responsibility.

Run the [tests](../tests/test_action_response.py) with `python -m unittest discover -s tests -v`.

## Check the full interface

The [integration tests](../tests/test_model_interface.py) pair saved turns with saved replies. Run them from the repository root.

```sh
python -m unittest tests.test_model_interface -v
python scripts/validate_action.py examples/turn-input/match-hand-3.json examples/action-response/valid/raise.json
```

| Turn and reply | Chips added | Pot | Player stack | Opponent stack |
| --- | ---: | ---: | ---: | ---: |
| [Hand 1, flop](../examples/turn-input/flop-facing-bet.json) · [Call](../examples/action-response/valid/call.json) | 30 | 120 | 940 | 940 |
| [Hand 3, preflop](../examples/turn-input/match-hand-3.json) · [Raise to 150](../examples/action-response/valid/raise.json) | 110 | 240 | 940 | 820 |

These are the balances immediately after the decision. Each row accounts for all 2,000 chips. In hand 1, both players checked the remaining streets. Awarding the 120-chip pot to the player gives the 1,060 and 940 recorded in [match history](match-history.md#follow-a-match).

Hand 3 starts with the stacks left after hand 2. The player has already committed 40, so raising to 150 adds 110. The checker rejects this same reply if an earlier hand is missing from the input.

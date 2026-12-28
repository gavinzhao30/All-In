# Match history

The model gets **every completed hand in this match**, oldest first, plus the current hand up to the instant it must act. The history contains raw observations and settlements. The model must infer tendencies from the hands itself.

## Follow a match

Open the three snapshots in order. Throughout the match, `player` means the same decision maker and `opponent` means the other person. Their positions alternate.

| Snapshot | What the player sees | Completed hands |
| --- | --- | --- |
| [Hand 1, first decision](../examples/turn-input/match-start.json) | Both seats started with 1,000 chips. After the 5 and 10 blinds the pot is 15. | `[]` |
| [Hand 1, flop](../examples/turn-input/flop-facing-bet.json) | The player holds A♠ K♠ on K♦ 7♣ 2♠. The opponent has bet 30. The pot is 90. | `[]` |
| [Hand 3, preflop](../examples/turn-input/match-hand-3.json) | The player holds Q♥ J♥ and has raised to 40. The opponent has reraised to 90. The pot is 130. | Hands 1 and 2, in full |

**Hand 1 ended at showdown.** The player called the flop bet. Both seats checked the turn and river. The opponent showed K♣ Q♣. The player won the 120-chip pot with the better kicker. Both had contributed 60, so the stacks became 1,060 and 940. The earlier flop snapshot contains none of the later actions, cards or result.

**Hand 2 ended in a fold.** The opponent had the button, opened to 30 and folded to a reraise to 90. The player received 60 uncalled chips back and won the 60-chip contested pot. The net gain was 30. No board was dealt and the opponent's cards stayed hidden. Hand 3 starts with 1,090 and 910.

## Read a completed hand

| Field | Meaning |
| --- | --- |
| `hand_number` | Starts at 1. On hand N, `match_history` contains exactly hands 1 through N − 1. |
| `player`, `opponent` | Each seat's position, starting stack before blinds and ending stack after settlement. The blinds in `game` apply to the entire match. |
| `player.hole_cards` | The player's own two cards, including hands the player folded. |
| `opponent.revealed_hole_cards` | Include only when actually shown at showdown. Omit on folds and when the opponent mucks without showing. |
| `community_cards` | Only the board dealt before the hand ended, in order. A preflop fold leaves an empty array. |
| `action_history` | Both blind posts and every action in order, including the final fold when applicable. Bet and raise amounts are [street totals](action-response.md#how-to-count-chips). |
| `result.winner` | `player`, `opponent` or `split`. |
| `result.final_pot` | Chips contested after returning uncalled chips and before payout. The current turn's `table.pot` includes outstanding wagers. |
| `result.player_net` | This hand's signed chip change for the player, equal to ending stack minus starting stack. |
| `result.showdown` | Whether the hand reached showdown. A showdown alone does not establish that both hands were shown. |

The current hand's events live in the top-level `action_history`. Only after the hand ends can it appear in a later decision's `match_history`. A new match always starts at hand 1 with empty history, even against the same opponent.

## Keep the replay separate

Use [`build_turn(decision, replay)`](../scripts/validate_history.py) when constructing a snapshot. Supply the acting player's current view **without** `match_history` and a separate ordered record for this match. Each record has a `visible` entry for that player. Keep private material such as the deck, unrevealed cards and simulator state outside that entry.

The builder copies the current decision and only the earlier `visible` entries. Later changes to the replay cannot change the saved turn. For a hand review, use the original decision snapshot. A finished replay may already contain later events.

The source of the replay must record actual disclosures. A validator can reject a folded opponent's cards or a private field, but cannot prove from a JSON file alone that a claimed showdown disclosure happened. The simulator will supply the disclosure events and handle full replay.

**No opponent statistics or summaries.** The input excludes precomputed rates, player profiles, solver advice and probability estimates. The history has no sliding window. If a future model cannot fit the full input and response allowance, the runner must report the limit before requesting a decision. It must never silently remove or summarize hands.

## Validate a snapshot

From the repository root, use the [Python environment](../README.md#quick-start) with the optional validator installed.

```sh
python -m pip install "jsonschema>=4.18,<5"
python scripts/validate_history.py examples/turn-input/match-start.json
python scripts/validate_history.py examples/turn-input/match-hand-3.json
python -m unittest tests.test_match_history -v
```

The examples should report zero and two completed hands. The [schema](../schemas/turn-input.schema.json) checks allowed fields and card visibility. The checker also traces action order, street transitions, chip movements, payouts, button rotation and stack continuity. It assumes heads-up play with fixed blinds and no rake or rebuys. Determining the winning hand and computing legal sizing bounds remain the rules engine's job.

The [response checker](action-response.md#check-a-response-locally) runs the same validation before checking a proposed action.

For [Slumbot sessions](slumbot-protocol.md), the runner supplies `reset_stack=20000` to the shared decision client and validators. This requires both seats to start every hand at 20,000 chips and accepts the seat assigned by the server. Prior hands retain their actual ending stacks, including a zero after a bust. The session starts over after 100 completed hands.

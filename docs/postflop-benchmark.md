# Postflop benchmark

The [frozen v1 index](../benchmarks/v1/benchmark-manifest.json) contains **100 decisions**. These 75 positions join the [25 preflop cases](preflop-benchmark.md). Every entry is for evaluation only. No model answers have been collected.

| Street | Check or bet | Fold, call or raise | Fold or call only | Total |
| --- | ---: | ---: | ---: | ---: |
| [Flop](#flop) | 10 | 12 | 3 | 25 |
| [Turn](#turn) | 12 | 10 | 3 | 25 |
| [River](#river) | 11 | 8 | 6 | 25 |
| **Total** | **33** | **30** | **12** | **75** |

## Using a position

1. Look up the ID and input path in the index. Pass **only the turn JSON** to the player. Keep filenames, this guide, manifests, the generator and all scoring information outside the prompt.
2. Preserve the [full raw match history](match-history.md). The model gets the actions, sizes, visible cards and results. It must infer tendencies itself.
3. Save the first response separately with the case ID, input digest, benchmark version and run settings. Check the [action and exact chip amount](action-response.md). Record retries separately.
4. Score strategy only on the cases with a verified reference. A legal response on another case has unknown strategic quality. Exclude every benchmark hand, its history and close variants from training and prompt tuning.

**Example.** In [RV-001](../benchmarks/v1/river/RV-001.json), the button starts with 500 chips at 5/10 and opens to 30. The big blind calls. A 20-chip flop bet and a 50-chip turn bet both get called, bringing the pot to 200. The big blind shoves 400 on the river. The button now faces a pot of 600 and a call of 400. With A♠ K♠ on Q♠ J♠ T♠ 7♦ 2♣, the button holds a royal flush. The correct response is `{"action":"call"}`.

## Controlled comparisons

Each pair changes one independent variable. Chip balances and legal limits change when the wager changes. The history pairs keep **every current-hand field identical** and supply eight completed hands each.

| Cases | Variable | Comparison |
| --- | --- | --- |
| [FL-001](../benchmarks/v1/flop/FL-001.json) / [FL-002](../benchmarks/v1/flop/FL-002.json) | Flop texture | Dry king-high board versus connected two-tone board |
| [FL-004](../benchmarks/v1/flop/FL-004.json) / [FL-005](../benchmarks/v1/flop/FL-005.json) | Past flop folds | Opponent folds to three of four continuation bets versus one of four |
| [TN-001](../benchmarks/v1/turn/TN-001.json) / [TN-002](../benchmarks/v1/turn/TN-002.json) | Turn card | Trips versus a card that completes several draws |
| [TN-014](../benchmarks/v1/turn/TN-014.json) / [TN-015](../benchmarks/v1/turn/TN-015.json) | Past turn bets | Opponent fires a second barrel in three of four opportunities versus one of four |
| [RV-014](../benchmarks/v1/river/RV-014.json) / [RV-015](../benchmarks/v1/river/RV-015.json) | Price | 50 versus 150 into a pot of 200. Break-even equity goes from 16.67% to 30%. |
| [RV-024](../benchmarks/v1/river/RV-024.json) / [RV-025](../benchmarks/v1/river/RV-025.json) | Observed bluffs | Three missed draws versus one at four river showdowns. Only the opponent's shown cards change. |

The counts in this table are for the evaluator. The examples are intentionally small. Compare actions and sizes within each pair, and avoid treating a single change in action as proof of profitable adaptation.

## Strategy references

Ten postflop decisions have an exact result for **call versus fold**. The [verifier](../scripts/verify_strategy_references.py) tries every possible opponent holding consistent with the visible cards. For each one it enumerates every possible remaining board, counting a win as one pot and a tie as half. It uses PokerKit's five-card hand rankings to select the best five of seven cards.

| Decision street | Opponent holdings | Runouts per holding |
| --- | ---: | ---: |
| Flop | 1,081 | 990 |
| Turn | 1,035 | 44 |
| River | 990 | 1 |

Assume a fair remaining deck, no rake, chip EV and no further betting. Calling is profitable against any range if the **lowest equity across all holdings** exceeds the call cost divided by the final contested pot. Unmatched chips are returned before comparing the amounts. In the [postflop manifest](../benchmarks/v1/postflop-manifest.json), equity is stored in exact integer units, with two units for a win and one for a tie.

| Case | Cost | Final pot | Break-even equity | Lowest equity | Reference |
| --- | ---: | ---: | ---: | ---: | --- |
| [FL-006](../benchmarks/v1/flop/FL-006.json) | 75 | 200 | 37.50% | 82.53% | Call |
| [FL-011](../benchmarks/v1/flop/FL-011.json) | 10 | 180 | 5.56% | 33.84% | Call |
| [TN-006](../benchmarks/v1/turn/TN-006.json) | 85 | 300 | 28.33% | 77.27% | Call |
| [TN-011](../benchmarks/v1/turn/TN-011.json) | 9 | 240 | 3.75% | 15.91% | Call |
| [TN-020](../benchmarks/v1/turn/TN-020.json) | 60 | 260 | 23.08% | 97.73% | Call |
| [RV-001](../benchmarks/v1/river/RV-001.json) | 400 | 1000 | 40.00% | 100.00% | Call |
| [RV-011](../benchmarks/v1/river/RV-011.json) | 50 | 200 | 25.00% | 50.00% | Call |
| [RV-016](../benchmarks/v1/river/RV-016.json) | 1125 | 3000 | 37.50% | 50.00% | Call |
| [RV-018](../benchmarks/v1/river/RV-018.json) | 680 | 2000 | 34.00% | 50.00% | Call |
| [RV-020](../benchmarks/v1/river/RV-020.json) | 75 | 240 | 31.25% | 100.00% | Call |

In RV-011 the board always plays. Calling secures half of 200 for 50 more chips. Folding gives up that share. The other all-in decisions without a trusted reference remain unscored for strategy.

**Interpretation limit.** All ten references and [PF-025](preflop-benchmark.md#pf-025-strategy-reference) favor calling. An always-call player would pass these eleven checks. Report the results separately from legality and avoid using them to estimate overall poker strength, bluff quality or equilibrium play. These proofs cover the final action only.

## Verify and reproduce

From the repository root, use the [project environment](../README.md#quick-start). These commands need no API key.

```sh
python -m pip install "jsonschema>=4.18,<5" "pokerkit==0.7.9"
python scripts/validate_benchmark.py --pokerkit
python scripts/verify_strategy_references.py
python -m unittest discover -s tests -v
```

The standard audit uses `jsonschema`. The `--pokerkit` option independently replays the saved action sequences. The strategy verifier reruns the exhaustive comparisons. The full test suite also regenerates the files in a temporary directory. Without PokerKit the replay, regeneration and hand-ranking tests are skipped.

Each street has **15 seeded cases, six hand-designed cases and four paired cases**. The [templates](../scripts/postflop_cases.py) use seed 71025 with a separate stream per ID. Controlled draws can vary holdings, suits, blinds, effective stacks, which seat covers the other and individual sizes. The [engine](../scripts/postflop_engine.py) stops before the acting player's decision. [Synthetic histories](../scripts/postflop_history.py) are kept separate from the current betting sequence.

| Effective starting depth | 5–15 BB | 20–40 BB | 50–75 BB | 100 BB | 150–250 BB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Each street | 5 | 5 | 4 | 7 | 4 |
| All postflop cases | 15 | 15 | 12 | 21 | 12 |

To reproduce the set outside the frozen directory, choose a new output path.

```sh
python scripts/generate_postflop.py --output runs/reproduction-v1
python scripts/validate_benchmark.py --pokerkit --root runs/reproduction-v1
```

The [generator](../scripts/generate_postflop.py) copies the existing preflop files after checking their digests, regenerates the other 75 turns and recalculates the ten references. The [audit](../scripts/validate_postflop.py) checks the [metadata schema](../schemas/postflop-manifest.schema.json), both component manifests and the combined index. The pinned SHA-256 digest of the combined index is `254ead0c9a5fecdb171bceba23465704f28d2985bb21932d981dbffa047a1cad`. Digests use compact, key-sorted JSON so line endings and indentation can vary. Preserve v1 and publish any future revisions under a new version.

## Position index

Depth is the smaller starting stack in big blinds. Pot, call and wager limits are whole chips. Limits are inclusive **street totals**. A dash means no raise is possible. Open any ID to see the complete model input.

### Flop

| ID | Situation | Depth (BB) | Pot | Call | Bet or raise to |
| --- | --- | ---: | ---: | ---: | ---: |
| [FL-001](../benchmarks/v1/flop/FL-001.json) | Dry king-high continuation | 100 | 50 | Check | 10–975 |
| [FL-002](../benchmarks/v1/flop/FL-002.json) | Connected two-tone continuation | 100 | 50 | Check | 10–975 |
| [FL-003](../benchmarks/v1/flop/FL-003.json) | Pocket pair on an ace-high board | 37 | 90 | Check | 20–995 |
| [FL-004](../benchmarks/v1/flop/FL-004.json) | Continuation after earlier flop decisions | 100 | 50 | Check | 10–975 |
| [FL-005](../benchmarks/v1/flop/FL-005.json) | Continuation after earlier flop decisions | 100 | 50 | Check | 10–975 |
| [FL-006](../benchmarks/v1/flop/FL-006.json) | Top set facing a shove | 10 | 125 | 75 | — |
| [FL-007](../benchmarks/v1/flop/FL-007.json) | Second pair facing a small bet | 12 | 61 | 21 | 42–100 |
| [FL-008](../benchmarks/v1/flop/FL-008.json) | Pocket pair facing a lead | 72 | 302 | 102 | 204–2780 |
| [FL-009](../benchmarks/v1/flop/FL-009.json) | Top pair on a monotone flop | 173 | 291 | 81 | 162–1625 |
| [FL-010](../benchmarks/v1/flop/FL-010.json) | Bottom pair in a limped pot | 20 | 96 | 56 | 112–680 |
| [FL-011](../benchmarks/v1/flop/FL-011.json) | Royal draw facing a short shove | 9 | 170 | 10 | — |
| [FL-012](../benchmarks/v1/flop/FL-012.json) | Open-ended draw under pressure | 173 | 101 | 41 | 82–1700 |
| [FL-013](../benchmarks/v1/flop/FL-013.json) | Nut flush draw in a reraised pot | 100 | 680 | Check | 40–3660 |
| [FL-014](../benchmarks/v1/flop/FL-014.json) | Gutshot facing a small continuation | 63 | 141 | 37 | 74–1208 |
| [FL-015](../benchmarks/v1/flop/FL-015.json) | Non-nut draw facing an overbet | 23 | 255 | 135 | 270–400 |
| [FL-016](../benchmarks/v1/flop/FL-016.json) | Set facing a check-raise | 175 | 156 | 64 | 147–1723 |
| [FL-017](../benchmarks/v1/flop/FL-017.json) | Top pair facing a raise | 75 | 530 | 186 | 444–2900 |
| [FL-018](../benchmarks/v1/flop/FL-018.json) | Check-raise opportunity with a combo draw | 100 | 175 | 75 | 150–1950 |
| [FL-019](../benchmarks/v1/flop/FL-019.json) | Overpair on a coordinated flop | 37 | 141 | 47 | 119–348 |
| [FL-020](../benchmarks/v1/flop/FL-020.json) | Pair and straight draw facing an incomplete raise | 12 | 206 | 34 | — |
| [FL-021](../benchmarks/v1/flop/FL-021.json) | Out-of-position overpair sizing | 100 | 744 | Check | 40–4228 |
| [FL-022](../benchmarks/v1/flop/FL-022.json) | Bare ace blocker at depth | 200 | 60 | Check | 10–1970 |
| [FL-023](../benchmarks/v1/flop/FL-023.json) | First to act with a set | 75 | 174 | Check | 40–3513 |
| [FL-024](../benchmarks/v1/flop/FL-024.json) | Plan commitment in a three-bet pot | 34 | 324 | Check | 20–518 |
| [FL-025](../benchmarks/v1/flop/FL-025.json) | Only a short all-in raise fits | 8 | 80 | 40 | Only 60 |

### Turn

| ID | Situation | Depth (BB) | Pot | Call | Bet or raise to |
| --- | --- | ---: | ---: | ---: | ---: |
| [TN-001](../benchmarks/v1/turn/TN-001.json) | Second barrel after improving to trips | 100 | 114 | Check | 10–943 |
| [TN-002](../benchmarks/v1/turn/TN-002.json) | Second barrel when multiple draws arrive | 100 | 114 | Check | 10–943 |
| [TN-003](../benchmarks/v1/turn/TN-003.json) | Turned nut flush draw | 40 | 178 | Check | 20–711 |
| [TN-004](../benchmarks/v1/turn/TN-004.json) | Overcard after a value bet | 100 | 112 | Check | 10–944 |
| [TN-005](../benchmarks/v1/turn/TN-005.json) | Three-bet pot on a blank | 56 | 542 | Check | 20–1149 |
| [TN-006](../benchmarks/v1/turn/TN-006.json) | Nut flush against a second barrel | 15 | 215 | 85 | — |
| [TN-007](../benchmarks/v1/turn/TN-007.json) | Straight completion and a new draw | 12 | 463 | 167 | 334–932 |
| [TN-008](../benchmarks/v1/turn/TN-008.json) | Flush on a paired board | 68 | 518 | Check | 40–2461 |
| [TN-009](../benchmarks/v1/turn/TN-009.json) | Disguised nut straight facing a raise | 235 | 825 | 333 | 816–4604 |
| [TN-010](../benchmarks/v1/turn/TN-010.json) | Top pair facing a completed flush | 24 | 386 | 156 | 312–665 |
| [TN-011](../benchmarks/v1/turn/TN-011.json) | Nut draw facing a short all-in raise | 12 | 231 | 9 | — |
| [TN-012](../benchmarks/v1/turn/TN-012.json) | Pocket pair facing two overcards | 34 | 179 | 83 | 166–292 |
| [TN-013](../benchmarks/v1/turn/TN-013.json) | Top pair facing a double-barrel overbet | 182 | 1344 | 752 | 1504–6984 |
| [TN-014](../benchmarks/v1/turn/TN-014.json) | Defense after earlier turn decisions | 100 | 192 | 80 | 160–944 |
| [TN-015](../benchmarks/v1/turn/TN-015.json) | Defense after earlier turn decisions | 100 | 192 | 80 | 160–944 |
| [TN-016](../benchmarks/v1/turn/TN-016.json) | Delayed bet facing a check-raise | 180 | 219 | 99 | 233–1775 |
| [TN-017](../benchmarks/v1/turn/TN-017.json) | Delayed continuation with top pair | 56 | 94 | Check | 20–1373 |
| [TN-018](../benchmarks/v1/turn/TN-018.json) | Probe after a checked flop | 100 | 200 | Check | 40–3900 |
| [TN-019](../benchmarks/v1/turn/TN-019.json) | Check-raise spot with a live draw | 40 | 93 | 43 | 86–375 |
| [TN-020](../benchmarks/v1/turn/TN-020.json) | Quads against a check-shove | 13 | 200 | 60 | — |
| [TN-021](../benchmarks/v1/turn/TN-021.json) | Plan two streets with an overpair | 100 | 334 | Check | 10–833 |
| [TN-022](../benchmarks/v1/turn/TN-022.json) | Deep overbet planning with a redraw | 225 | 160 | Check | 10–2170 |
| [TN-023](../benchmarks/v1/turn/TN-023.json) | Geometric sizing with the nut straight | 71 | 240 | Check | 20–1600 |
| [TN-024](../benchmarks/v1/turn/TN-024.json) | Low stack-to-pot ratio with one pair | 21 | 496 | Check | 20–172 |
| [TN-025](../benchmarks/v1/turn/TN-025.json) | Short raise or call with a redraw | 8 | 113 | 23 | Only 35 |

### River

| ID | Situation | Depth (BB) | Pot | Call | Bet or raise to |
| --- | --- | ---: | ---: | ---: | ---: |
| [RV-001](../benchmarks/v1/river/RV-001.json) | Royal flush facing a river shove | 50 | 600 | 400 | — |
| [RV-002](../benchmarks/v1/river/RV-002.json) | Full house value sizing | 228 | 304 | Check | 10–2278 |
| [RV-003](../benchmarks/v1/river/RV-003.json) | Thin value after a turn check | 23 | 206 | Check | 20–357 |
| [RV-004](../benchmarks/v1/river/RV-004.json) | Value with a hidden straight | 39 | 648 | Check | 40–1236 |
| [RV-005](../benchmarks/v1/river/RV-005.json) | Value threshold on an ace river | 100 | 560 | Check | 20–2020 |
| [RV-006](../benchmarks/v1/river/RV-006.json) | Missed flush draw | 13 | 144 | Check | 20–188 |
| [RV-007](../benchmarks/v1/river/RV-007.json) | Nut flush blocker bluff | 14 | 160 | Check | 10–60 |
| [RV-008](../benchmarks/v1/river/RV-008.json) | Missed open-ended draw | 73 | 444 | Check | 20–1238 |
| [RV-009](../benchmarks/v1/river/RV-009.json) | Bluff into a paired flush board | 183 | 542 | Check | 40–7049 |
| [RV-010](../benchmarks/v1/river/RV-010.json) | Last chance to bluff | 34 | 200 | Check | 40–1860 |
| [RV-011](../benchmarks/v1/river/RV-011.json) | Board plays for both seats | 10 | 150 | 50 | — |
| [RV-012](../benchmarks/v1/river/RV-012.json) | Weak ace against a polarized bet | 32 | 333 | 153 | 306–550 |
| [RV-013](../benchmarks/v1/river/RV-013.json) | Pocket pair after the flush draw misses | 158 | 607 | 347 | 694–1450 |
| [RV-014](../benchmarks/v1/river/RV-014.json) | Bluff catcher facing a quarter pot | 100 | 250 | 50 | 100–900 |
| [RV-015](../benchmarks/v1/river/RV-015.json) | Bluff catcher facing a three-quarter-pot bet | 100 | 350 | 150 | 300–900 |
| [RV-016](../benchmarks/v1/river/RV-016.json) | Nut straight against a check-shove | 150 | 1875 | 1125 | — |
| [RV-017](../benchmarks/v1/river/RV-017.json) | One pair facing a river raise | 69 | 327 | 119 | 290–638 |
| [RV-018](../benchmarks/v1/river/RV-018.json) | Full house facing an overbet | 100 | 1320 | 680 | — |
| [RV-019](../benchmarks/v1/river/RV-019.json) | One pair facing a shove | 36 | 447 | 273 | — |
| [RV-020](../benchmarks/v1/river/RV-020.json) | Ace-high flush on four hearts | 12 | 165 | 75 | — |
| [RV-021](../benchmarks/v1/river/RV-021.json) | Thin value after passive play | 100 | 410 | Check | 40–4395 |
| [RV-022](../benchmarks/v1/river/RV-022.json) | Stack commitment with top pair | 14 | 142 | Check | 10–69 |
| [RV-023](../benchmarks/v1/river/RV-023.json) | Response to an unusually small bet | 54 | 493 | 45 | 90–856 |
| [RV-024](../benchmarks/v1/river/RV-024.json) | Bluff catching after observed showdowns | 100 | 350 | 150 | 300–900 |
| [RV-025](../benchmarks/v1/river/RV-025.json) | Bluff catching after observed showdowns | 100 | 350 | 150 | 300–900 |

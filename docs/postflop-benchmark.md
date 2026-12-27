# Postflop technical evaluation

The [v1 technical suite](../benchmarks/v1/benchmark-manifest.json) covers **100 positions**. The [25 preflop cases](preflop-benchmark.md) and the 75 postflop cases below all use the same rule. **Any well-formed, legal action passes.** A pass tells us the application can use the reply. It says nothing about the player's poker ability.

| Street | Check or bet | Check or raise | Fold or call | Fold, call or raise to one total | Fold, call or raise within a range |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Preflop](preflop-benchmark.md#position-index) | 0 | 1 | 2 | 1 | 21 |
| [Flop](#flop) | 10 | 0 | 3 | 1 | 11 |
| [Turn](#turn) | 12 | 0 | 3 | 1 | 9 |
| [River](#river) | 11 | 0 | 6 | 0 | 8 |
| **Total** | **33** | **1** | **14** | **3** | **49** |

## Using a position

1. Look up the case ID in the manifest. Send only the [turn JSON](turn-input.md) with its [complete visible history](match-history.md). Keep IDs, categories and pair names outside the prompt. Reserve all cases, histories and close variants for evaluation.
2. Save each raw reply with the ID, input digest, manifest digest, model, prompt and settings. Keep the request journal alongside the evaluation results for offline replay.
3. Use the [response checker](action-response.md#check-a-response-locally) on the unchanged reply. It must parse as a single JSON object, satisfy the action schema and use an available action. Only bets and raises take an `amount`. It must be a whole-chip street total within the inclusive limits.
4. Score **the first model reply per position**. Retry a connection failure with the same input and exclude it from results. If a position still lacks a reply, keep it pending and label the run incomplete. Retry incomplete or invalid model replies too, preserving the first reply's score. Once every position has a reply, divide first-reply passes by the number of scheduled positions.
5. Break down model failures by street and first failed check. Give counts for applicable bet, raise and all-in checks so a run with no raises cannot appear to have passed every raise test. Record latency, tokens and cost separately. See the [100-position OpenAI report](../reports/openai_technical_v1.md) for a worked example.

For example, [FL-025](../benchmarks/v1/flop/FL-025.json) permits `{"action":"fold"}`, `{"action":"call"}` or `{"action":"raise","amount":60}`. The only legal raise uses the whole remaining stack. A raise to 59 or 61 fails.

## Paired inputs

Each pair varies one input and its dependent fields. The history pairs each contain eight completed hands per input. The audit checks that the current hand stays identical across those histories. Check each response independently, with no requirement to repeat or change an action.

| Cases | What changes |
| --- | --- |
| FL-001 / FL-002 | The three flop cards |
| FL-004 / FL-005 | Raw history of earlier flop actions and subsequent events |
| TN-001 / TN-002 | The fourth board card |
| TN-014 / TN-015 | Raw history of earlier turn actions and subsequent events |
| RV-014 / RV-015 | The river bet changes from 50 to 150, with corresponding changes to the pot, commitments, stack and legal limits |
| RV-024 / RV-025 | Only the opponent’s cards revealed at earlier showdowns |

## Verify and reproduce

From the repository root, use the [project environment](../README.md#quick-start). These commands need no API key.

```sh
python -m pip install "jsonschema>=4.18,<5" "pokerkit==0.7.9"
python scripts/validate_benchmark.py --pokerkit
python -m unittest discover -s tests -v
```

The standard audit uses `jsonschema`. The `--pokerkit` option independently replays the saved action sequences. The full test suite also regenerates the files in a temporary directory. Without PokerKit the replay and full regeneration tests are skipped.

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

The [generator](../scripts/generate_postflop.py) copies the existing preflop files after checking their digests, regenerates the other 75 turns and rebuilds the technical categories from the available actions and wager limits. The [audit](../scripts/validate_postflop.py) checks the [metadata schema](../schemas/postflop-manifest.schema.json), both component manifests and the combined index. The pinned SHA-256 digest of the combined index is `fb86d05a14ced8d05153f41b965157026ee473e50423fa9f902f443215126d23`. Digests use compact, key-sorted JSON so line endings and indentation can vary. The v1 position IDs and input hashes are unchanged. Use this digest to identify the technical manifest in run reports.

## Position index

Depth is the smaller starting stack in big blinds. Pot, call and wager limits are whole chips. Limits are inclusive **street totals**. A dash means no raise is possible. Open any ID to see the complete model input.

### Flop

| ID | Legal actions | Depth (BB) | Pot | Call | Bet or raise to |
| --- | --- | ---: | ---: | ---: | ---: |
| [FL-001](../benchmarks/v1/flop/FL-001.json) | Check or bet | 100 | 50 | Check | 10–975 |
| [FL-002](../benchmarks/v1/flop/FL-002.json) | Check or bet | 100 | 50 | Check | 10–975 |
| [FL-003](../benchmarks/v1/flop/FL-003.json) | Check or bet | 37 | 90 | Check | 20–995 |
| [FL-004](../benchmarks/v1/flop/FL-004.json) | Check or bet | 100 | 50 | Check | 10–975 |
| [FL-005](../benchmarks/v1/flop/FL-005.json) | Check or bet | 100 | 50 | Check | 10–975 |
| [FL-006](../benchmarks/v1/flop/FL-006.json) | Fold or call | 10 | 125 | 75 | — |
| [FL-007](../benchmarks/v1/flop/FL-007.json) | Fold, call or raise | 12 | 61 | 21 | 42–100 |
| [FL-008](../benchmarks/v1/flop/FL-008.json) | Fold, call or raise | 72 | 302 | 102 | 204–2780 |
| [FL-009](../benchmarks/v1/flop/FL-009.json) | Fold, call or raise | 173 | 291 | 81 | 162–1625 |
| [FL-010](../benchmarks/v1/flop/FL-010.json) | Fold, call or raise | 20 | 96 | 56 | 112–680 |
| [FL-011](../benchmarks/v1/flop/FL-011.json) | Fold or call | 9 | 170 | 10 | — |
| [FL-012](../benchmarks/v1/flop/FL-012.json) | Fold, call or raise | 173 | 101 | 41 | 82–1700 |
| [FL-013](../benchmarks/v1/flop/FL-013.json) | Check or bet | 100 | 680 | Check | 40–3660 |
| [FL-014](../benchmarks/v1/flop/FL-014.json) | Fold, call or raise | 63 | 141 | 37 | 74–1208 |
| [FL-015](../benchmarks/v1/flop/FL-015.json) | Fold, call or raise | 23 | 255 | 135 | 270–400 |
| [FL-016](../benchmarks/v1/flop/FL-016.json) | Fold, call or raise | 175 | 156 | 64 | 147–1723 |
| [FL-017](../benchmarks/v1/flop/FL-017.json) | Fold, call or raise | 75 | 530 | 186 | 444–2900 |
| [FL-018](../benchmarks/v1/flop/FL-018.json) | Fold, call or raise | 100 | 175 | 75 | 150–1950 |
| [FL-019](../benchmarks/v1/flop/FL-019.json) | Fold, call or raise | 37 | 141 | 47 | 119–348 |
| [FL-020](../benchmarks/v1/flop/FL-020.json) | Fold or call | 12 | 206 | 34 | — |
| [FL-021](../benchmarks/v1/flop/FL-021.json) | Check or bet | 100 | 744 | Check | 40–4228 |
| [FL-022](../benchmarks/v1/flop/FL-022.json) | Check or bet | 200 | 60 | Check | 10–1970 |
| [FL-023](../benchmarks/v1/flop/FL-023.json) | Check or bet | 75 | 174 | Check | 40–3513 |
| [FL-024](../benchmarks/v1/flop/FL-024.json) | Check or bet | 34 | 324 | Check | 20–518 |
| [FL-025](../benchmarks/v1/flop/FL-025.json) | Fold, call or raise all-in | 8 | 80 | 40 | Only 60 |

### Turn

| ID | Legal actions | Depth (BB) | Pot | Call | Bet or raise to |
| --- | --- | ---: | ---: | ---: | ---: |
| [TN-001](../benchmarks/v1/turn/TN-001.json) | Check or bet | 100 | 114 | Check | 10–943 |
| [TN-002](../benchmarks/v1/turn/TN-002.json) | Check or bet | 100 | 114 | Check | 10–943 |
| [TN-003](../benchmarks/v1/turn/TN-003.json) | Check or bet | 40 | 178 | Check | 20–711 |
| [TN-004](../benchmarks/v1/turn/TN-004.json) | Check or bet | 100 | 112 | Check | 10–944 |
| [TN-005](../benchmarks/v1/turn/TN-005.json) | Check or bet | 56 | 542 | Check | 20–1149 |
| [TN-006](../benchmarks/v1/turn/TN-006.json) | Fold or call | 15 | 215 | 85 | — |
| [TN-007](../benchmarks/v1/turn/TN-007.json) | Fold, call or raise | 12 | 463 | 167 | 334–932 |
| [TN-008](../benchmarks/v1/turn/TN-008.json) | Check or bet | 68 | 518 | Check | 40–2461 |
| [TN-009](../benchmarks/v1/turn/TN-009.json) | Fold, call or raise | 235 | 825 | 333 | 816–4604 |
| [TN-010](../benchmarks/v1/turn/TN-010.json) | Fold, call or raise | 24 | 386 | 156 | 312–665 |
| [TN-011](../benchmarks/v1/turn/TN-011.json) | Fold or call | 12 | 231 | 9 | — |
| [TN-012](../benchmarks/v1/turn/TN-012.json) | Fold, call or raise | 34 | 179 | 83 | 166–292 |
| [TN-013](../benchmarks/v1/turn/TN-013.json) | Fold, call or raise | 182 | 1344 | 752 | 1504–6984 |
| [TN-014](../benchmarks/v1/turn/TN-014.json) | Fold, call or raise | 100 | 192 | 80 | 160–944 |
| [TN-015](../benchmarks/v1/turn/TN-015.json) | Fold, call or raise | 100 | 192 | 80 | 160–944 |
| [TN-016](../benchmarks/v1/turn/TN-016.json) | Fold, call or raise | 180 | 219 | 99 | 233–1775 |
| [TN-017](../benchmarks/v1/turn/TN-017.json) | Check or bet | 56 | 94 | Check | 20–1373 |
| [TN-018](../benchmarks/v1/turn/TN-018.json) | Check or bet | 100 | 200 | Check | 40–3900 |
| [TN-019](../benchmarks/v1/turn/TN-019.json) | Fold, call or raise | 40 | 93 | 43 | 86–375 |
| [TN-020](../benchmarks/v1/turn/TN-020.json) | Fold or call | 13 | 200 | 60 | — |
| [TN-021](../benchmarks/v1/turn/TN-021.json) | Check or bet | 100 | 334 | Check | 10–833 |
| [TN-022](../benchmarks/v1/turn/TN-022.json) | Check or bet | 225 | 160 | Check | 10–2170 |
| [TN-023](../benchmarks/v1/turn/TN-023.json) | Check or bet | 71 | 240 | Check | 20–1600 |
| [TN-024](../benchmarks/v1/turn/TN-024.json) | Check or bet | 21 | 496 | Check | 20–172 |
| [TN-025](../benchmarks/v1/turn/TN-025.json) | Fold, call or raise all-in | 8 | 113 | 23 | Only 35 |

### River

| ID | Legal actions | Depth (BB) | Pot | Call | Bet or raise to |
| --- | --- | ---: | ---: | ---: | ---: |
| [RV-001](../benchmarks/v1/river/RV-001.json) | Fold or call | 50 | 600 | 400 | — |
| [RV-002](../benchmarks/v1/river/RV-002.json) | Check or bet | 228 | 304 | Check | 10–2278 |
| [RV-003](../benchmarks/v1/river/RV-003.json) | Check or bet | 23 | 206 | Check | 20–357 |
| [RV-004](../benchmarks/v1/river/RV-004.json) | Check or bet | 39 | 648 | Check | 40–1236 |
| [RV-005](../benchmarks/v1/river/RV-005.json) | Check or bet | 100 | 560 | Check | 20–2020 |
| [RV-006](../benchmarks/v1/river/RV-006.json) | Check or bet | 13 | 144 | Check | 20–188 |
| [RV-007](../benchmarks/v1/river/RV-007.json) | Check or bet | 14 | 160 | Check | 10–60 |
| [RV-008](../benchmarks/v1/river/RV-008.json) | Check or bet | 73 | 444 | Check | 20–1238 |
| [RV-009](../benchmarks/v1/river/RV-009.json) | Check or bet | 183 | 542 | Check | 40–7049 |
| [RV-010](../benchmarks/v1/river/RV-010.json) | Check or bet | 34 | 200 | Check | 40–1860 |
| [RV-011](../benchmarks/v1/river/RV-011.json) | Fold or call | 10 | 150 | 50 | — |
| [RV-012](../benchmarks/v1/river/RV-012.json) | Fold, call or raise | 32 | 333 | 153 | 306–550 |
| [RV-013](../benchmarks/v1/river/RV-013.json) | Fold, call or raise | 158 | 607 | 347 | 694–1450 |
| [RV-014](../benchmarks/v1/river/RV-014.json) | Fold, call or raise | 100 | 250 | 50 | 100–900 |
| [RV-015](../benchmarks/v1/river/RV-015.json) | Fold, call or raise | 100 | 350 | 150 | 300–900 |
| [RV-016](../benchmarks/v1/river/RV-016.json) | Fold or call | 150 | 1875 | 1125 | — |
| [RV-017](../benchmarks/v1/river/RV-017.json) | Fold, call or raise | 69 | 327 | 119 | 290–638 |
| [RV-018](../benchmarks/v1/river/RV-018.json) | Fold or call | 100 | 1320 | 680 | — |
| [RV-019](../benchmarks/v1/river/RV-019.json) | Fold or call | 36 | 447 | 273 | — |
| [RV-020](../benchmarks/v1/river/RV-020.json) | Fold or call | 12 | 165 | 75 | — |
| [RV-021](../benchmarks/v1/river/RV-021.json) | Check or bet | 100 | 410 | Check | 40–4395 |
| [RV-022](../benchmarks/v1/river/RV-022.json) | Check or bet | 14 | 142 | Check | 10–69 |
| [RV-023](../benchmarks/v1/river/RV-023.json) | Fold, call or raise | 54 | 493 | 45 | 90–856 |
| [RV-024](../benchmarks/v1/river/RV-024.json) | Fold, call or raise | 100 | 350 | 150 | 300–900 |
| [RV-025](../benchmarks/v1/river/RV-025.json) | Fold, call or raise | 100 | 350 | 150 | 300–900 |

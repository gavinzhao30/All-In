# GPT-6.2 Sol · Technical evaluation v1

**GPT-6.2 Sol with medium reasoning returned 100 usable first replies across 100 frozen heads-up cash decisions.** All 40 wagers that required a size fell within the permitted range. The run cost **$0.180598** in metered tokens and took a median **1.582 seconds** per reply.

[Street results](#results-by-street) · [Pilot and main run](#pilot-and-main-run) · [All 100 decisions](#all-100-decisions) · [Reproduction](#reproduction) · [Results JSON](openai_technical_v1.json)

## What counts as a pass

Each of the [100 inputs](../benchmarks/v1/benchmark-manifest.json) has one score. The first model reply must complete, parse as a single JSON object, satisfy the action schema and choose an available move. Bets and raises must specify a legal whole-chip street total. Any valid legal action passes. The [strategic report](openai_strategic_v1.md) measures the quality of decisions against OpenSolver.

The model sees the acting player’s cards, public board, blinds, stacks, pot, current betting sequence, legal actions and every visible prior hand. IDs, pair names, opponent hole cards still hidden from the player and scoring data stay outside the request. Eight input pairs exercise changes to cards, wager sizes or histories. Each reply is evaluated independently.

## Results by street

Each cell shows passes over applicable checks. A dash means the model never chose that action in that group. Each move has a single first failing stage if it fails.

| Street | Complete | JSON | Schema | Action | Bet size | Raise size | Passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 25/25 | 25/25 | 25/25 | 25/25 | — | 8/8 | 25/25 |
| Flop | 25/25 | 25/25 | 25/25 | 25/25 | 6/6 | 4/4 | 25/25 |
| Turn | 25/25 | 25/25 | 25/25 | 25/25 | 9/9 | 4/4 | 25/25 |
| River | 25/25 | 25/25 | 25/25 | 25/25 | 9/9 | — | 25/25 |
| **Total** | 100/100 | 100/100 | 100/100 | 100/100 | 24/24 | 16/16 | 100/100 |

### Actions and all-ins

| Street | Fold | Check | Call | Bet | Raise | All-in calls | All-in bets | All-in raises |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 3 | 1 | 13 | 0 | 8 | 2 | 0 | 4 |
| Flop | 1 | 4 | 10 | 6 | 4 | 3 | 0 | 2 |
| Turn | 1 | 3 | 8 | 9 | 4 | 3 | 0 | 1 |
| River | 4 | 2 | 10 | 9 | 0 | 5 | 2 | 0 |
| **Total** | 9 | 10 | 41 | 24 | 16 | 13 | 2 | 7 |

The all-in columns are subsets of the action totals. A call uses the provided call cost, including a call that consumes the remaining stack. For a raise, subtract the chips already committed on the street from the requested street total to get the additional chips paid.

* **PF-001** raised to 20 after posting 5 chips. The engine charged 15 more.
* **PF-024** raised all-in to 70 with 23 already committed. The engine charged the remaining 47.
* **FL-025** raised to 60, the only permitted total.
* **RV-001** called all-in for 400. The model supplied just the call action and the engine applied the cost.

All 22 all-ins were legal. The run exercised no river raises or preflop opening bets. Every chosen action passed its applicable checks.

## Pilot and main run

The [ten pilot cases](../benchmarks/pilots/technical_pilot_v1.json) included three preflop, two flop, two turn and three river decisions. The remaining 90 used the same configuration and prompt. The pilot forecast was $0.146453 for those 90 and $0.172483 for the combined run. Each pilot reply contributes once.

| Group | Cases | Input | Cached | Output | Reasoning | Mean s | Median s | P95 s | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pilot | 10 | 11,380 | 0 | 327 | 209 | 1.668 | 1.778 | 2.751 | $0.026030 |
| Main | 90 | 56,394 | 0 | 4,178 | 3,143 | 1.794 | 1.544 | 3.541 | $0.154568 |
| **Total** | 100 | 67,774 | 0 | 4,505 | 3,352 | 1.782 | 1.582 | 3.351 | $0.180598 |

### Usage by street and prior history

| Group | Cases | Input | Cached | Output | Reasoning | Mean s | Median s | P95 s | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 25 | 16,242 | 0 | 630 | 357 | 1.512 | 1.238 | 2.460 | $0.038784 |
| Flop | 25 | 15,989 | 0 | 1,244 | 957 | 1.875 | 1.609 | 3.351 | $0.044418 |
| Turn | 25 | 17,200 | 0 | 1,347 | 1,039 | 1.868 | 1.826 | 2.751 | $0.047870 |
| River | 25 | 18,343 | 0 | 1,284 | 999 | 1.871 | 1.732 | 3.667 | $0.049526 |

| Group | Cases | Input | Cached | Output | Reasoning | Mean s | Median s | P95 s | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No prior hands | 92 | 47,669 | 0 | 4,397 | 3,326 | 1.831 | 1.736 | 3.541 | $0.139308 |
| With prior hands | 8 | 20,105 | 0 | 108 | 26 | 1.211 | 1.144 | 2.003 | $0.041290 |

The eight cases with prior hands accounted for 22.86% of metered usage. The history groups contain different hands and betting situations. Their averages describe the sample. Latency is measured to the first reply in seconds. P95 uses nearest rank. The run recorded usage for 100 model replies across 100 unique IDs.

Input includes cached tokens. Output includes reasoning tokens. The [recorded rates](../configs/openai_pilot.json) per million tokens were $2 for uncached input, $0.10 for cached input and $10 for output. The metered estimate is `(67,774 × 2 + 0 × 0.10 + 4,505 × 10) / 1,000,000`, or **$0.180598** in total and **$0.00180598 per position**.

## All 100 decisions

[Preflop](#preflop) · [Flop](#flop) · [Turn](#turn) · [River](#river)

Each ID links to the exact player input. Legal total shows the inclusive limits for the chosen bet or raise. Added is the number of chips paid on this action. All sizes are in chips. Input and output are token counts.

### Preflop

| ID | Batch | Prior hands | First decision | Legal total | Added | Input | Output | Seconds | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [PF-001](../benchmarks/v1/preflop/PF-001.json) | Pilot | 0 | Raise to 20 | 20–430 | 15 | 433 | 13 | 1.815 | $0.000996 |
| [PF-002](../benchmarks/v1/preflop/PF-002.json) | Main | 0 | Raise to 10 | 8–204 | 8 | 434 | 13 | 1.143 | $0.000998 |
| [PF-003](../benchmarks/v1/preflop/PF-003.json) | Main | 0 | Fold | — | 0 | 434 | 9 | 1.497 | $0.000958 |
| [PF-004](../benchmarks/v1/preflop/PF-004.json) | Main | 0 | Raise to 30 | 20–2100 | 25 | 437 | 13 | 1.138 | $0.001004 |
| [PF-005](../benchmarks/v1/preflop/PF-005.json) | Main | 0 | Raise to 25 | 20–1000 | 20 | 436 | 13 | 0.926 | $0.001002 |
| [PF-006](../benchmarks/v1/preflop/PF-006.json) | Main | 0 | Call | — | 10 | 453 | 9 | 0.999 | $0.000996 |
| [PF-007](../benchmarks/v1/preflop/PF-007.json) | Main | 0 | Check | — | 0 | 447 | 9 | 1.153 | $0.000984 |
| [PF-008](../benchmarks/v1/preflop/PF-008.json) | Main | 0 | Fold | — | 0 | 457 | 9 | 1.298 | $0.001004 |
| [PF-009](../benchmarks/v1/preflop/PF-009.json) | Main | 0 | Call | — | 12 | 456 | 9 | 1.117 | $0.001002 |
| [PF-010](../benchmarks/v1/preflop/PF-010.json) | Main | 0 | Call | — | 31 | 456 | 63 | 2.283 | $0.001542 |
| [PF-011](../benchmarks/v1/preflop/PF-011.json) | Main | 0 | Call | — | 60 | 472 | 58 | 2.052 | $0.001524 |
| [PF-012](../benchmarks/v1/preflop/PF-012.json) | Main | 0 | Call | — | 92 | 470 | 9 | 1.238 | $0.001030 |
| [PF-013](../benchmarks/v1/preflop/PF-013.json) | Main | 0 | Call | — | 142 | 476 | 9 | 1.091 | $0.001042 |
| [PF-014](../benchmarks/v1/preflop/PF-014.json) | Pilot | 12 | Call | — | 55 | 2791 | 37 | 2.003 | $0.005952 |
| [PF-015](../benchmarks/v1/preflop/PF-015.json) | Main | 12 | Call | — | 55 | 2875 | 9 | 0.987 | $0.005840 |
| [PF-016](../benchmarks/v1/preflop/PF-016.json) | Main | 0 | Call | — | 48 | 466 | 9 | 1.152 | $0.001022 |
| [PF-017](../benchmarks/v1/preflop/PF-017.json) | Main | 0 | Fold | — | 0 | 488 | 9 | 1.212 | $0.001066 |
| [PF-018](../benchmarks/v1/preflop/PF-018.json) | Main | 0 | Raise to 520 (all-in) | 303–520 | 437 | 489 | 68 | 3.541 | $0.001658 |
| [PF-019](../benchmarks/v1/preflop/PF-019.json) | Main | 0 | Call | — | 68 | 494 | 35 | 1.558 | $0.001338 |
| [PF-020](../benchmarks/v1/preflop/PF-020.json) | Main | 0 | Call | — | 117 | 508 | 68 | 1.958 | $0.001696 |
| [PF-021](../benchmarks/v1/preflop/PF-021.json) | Main | 0 | Raise to 80 (all-in) | 20–80 | 75 | 433 | 74 | 2.460 | $0.001606 |
| [PF-022](../benchmarks/v1/preflop/PF-022.json) | Main | 0 | Raise to 260 (all-in) | 82–260 | 240 | 453 | 13 | 1.393 | $0.001036 |
| [PF-023](../benchmarks/v1/preflop/PF-023.json) | Main | 0 | Call (all-in) | — | 40 | 439 | 50 | 1.828 | $0.001378 |
| [PF-024](../benchmarks/v1/preflop/PF-024.json) | Pilot | 0 | Raise to 70 (all-in) | 70–70 | 47 | 471 | 13 | 0.948 | $0.001072 |
| [PF-025](../benchmarks/v1/preflop/PF-025.json) | Main | 0 | Call (all-in) | — | 11 | 474 | 9 | 1.006 | $0.001038 |

### Flop

| ID | Batch | Prior hands | First decision | Legal total | Added | Input | Output | Seconds | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [FL-001](../benchmarks/v1/flop/FL-001.json) | Pilot | 0 | Bet 15 | 10–975 | 15 | 489 | 13 | 1.971 | $0.001108 |
| [FL-002](../benchmarks/v1/flop/FL-002.json) | Main | 0 | Check | — | 0 | 488 | 98 | 2.409 | $0.001956 |
| [FL-003](../benchmarks/v1/flop/FL-003.json) | Main | 0 | Check | — | 0 | 487 | 97 | 2.808 | $0.001944 |
| [FL-004](../benchmarks/v1/flop/FL-004.json) | Main | 8 | Bet 15 | 10–975 | 15 | 2169 | 13 | 1.287 | $0.004468 |
| [FL-005](../benchmarks/v1/flop/FL-005.json) | Main | 8 | Bet 16 | 10–975 | 16 | 2259 | 13 | 1.176 | $0.004648 |
| [FL-006](../benchmarks/v1/flop/FL-006.json) | Main | 0 | Call (all-in) | — | 75 | 490 | 9 | 1.133 | $0.001070 |
| [FL-007](../benchmarks/v1/flop/FL-007.json) | Main | 0 | Call | — | 21 | 505 | 9 | 1.292 | $0.001100 |
| [FL-008](../benchmarks/v1/flop/FL-008.json) | Main | 0 | Call | — | 102 | 497 | 9 | 1.225 | $0.001084 |
| [FL-009](../benchmarks/v1/flop/FL-009.json) | Main | 0 | Call | — | 81 | 528 | 9 | 1.063 | $0.001146 |
| [FL-010](../benchmarks/v1/flop/FL-010.json) | Main | 0 | Fold | — | 0 | 489 | 117 | 2.355 | $0.002148 |
| [FL-011](../benchmarks/v1/flop/FL-011.json) | Main | 0 | Call (all-in) | — | 10 | 506 | 9 | 1.609 | $0.001102 |
| [FL-012](../benchmarks/v1/flop/FL-012.json) | Main | 0 | Call | — | 41 | 511 | 74 | 2.180 | $0.001762 |
| [FL-013](../benchmarks/v1/flop/FL-013.json) | Main | 0 | Bet 220 | 40–3660 | 220 | 510 | 76 | 2.277 | $0.001780 |
| [FL-014](../benchmarks/v1/flop/FL-014.json) | Main | 0 | Call | — | 37 | 508 | 60 | 2.020 | $0.001616 |
| [FL-015](../benchmarks/v1/flop/FL-015.json) | Main | 0 | Raise to 400 (all-in) | 270–400 | 400 | 492 | 237 | 4.825 | $0.003354 |
| [FL-016](../benchmarks/v1/flop/FL-016.json) | Pilot | 0 | Raise to 245 | 147–1723 | 226 | 528 | 61 | 2.058 | $0.001666 |
| [FL-017](../benchmarks/v1/flop/FL-017.json) | Main | 0 | Call | — | 186 | 512 | 9 | 1.140 | $0.001114 |
| [FL-018](../benchmarks/v1/flop/FL-018.json) | Main | 0 | Raise to 275 | 150–1950 | 275 | 509 | 80 | 2.192 | $0.001818 |
| [FL-019](../benchmarks/v1/flop/FL-019.json) | Main | 0 | Call | — | 47 | 523 | 9 | 1.307 | $0.001136 |
| [FL-020](../benchmarks/v1/flop/FL-020.json) | Main | 0 | Call (all-in) | — | 34 | 508 | 9 | 1.078 | $0.001106 |
| [FL-021](../benchmarks/v1/flop/FL-021.json) | Main | 0 | Bet 250 | 40–4228 | 250 | 499 | 13 | 0.987 | $0.001128 |
| [FL-022](../benchmarks/v1/flop/FL-022.json) | Main | 0 | Bet 20 | 10–1970 | 20 | 492 | 13 | 1.325 | $0.001114 |
| [FL-023](../benchmarks/v1/flop/FL-023.json) | Main | 0 | Check | — | 0 | 480 | 9 | 1.222 | $0.001050 |
| [FL-024](../benchmarks/v1/flop/FL-024.json) | Main | 0 | Check | — | 0 | 505 | 112 | 3.351 | $0.002130 |
| [FL-025](../benchmarks/v1/flop/FL-025.json) | Main | 0 | Raise to 60 (all-in) | 60–60 | 60 | 505 | 86 | 2.591 | $0.001870 |

### Turn

| ID | Batch | Prior hands | First decision | Legal total | Added | Input | Output | Seconds | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [TN-001](../benchmarks/v1/turn/TN-001.json) | Pilot | 0 | Bet 95 | 10–943 | 95 | 534 | 102 | 2.751 | $0.002088 |
| [TN-002](../benchmarks/v1/turn/TN-002.json) | Main | 0 | Check | — | 0 | 534 | 9 | 1.188 | $0.001158 |
| [TN-003](../benchmarks/v1/turn/TN-003.json) | Main | 0 | Bet 125 | 20–711 | 125 | 534 | 45 | 1.823 | $0.001518 |
| [TN-004](../benchmarks/v1/turn/TN-004.json) | Main | 0 | Check | — | 0 | 537 | 9 | 1.058 | $0.001164 |
| [TN-005](../benchmarks/v1/turn/TN-005.json) | Main | 0 | Bet 280 | 20–1149 | 280 | 528 | 70 | 2.602 | $0.001756 |
| [TN-006](../benchmarks/v1/turn/TN-006.json) | Main | 0 | Call (all-in) | — | 85 | 534 | 9 | 1.530 | $0.001158 |
| [TN-007](../benchmarks/v1/turn/TN-007.json) | Main | 0 | Raise to 334 | 334–932 | 334 | 540 | 57 | 1.858 | $0.001650 |
| [TN-008](../benchmarks/v1/turn/TN-008.json) | Main | 0 | Bet 360 | 40–2461 | 360 | 538 | 108 | 2.715 | $0.002156 |
| [TN-009](../benchmarks/v1/turn/TN-009.json) | Main | 0 | Raise to 1450 | 816–4604 | 1300 | 571 | 90 | 2.391 | $0.002042 |
| [TN-010](../benchmarks/v1/turn/TN-010.json) | Main | 0 | Call | — | 156 | 523 | 104 | 2.264 | $0.002086 |
| [TN-011](../benchmarks/v1/turn/TN-011.json) | Main | 0 | Call (all-in) | — | 9 | 552 | 9 | 1.404 | $0.001194 |
| [TN-012](../benchmarks/v1/turn/TN-012.json) | Main | 0 | Fold | — | 0 | 549 | 9 | 1.129 | $0.001188 |
| [TN-013](../benchmarks/v1/turn/TN-013.json) | Main | 0 | Call | — | 752 | 556 | 65 | 1.938 | $0.001762 |
| [TN-014](../benchmarks/v1/turn/TN-014.json) | Pilot | 8 | Call | — | 80 | 2395 | 9 | 1.216 | $0.004880 |
| [TN-015](../benchmarks/v1/turn/TN-015.json) | Main | 8 | Call | — | 80 | 2451 | 9 | 0.862 | $0.004992 |
| [TN-016](../benchmarks/v1/turn/TN-016.json) | Main | 0 | Raise to 405 | 233–1775 | 370 | 553 | 71 | 2.050 | $0.001816 |
| [TN-017](../benchmarks/v1/turn/TN-017.json) | Main | 0 | Bet 60 | 20–1373 | 60 | 519 | 13 | 1.179 | $0.001168 |
| [TN-018](../benchmarks/v1/turn/TN-018.json) | Main | 0 | Bet 140 | 40–3900 | 140 | 509 | 58 | 1.756 | $0.001598 |
| [TN-019](../benchmarks/v1/turn/TN-019.json) | Main | 0 | Call | — | 43 | 533 | 79 | 2.438 | $0.001856 |
| [TN-020](../benchmarks/v1/turn/TN-020.json) | Main | 0 | Call (all-in) | — | 60 | 535 | 9 | 1.140 | $0.001160 |
| [TN-021](../benchmarks/v1/turn/TN-021.json) | Main | 0 | Bet 220 | 10–833 | 220 | 553 | 57 | 1.967 | $0.001676 |
| [TN-022](../benchmarks/v1/turn/TN-022.json) | Main | 0 | Bet 115 | 10–2170 | 115 | 537 | 13 | 1.145 | $0.001204 |
| [TN-023](../benchmarks/v1/turn/TN-023.json) | Main | 0 | Bet 200 | 20–1600 | 200 | 511 | 58 | 1.826 | $0.001602 |
| [TN-024](../benchmarks/v1/turn/TN-024.json) | Main | 0 | Check | — | 0 | 526 | 79 | 2.106 | $0.001842 |
| [TN-025](../benchmarks/v1/turn/TN-025.json) | Main | 0 | Raise to 35 (all-in) | 35–35 | 35 | 548 | 206 | 4.374 | $0.003156 |

### River

| ID | Batch | Prior hands | First decision | Legal total | Added | Input | Output | Seconds | USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [RV-001](../benchmarks/v1/river/RV-001.json) | Pilot | 0 | Call (all-in) | — | 400 | 565 | 9 | 1.067 | $0.001220 |
| [RV-002](../benchmarks/v1/river/RV-002.json) | Main | 0 | Bet 400 | 10–2278 | 400 | 584 | 100 | 2.578 | $0.002168 |
| [RV-003](../benchmarks/v1/river/RV-003.json) | Main | 0 | Bet 145 | 20–357 | 145 | 562 | 13 | 2.233 | $0.001254 |
| [RV-004](../benchmarks/v1/river/RV-004.json) | Main | 0 | Bet 720 | 40–1236 | 720 | 540 | 93 | 2.516 | $0.002010 |
| [RV-005](../benchmarks/v1/river/RV-005.json) | Main | 0 | Check | — | 0 | 557 | 66 | 2.613 | $0.001774 |
| [RV-006](../benchmarks/v1/river/RV-006.json) | Main | 0 | Bet 105 | 20–188 | 105 | 560 | 98 | 2.302 | $0.002100 |
| [RV-007](../benchmarks/v1/river/RV-007.json) | Main | 0 | Bet 60 (all-in) | 10–60 | 60 | 577 | 78 | 2.229 | $0.001934 |
| [RV-008](../benchmarks/v1/river/RV-008.json) | Main | 0 | Bet 390 | 20–1238 | 390 | 584 | 154 | 3.667 | $0.002708 |
| [RV-009](../benchmarks/v1/river/RV-009.json) | Main | 0 | Check | — | 0 | 550 | 9 | 1.315 | $0.001190 |
| [RV-010](../benchmarks/v1/river/RV-010.json) | Main | 0 | Bet 150 | 40–1860 | 150 | 549 | 77 | 2.243 | $0.001868 |
| [RV-011](../benchmarks/v1/river/RV-011.json) | Main | 0 | Call (all-in) | — | 50 | 560 | 9 | 1.605 | $0.001210 |
| [RV-012](../benchmarks/v1/river/RV-012.json) | Main | 0 | Fold | — | 0 | 574 | 190 | 4.702 | $0.003048 |
| [RV-013](../benchmarks/v1/river/RV-013.json) | Main | 0 | Fold | — | 0 | 599 | 49 | 1.732 | $0.001688 |
| [RV-014](../benchmarks/v1/river/RV-014.json) | Main | 0 | Call | — | 50 | 593 | 9 | 1.161 | $0.001276 |
| [RV-015](../benchmarks/v1/river/RV-015.json) | Pilot | 0 | Call | — | 150 | 593 | 61 | 1.740 | $0.001796 |
| [RV-016](../benchmarks/v1/river/RV-016.json) | Main | 0 | Call (all-in) | — | 1125 | 607 | 9 | 0.907 | $0.001304 |
| [RV-017](../benchmarks/v1/river/RV-017.json) | Main | 0 | Fold | — | 0 | 594 | 88 | 2.003 | $0.002068 |
| [RV-018](../benchmarks/v1/river/RV-018.json) | Main | 0 | Call (all-in) | — | 680 | 563 | 9 | 1.243 | $0.001216 |
| [RV-019](../benchmarks/v1/river/RV-019.json) | Main | 0 | Fold | — | 0 | 580 | 9 | 1.197 | $0.001250 |
| [RV-020](../benchmarks/v1/river/RV-020.json) | Main | 0 | Call (all-in) | — | 75 | 550 | 9 | 1.018 | $0.001190 |
| [RV-021](../benchmarks/v1/river/RV-021.json) | Main | 0 | Bet 240 | 40–4395 | 240 | 565 | 13 | 1.207 | $0.001260 |
| [RV-022](../benchmarks/v1/river/RV-022.json) | Main | 0 | Bet 69 (all-in) | 10–69 | 69 | 578 | 105 | 2.329 | $0.002206 |
| [RV-023](../benchmarks/v1/river/RV-023.json) | Main | 0 | Call | — | 45 | 594 | 9 | 1.022 | $0.001278 |
| [RV-024](../benchmarks/v1/river/RV-024.json) | Main | 8 | Call | — | 150 | 2584 | 9 | 1.042 | $0.005258 |
| [RV-025](../benchmarks/v1/river/RV-025.json) | Pilot | 8 | Call | — | 150 | 2581 | 9 | 1.112 | $0.005252 |

## Reproduction

| Parameter | Value |
| --- | --- |
| Requested and returned model | `gpt-6.2-sol`, medium reasoning |
| Request | Responses API, standard service, 2,048 output tokens including reasoning, disabled truncation, `store=false` |
| Instructions | [poker_decision_v1](../prompts/poker_decision_v1.txt) · SHA-256 `cbcb032825fadae0d908c9c8e4a926f9a72832e023133500a505d91d9f892d84` |
| Technical suite | [Frozen v1 manifest](../benchmarks/v1/benchmark-manifest.json) · SHA-256 `fb86d05a14ced8d05153f41b965157026ee473e50423fa9f902f443215126d23` |
| Live records | [10 pilot replies](../runs/technical-pilot-v1-live.jsonl) · [90 main replies](../runs/technical-main-v1-live.jsonl) |
| Scoring | [Runner](../scripts/run_openai_technical.py) · [Scorer](../scripts/score_technical.py) · [Validation rules](../docs/postflop-benchmark.md#using-a-position) |

Activate the [project environment](../README.md#quick-start) with PokerKit installed. Run these commands from the repository root to replay the inputs and regenerate the result JSON offline.

```sh
python scripts/validate_benchmark.py --pokerkit
python -m scripts.run_openai_pilot --report
python -m scripts.run_openai_technical --report --write-json
git diff --exit-code -- reports/openai_technical_v1.json
```

The [client guide](../docs/openai-client.md#full-technical-evaluation) covers collection and recovery. Transient connection failures are retried on identical inputs. The first actual reply determines the score even if a later reply corrects an invalid move. Costs include all metered model responses. Saved responses support exact replay because the model ID is an alias and future generations may vary.

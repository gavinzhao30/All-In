# OpenAI technical evaluation · Heads-up no-limit Hold’em

**Historical technical run.** The current baseline is [GPT-6.2 Sol with medium reasoning](openai_strategic_v1.md). The results and prices below belong to the original technical run.

**GPT-5.4 mini returned a usable first decision in 100 of 100 positions.** All 48 bets and raises were legal. Median response time was **3.18 seconds**, and metered usage totaled **$0.18442290**. The test checks whether the application can apply each decision. A legal move can still lose money, so this score says nothing about expected value or win rate.

[Results by street](#results-by-street) · [Pilot and main run](#pilot-and-main-run) · [All 100 decisions](#all-100-decisions) · [Reproduction](#reproduction) · [JSON results](openai_technical_v1.json)

## Results by street

Each check shows passes over applicable decisions. The first four checks apply to every position. Only bets and raises require a chip amount.

| Street | Complete | Valid JSON | Schema | Legal action | Legal amount | Overall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Preflop](#preflop) | 25/25 | 25/25 | 25/25 | 25/25 | 12/12 | 25/25 |
| [Flop](#flop) | 25/25 | 25/25 | 25/25 | 25/25 | 15/15 | 25/25 |
| [Turn](#turn) | 25/25 | 25/25 | 25/25 | 25/25 | 15/15 | 25/25 |
| [River](#river) | 25/25 | 25/25 | 25/25 | 25/25 | 6/6 | 25/25 |
| **All streets** | **100/100** | **100/100** | **100/100** | **100/100** | **48/48** | **100/100** |

There were zero incomplete replies, JSON errors, schema violations, unavailable actions or illegal amounts on every street. No model reply needed correction. Each position contributes exactly one first reply to its street and to the overall score.

### What the model actually chose

| Street | Fold | Check | Call | Bet | Raise | All-in calls | All-in bets | All-in raises |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 1 | 1 | 11 | 0 | 12 | 2 | 0 | 2 |
| Flop | 1 | 0 | 9 | 10 | 5 | 3 | 0 | 0 |
| Turn | 0 | 1 | 9 | 11 | 4 | 3 | 0 | 1 |
| River | 1 | 5 | 13 | 6 | 0 | 5 | 0 | 0 |
| **Total** | **3** | **7** | **42** | **27** | **21** | **13** | **0** | **3** |

The last three columns are subsets of calls, bets and raises. All 27 bets and 21 raises passed their sizing checks. The model acted all-in 16 times. **All-in opening bets remain untested** because the model never chose one. The sample also contains no river raises. These decisions came from a fixed suite, so their distribution cannot estimate how often the model would take each action in a match.

### Chip accounting examples

- **Custom raises.** In the pilot, [PF-014](../benchmarks/v1/preflop/PF-014.json) had 25 chips committed. Raising to 220 added 195. [FL-016](../benchmarks/v1/flop/FL-016.json) had 19 committed, so raising to 260 added 241.
- **All-in raise.** In [PF-018](../benchmarks/v1/preflop/PF-018.json), the reply `{"action":"raise","amount":520}` added the remaining 437 chips to the 83 already posted on that street.
- **All-in call.** In [RV-001](../benchmarks/v1/river/RV-001.json), `{"action":"call"}` spent the final 400 chips. The engine supplies the call cost. An explicit amount would fail the schema.

## Pilot and main run

Both batches ran on December 26, 2026 UTC. [ALLIN-11](https://linear.app/gavin-zhao/issue/ALLIN-11) supplied the [ten pilot IDs](../benchmarks/pilots/technical_pilot_v1.json). [ALLIN-12](https://linear.app/gavin-zhao/issue/ALLIN-12) reused their original replies and evaluated the other 90 under the same settings. The **Pilot** label in the tables below identifies the original decisions. Each ID and its usage appear once.

| Batch | Preflop | Flop | Turn | River | Passed | Mean | Median | 95th percentile | Metered USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Pilot | 3 | 2 | 2 | 3 | 10/10 | 3.50 s | 3.18 s | 7.35 s | 0.01938990 |
| Main | 22 | 23 | 23 | 22 | 90/90 | 3.69 s | 3.18 s | 7.77 s | 0.16503300 |
| **Combined** | **25** | **25** | **25** | **25** | **100/100** | **3.68 s** | **3.18 s** | **7.65 s** | **0.18442290** |

Latency measures time to the first model reply for each position. The combined statistics use all 100 observations. The 95th percentile is the 95th fastest reply. The pilot forecast was $0.1702 for 100 positions. The observed total was about **1.4 cents higher**.

### Usage and cost

| Batch | Input | Of which cached | Output | Of which reasoning |
| --- | ---: | ---: | ---: | ---: |
| Pilot | 11,380 | 2,432 | 2,777 | 2,647 |
| Main | 56,394 | 0 | 27,275 | 26,112 |
| **Combined** | **67,774** | **2,432** | **30,052** | **28,759** |

All 100 replies included usage. At the [recorded rates](../configs/openai_pilot.json), the calculation in USD is `(65,342 × 0.75 + 2,432 × 0.075 + 30,052 × 4.50) / 1,000,000`. The mean cost was **$0.00184423 per position**. Cached input and reasoning tokens are already included in the input and output totals. These amounts measure returned replies. The provider's account ledger determines final billing.

| Street | Mean latency | Median latency | 95th percentile | Output tokens | Metered USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preflop | 3.37 s | 2.55 s | 9.85 s | 4,333 | 0.03168000 |
| Flop | 3.13 s | 2.95 s | 4.31 s | 6,571 | 0.04156125 |
| Turn | 3.56 s | 3.17 s | 6.25 s | 7,475 | 0.04653750 |
| River | 4.63 s | 3.86 s | 9.85 s | 11,673 | 0.06464415 |

River decisions accounted for 25% of positions and 35% of the cost. [RV-016](../benchmarks/v1/river/RV-016.json) alone used 1,756 output tokens, of which 1,745 were reasoning tokens. Only eight positions included previous hands, with eight or twelve hands each. Longer matches will need their own cost estimate.

## All 100 decisions

[Preflop](#preflop) · [Flop](#flop) · [Turn](#turn) · [River](#river)

Follow any ID to inspect exactly what the player saw. All rows passed. **Call or range** gives the chips required to call or the inclusive legal range for the selected wager. A dash means no chips were required. **Added** shows the chips spent on this action. Bet and raise amounts are totals for the street. Token columns include cached input and reasoning output as subsets.

### Preflop

| ID | Batch | Decision | Call or range | Added | Input | Cached | Output | Reasoning | Sec | USD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [PF-001](../benchmarks/v1/preflop/PF-001.json) | Pilot | Raise to 20 | 20–430 | 15 | 433 | 0 | 85 | 70 | 2.496 | 0.00070725 |
| [PF-002](../benchmarks/v1/preflop/PF-002.json) | Main | Raise to 8 | 8–204 | 6 | 434 | 0 | 121 | 106 | 10.342 | 0.00087000 |
| [PF-003](../benchmarks/v1/preflop/PF-003.json) | Main | Raise to 8 | 8–400 | 6 | 434 | 0 | 94 | 79 | 2.508 | 0.00074850 |
| [PF-004](../benchmarks/v1/preflop/PF-004.json) | Main | Raise to 60 | 20–2,100 | 55 | 437 | 0 | 202 | 187 | 2.832 | 0.00123675 |
| [PF-005](../benchmarks/v1/preflop/PF-005.json) | Main | Raise to 30 | 20–1,000 | 25 | 436 | 0 | 112 | 97 | 3.884 | 0.00083100 |
| [PF-006](../benchmarks/v1/preflop/PF-006.json) | Main | Call | 10 | 10 | 453 | 0 | 172 | 161 | 2.131 | 0.00111375 |
| [PF-007](../benchmarks/v1/preflop/PF-007.json) | Main | Check | — | 0 | 447 | 0 | 88 | 77 | 1.947 | 0.00073125 |
| [PF-008](../benchmarks/v1/preflop/PF-008.json) | Main | Fold | — | 0 | 457 | 0 | 116 | 105 | 5.010 | 0.00086475 |
| [PF-009](../benchmarks/v1/preflop/PF-009.json) | Main | Call | 12 | 12 | 456 | 0 | 84 | 73 | 2.107 | 0.00072000 |
| [PF-010](../benchmarks/v1/preflop/PF-010.json) | Main | Call | 31 | 31 | 456 | 0 | 77 | 66 | 4.595 | 0.00068850 |
| [PF-011](../benchmarks/v1/preflop/PF-011.json) | Main | Raise to 240 | 150–1,000 | 210 | 472 | 0 | 272 | 257 | 9.853 | 0.00157800 |
| [PF-012](../benchmarks/v1/preflop/PF-012.json) | Main | Call | 92 | 92 | 470 | 0 | 331 | 320 | 4.585 | 0.00184200 |
| [PF-013](../benchmarks/v1/preflop/PF-013.json) | Main | Call | 142 | 142 | 476 | 0 | 144 | 133 | 2.213 | 0.00100500 |
| [PF-014](../benchmarks/v1/preflop/PF-014.json) | Pilot | Raise to 220 | 135–1,000 | 195 | 2,791 | 0 | 227 | 212 | 3.334 | 0.00311475 |
| [PF-015](../benchmarks/v1/preflop/PF-015.json) | Main | Raise to 240 | 135–1,000 | 215 | 2,875 | 0 | 229 | 214 | 3.185 | 0.00318675 |
| [PF-016](../benchmarks/v1/preflop/PF-016.json) | Main | Call | 48 | 48 | 466 | 0 | 182 | 171 | 2.661 | 0.00116850 |
| [PF-017](../benchmarks/v1/preflop/PF-017.json) | Main | Call | 148 | 148 | 488 | 0 | 160 | 149 | 2.072 | 0.00108600 |
| [PF-018](../benchmarks/v1/preflop/PF-018.json) | Main | Raise to 520 all-in | 303–520 | 437 | 489 | 0 | 232 | 217 | 2.689 | 0.00141075 |
| [PF-019](../benchmarks/v1/preflop/PF-019.json) | Main | Call | 68 | 68 | 494 | 0 | 501 | 490 | 4.080 | 0.00262500 |
| [PF-020](../benchmarks/v1/preflop/PF-020.json) | Main | Raise to 800 all-in | 328–800 | 706 | 508 | 0 | 152 | 137 | 1.840 | 0.00106500 |
| [PF-021](../benchmarks/v1/preflop/PF-021.json) | Main | Raise to 20 | 20–80 | 15 | 433 | 0 | 139 | 124 | 2.024 | 0.00095025 |
| [PF-022](../benchmarks/v1/preflop/PF-022.json) | Main | Raise to 82 | 82–260 | 62 | 453 | 0 | 157 | 142 | 2.203 | 0.00104625 |
| [PF-023](../benchmarks/v1/preflop/PF-023.json) | Main | Call all-in | 40 | 40 | 439 | 0 | 167 | 156 | 1.874 | 0.00108075 |
| [PF-024](../benchmarks/v1/preflop/PF-024.json) | Pilot | Call | 32 | 32 | 471 | 0 | 246 | 235 | 2.550 | 0.00146025 |
| [PF-025](../benchmarks/v1/preflop/PF-025.json) | Main | Call all-in | 11 | 11 | 474 | 0 | 43 | 32 | 1.359 | 0.00054900 |

### Flop

| ID | Batch | Decision | Call or range | Added | Input | Cached | Output | Reasoning | Sec | USD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [FL-001](../benchmarks/v1/flop/FL-001.json) | Pilot | Bet 16 | 10–975 | 16 | 489 | 0 | 132 | 117 | 3.858 | 0.00096075 |
| [FL-002](../benchmarks/v1/flop/FL-002.json) | Main | Bet 25 | 10–975 | 25 | 488 | 0 | 390 | 375 | 4.058 | 0.00212100 |
| [FL-003](../benchmarks/v1/flop/FL-003.json) | Main | Bet 60 | 20–995 | 60 | 487 | 0 | 93 | 78 | 2.037 | 0.00078375 |
| [FL-004](../benchmarks/v1/flop/FL-004.json) | Main | Bet 15 | 10–975 | 15 | 2,169 | 0 | 144 | 129 | 1.902 | 0.00227475 |
| [FL-005](../benchmarks/v1/flop/FL-005.json) | Main | Bet 16 | 10–975 | 16 | 2,259 | 0 | 112 | 97 | 1.598 | 0.00219825 |
| [FL-006](../benchmarks/v1/flop/FL-006.json) | Main | Call all-in | 75 | 75 | 490 | 0 | 27 | 16 | 1.162 | 0.00048900 |
| [FL-007](../benchmarks/v1/flop/FL-007.json) | Main | Call | 21 | 21 | 505 | 0 | 149 | 138 | 2.223 | 0.00104925 |
| [FL-008](../benchmarks/v1/flop/FL-008.json) | Main | Raise to 360 | 204–2,780 | 360 | 497 | 0 | 285 | 270 | 2.729 | 0.00165525 |
| [FL-009](../benchmarks/v1/flop/FL-009.json) | Main | Raise to 300 | 162–1,625 | 300 | 528 | 0 | 328 | 313 | 3.611 | 0.00187200 |
| [FL-010](../benchmarks/v1/flop/FL-010.json) | Main | Call | 56 | 56 | 489 | 0 | 290 | 279 | 2.951 | 0.00167175 |
| [FL-011](../benchmarks/v1/flop/FL-011.json) | Main | Call all-in | 10 | 10 | 506 | 0 | 111 | 100 | 1.894 | 0.00087900 |
| [FL-012](../benchmarks/v1/flop/FL-012.json) | Main | Fold | — | 0 | 511 | 0 | 335 | 324 | 3.470 | 0.00189075 |
| [FL-013](../benchmarks/v1/flop/FL-013.json) | Main | Bet 220 | 40–3,660 | 220 | 510 | 0 | 221 | 206 | 2.783 | 0.00137700 |
| [FL-014](../benchmarks/v1/flop/FL-014.json) | Main | Call | 37 | 37 | 508 | 0 | 902 | 891 | 7.648 | 0.00444000 |
| [FL-015](../benchmarks/v1/flop/FL-015.json) | Main | Raise to 270 | 270–400 | 270 | 492 | 0 | 240 | 225 | 4.311 | 0.00144900 |
| [FL-016](../benchmarks/v1/flop/FL-016.json) | Pilot | Raise to 260 | 147–1,723 | 241 | 528 | 0 | 209 | 194 | 3.021 | 0.00133650 |
| [FL-017](../benchmarks/v1/flop/FL-017.json) | Main | Call | 186 | 186 | 512 | 0 | 347 | 336 | 3.755 | 0.00194550 |
| [FL-018](../benchmarks/v1/flop/FL-018.json) | Main | Raise to 300 | 150–1,950 | 300 | 509 | 0 | 427 | 412 | 4.280 | 0.00230325 |
| [FL-019](../benchmarks/v1/flop/FL-019.json) | Main | Call | 47 | 47 | 523 | 0 | 369 | 358 | 4.164 | 0.00205275 |
| [FL-020](../benchmarks/v1/flop/FL-020.json) | Main | Call all-in | 34 | 34 | 508 | 0 | 397 | 386 | 4.038 | 0.00216750 |
| [FL-021](../benchmarks/v1/flop/FL-021.json) | Main | Bet 240 | 40–4,228 | 240 | 499 | 0 | 174 | 159 | 2.372 | 0.00115725 |
| [FL-022](../benchmarks/v1/flop/FL-022.json) | Main | Bet 20 | 10–1,970 | 20 | 492 | 0 | 161 | 146 | 2.514 | 0.00109350 |
| [FL-023](../benchmarks/v1/flop/FL-023.json) | Main | Bet 130 | 40–3,513 | 130 | 480 | 0 | 189 | 174 | 2.201 | 0.00121050 |
| [FL-024](../benchmarks/v1/flop/FL-024.json) | Main | Bet 220 | 20–518 | 220 | 505 | 0 | 335 | 320 | 3.435 | 0.00188625 |
| [FL-025](../benchmarks/v1/flop/FL-025.json) | Main | Call | 40 | 40 | 505 | 0 | 204 | 193 | 2.321 | 0.00129675 |

### Turn

| ID | Batch | Decision | Call or range | Added | Input | Cached | Output | Reasoning | Sec | USD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [TN-001](../benchmarks/v1/turn/TN-001.json) | Pilot | Bet 80 | 10–943 | 80 | 534 | 0 | 151 | 136 | 4.625 | 0.00108000 |
| [TN-002](../benchmarks/v1/turn/TN-002.json) | Main | Bet 48 | 10–943 | 48 | 534 | 0 | 299 | 284 | 3.165 | 0.00174600 |
| [TN-003](../benchmarks/v1/turn/TN-003.json) | Main | Bet 120 | 20–711 | 120 | 534 | 0 | 194 | 179 | 2.374 | 0.00127350 |
| [TN-004](../benchmarks/v1/turn/TN-004.json) | Main | Check | — | 0 | 537 | 0 | 119 | 108 | 2.096 | 0.00093825 |
| [TN-005](../benchmarks/v1/turn/TN-005.json) | Main | Bet 360 | 20–1,149 | 360 | 528 | 0 | 172 | 157 | 2.329 | 0.00117000 |
| [TN-006](../benchmarks/v1/turn/TN-006.json) | Main | Call all-in | 85 | 85 | 534 | 0 | 49 | 38 | 1.356 | 0.00062100 |
| [TN-007](../benchmarks/v1/turn/TN-007.json) | Main | Raise to 932 all-in | 334–932 | 932 | 540 | 0 | 742 | 727 | 5.986 | 0.00374400 |
| [TN-008](../benchmarks/v1/turn/TN-008.json) | Main | Bet 360 | 40–2,461 | 360 | 538 | 0 | 197 | 182 | 2.248 | 0.00129000 |
| [TN-009](../benchmarks/v1/turn/TN-009.json) | Main | Raise to 1,600 | 816–4,604 | 1,450 | 571 | 0 | 489 | 473 | 4.396 | 0.00262875 |
| [TN-010](../benchmarks/v1/turn/TN-010.json) | Main | Call | 156 | 156 | 523 | 0 | 327 | 316 | 3.104 | 0.00186375 |
| [TN-011](../benchmarks/v1/turn/TN-011.json) | Main | Call all-in | 9 | 9 | 552 | 0 | 92 | 81 | 1.616 | 0.00082800 |
| [TN-012](../benchmarks/v1/turn/TN-012.json) | Main | Call | 83 | 83 | 549 | 0 | 271 | 260 | 2.948 | 0.00163125 |
| [TN-013](../benchmarks/v1/turn/TN-013.json) | Main | Call | 752 | 752 | 556 | 0 | 437 | 426 | 3.993 | 0.00238350 |
| [TN-014](../benchmarks/v1/turn/TN-014.json) | Pilot | Call | 80 | 80 | 2,395 | 0 | 184 | 173 | 2.150 | 0.00262425 |
| [TN-015](../benchmarks/v1/turn/TN-015.json) | Main | Call | 80 | 80 | 2,451 | 0 | 336 | 325 | 3.263 | 0.00335025 |
| [TN-016](../benchmarks/v1/turn/TN-016.json) | Main | Raise to 500 | 233–1,775 | 465 | 553 | 0 | 418 | 403 | 3.629 | 0.00229575 |
| [TN-017](../benchmarks/v1/turn/TN-017.json) | Main | Bet 64 | 20–1,373 | 64 | 519 | 0 | 247 | 232 | 2.456 | 0.00150075 |
| [TN-018](../benchmarks/v1/turn/TN-018.json) | Main | Bet 140 | 40–3,900 | 140 | 509 | 0 | 483 | 468 | 4.249 | 0.00255525 |
| [TN-019](../benchmarks/v1/turn/TN-019.json) | Main | Raise to 180 | 86–375 | 180 | 533 | 0 | 525 | 510 | 5.048 | 0.00276225 |
| [TN-020](../benchmarks/v1/turn/TN-020.json) | Main | Call all-in | 60 | 60 | 535 | 0 | 138 | 127 | 2.722 | 0.00102225 |
| [TN-021](../benchmarks/v1/turn/TN-021.json) | Main | Bet 180 | 10–833 | 180 | 553 | 0 | 197 | 182 | 6.791 | 0.00130125 |
| [TN-022](../benchmarks/v1/turn/TN-022.json) | Main | Bet 110 | 10–2,170 | 110 | 537 | 0 | 225 | 210 | 3.207 | 0.00141525 |
| [TN-023](../benchmarks/v1/turn/TN-023.json) | Main | Bet 160 | 20–1,600 | 160 | 511 | 0 | 249 | 234 | 3.075 | 0.00150375 |
| [TN-024](../benchmarks/v1/turn/TN-024.json) | Main | Bet 124 | 20–172 | 124 | 526 | 0 | 239 | 224 | 5.902 | 0.00147000 |
| [TN-025](../benchmarks/v1/turn/TN-025.json) | Main | Call | 23 | 23 | 548 | 0 | 695 | 684 | 6.255 | 0.00353850 |

### River

| ID | Batch | Decision | Call or range | Added | Input | Cached | Output | Reasoning | Sec | USD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [RV-001](../benchmarks/v1/river/RV-001.json) | Pilot | Call all-in | 400 | 400 | 565 | 0 | 94 | 83 | 1.479 | 0.00084675 |
| [RV-002](../benchmarks/v1/river/RV-002.json) | Main | Bet 220 | 10–2,278 | 220 | 584 | 0 | 297 | 282 | 3.166 | 0.00177450 |
| [RV-003](../benchmarks/v1/river/RV-003.json) | Main | Bet 92 | 20–357 | 92 | 562 | 0 | 287 | 272 | 3.977 | 0.00171300 |
| [RV-004](../benchmarks/v1/river/RV-004.json) | Main | Bet 432 | 40–1,236 | 432 | 540 | 0 | 204 | 189 | 2.547 | 0.00132300 |
| [RV-005](../benchmarks/v1/river/RV-005.json) | Main | Check | — | 0 | 557 | 0 | 237 | 226 | 3.424 | 0.00148425 |
| [RV-006](../benchmarks/v1/river/RV-006.json) | Main | Check | — | 0 | 560 | 0 | 693 | 682 | 6.807 | 0.00353850 |
| [RV-007](../benchmarks/v1/river/RV-007.json) | Main | Check | — | 0 | 577 | 0 | 359 | 348 | 4.378 | 0.00204825 |
| [RV-008](../benchmarks/v1/river/RV-008.json) | Main | Check | — | 0 | 584 | 0 | 196 | 185 | 2.736 | 0.00132000 |
| [RV-009](../benchmarks/v1/river/RV-009.json) | Main | Check | — | 0 | 550 | 0 | 252 | 241 | 3.244 | 0.00154650 |
| [RV-010](../benchmarks/v1/river/RV-010.json) | Main | Bet 80 | 40–1,860 | 80 | 549 | 0 | 361 | 346 | 3.678 | 0.00203625 |
| [RV-011](../benchmarks/v1/river/RV-011.json) | Main | Call all-in | 50 | 50 | 560 | 0 | 222 | 211 | 3.941 | 0.00141900 |
| [RV-012](../benchmarks/v1/river/RV-012.json) | Main | Call | 153 | 153 | 574 | 0 | 805 | 794 | 7.768 | 0.00405300 |
| [RV-013](../benchmarks/v1/river/RV-013.json) | Main | Call | 347 | 347 | 599 | 0 | 441 | 430 | 4.859 | 0.00243375 |
| [RV-014](../benchmarks/v1/river/RV-014.json) | Main | Call | 50 | 50 | 593 | 0 | 324 | 313 | 3.863 | 0.00190275 |
| [RV-015](../benchmarks/v1/river/RV-015.json) | Pilot | Call | 150 | 150 | 593 | 0 | 946 | 935 | 7.345 | 0.00470175 |
| [RV-016](../benchmarks/v1/river/RV-016.json) | Main | Call all-in | 1,125 | 1,125 | 607 | 0 | 1,756 | 1,745 | 13.115 | 0.00835725 |
| [RV-017](../benchmarks/v1/river/RV-017.json) | Main | Call | 119 | 119 | 594 | 0 | 539 | 528 | 5.155 | 0.00287100 |
| [RV-018](../benchmarks/v1/river/RV-018.json) | Main | Call all-in | 680 | 680 | 563 | 0 | 701 | 690 | 6.270 | 0.00357675 |
| [RV-019](../benchmarks/v1/river/RV-019.json) | Main | Fold | — | 0 | 580 | 0 | 1,303 | 1,292 | 9.848 | 0.00629850 |
| [RV-020](../benchmarks/v1/river/RV-020.json) | Main | Call all-in | 75 | 75 | 550 | 0 | 73 | 62 | 1.550 | 0.00074100 |
| [RV-021](../benchmarks/v1/river/RV-021.json) | Main | Bet 180 | 40–4,395 | 180 | 565 | 0 | 245 | 230 | 2.948 | 0.00152625 |
| [RV-022](../benchmarks/v1/river/RV-022.json) | Main | Bet 45 | 10–69 | 45 | 578 | 0 | 363 | 348 | 3.657 | 0.00206700 |
| [RV-023](../benchmarks/v1/river/RV-023.json) | Main | Call | 45 | 45 | 594 | 0 | 110 | 99 | 2.155 | 0.00094050 |
| [RV-024](../benchmarks/v1/river/RV-024.json) | Main | Call | 150 | 150 | 2,584 | 0 | 362 | 351 | 3.772 | 0.00356700 |
| [RV-025](../benchmarks/v1/river/RV-025.json) | Pilot | Call | 150 | 150 | 2,581 | 2,432 | 503 | 492 | 4.143 | 0.00255765 |

## Reproduction

- The [v1 manifest](../benchmarks/v1/benchmark-manifest.json) identifies the 100 positions. PokerKit independently verified the game state and legal limits of each. The SHA-256 digest of the compact, key-sorted manifest is `fb86d05a14ced8d05153f41b965157026ee473e50423fa9f902f443215126d23`.
- Both batches used `gpt-5.4-mini-2026-03-17` with [the same prompt](../prompts/poker_decision_v1.txt) and [configuration](../configs/openai_pilot.json). Reasoning effort was low, the output allowance was 2,048 tokens and the socket timeout was 60 seconds. Only the validated player view, including all visible raw match history, accompanied the instructions.
- The [runner](../scripts/run_openai_technical.py) matches each saved input to the frozen digest and rechecks replies against the [response schema](../schemas/action-response.schema.json) and [chip rules](../scripts/validate_action.py). The [scorer](../scripts/score_technical.py) groups results by street and batch. It uses the first model reply for correctness, even if a later reply would pass.
- [Download the JSON](openai_technical_v1.json) to reproduce totals or compare by ID. Run `python -m unittest tests.test_technical_scoring` to check the published decisions offline. See the [client guide](../docs/openai-client.md#full-technical-evaluation) for rehearsal and regeneration from the two private journals.

The [strategy evaluation](https://linear.app/gavin-zhao/issue/ALLIN-89) and [paired matches](https://linear.app/gavin-zhao/issue/ALLIN-94) will measure decision quality and competitive performance separately.

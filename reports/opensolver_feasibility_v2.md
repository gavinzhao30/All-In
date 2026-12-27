# OpenSolver feasibility for 5,000 strategic decisions

[ALLIN-90](https://linear.app/gavin-zhao/issue/ALLIN-90) · [Configuration](../configs/opensolver.json) · [Reproduction guide](../docs/solver-integration.md)

**The tested cases fit this computer and met their numerical targets.** The 100 BB flop reference took about 5½ minutes. Its separate exact-size check took about 7 minutes 21 seconds. Reuse each solved tree across several hands and betting lines. Before freezing 5,000 decisions, measure throughput on a wider set of boards and stack depths.

This is an offline solver validation. There were no model calls or OpenAI charges. [ALLIN-91](https://linear.app/gavin-zhao/issue/ALLIN-91) will generate the held-out set. Exclude these development positions and close variants from that set.

## Planned distribution

The proposed allocation gives equal weight to five starting effective stacks. The effective stack is the smaller of the two starting stacks. Report results separately for each depth to show where the model struggles. An aggregate with these weights measures performance across depths equally. Player traffic may follow a different distribution.

| Effective stack | Positions planned | Preflop estimate (MiB) | Measured peak (MiB) | Tests completed |
| ---: | ---: | ---: | ---: | --- |
| 12.5 BB | 1,000 | 287 | 347.2 | Preflop and flop |
| 25 BB | 1,000 | 457 | — | Memory estimate and PokerKit replay |
| 50 BB | 1,000 | 881 | — | Memory estimate and PokerKit replay |
| 100 BB | 1,000 | 1,549 | 1,630.9 | All four streets |
| 200 BB | 1,000 | 2,122 | — | Memory estimate and PokerKit replay |
| **Total** | **5,000** | | | |

All five preflop estimates fit the 8 GiB tree budget on the Windows 11 machine with 32 GB of RAM and an Intel Core Ultra 9 386H. OpenSolver 0.1.0 used 12 threads. Peak memory is the solver process working set. Estimates cover the tree only. The estimates at 25, 50 and 200 BB do not establish convergence or runtime.

## What was solved

Each setup is heads-up no-limit cash with 50/100 blinds, equal starting stacks, no ante and no rake. One BB is 100 chips. The button posts the small blind. The preflop target is 0.2 BB per 100 hands, equivalent here to 0.2 chip per hand. The postflop target is 0.2% of the root pot, or 1 chip for the 500-chip pots tested.

| Starting street | Last street with betting | Key assumption |
| --- | --- | --- |
| Preflop | Flop | 100 weighted representative flops. Turn and river check through. |
| Flop | Turn | River cards count at showdown. There are no river bets. |
| Turn | River | River betting is included. |
| River | River | No remaining community cards. |

The preflop tree includes limps, opens to 2, 2.5 and 3 BB, isolation raises to 3, 4 and 5 BB, three-bets to 3×, 4× and 5×, four-bets to 2.2×, 2.5× and 3×, and five-bets to 2×. Shoves are available and further raises are all-in. Postflop decision streets offer 25%, 33%, 50%, 66%, 75%, 100%, 125%, 150% and 200% pot bets, one sized raise to 2.5×, 3× or 4×, and shoves. Later betting streets offer 50%, 100% or all-in bets, with all-in raises. Chips and remaining stacks constrain these sizes.

Postflop hands follow a button open to 250 and a big blind call. Both ranges come from the solved preflop line. Preceding postflop streets check through in the turn and river examples. The examples reuse preflop ranges without updating for those checks. This limits how closely the examples represent play after observed postflop actions.

## Measured performance

| Stack | Street | Reported exploitability (chips) | Target (chips) | CPU seconds | Elapsed seconds | Peak MiB | Hand and node groups |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 BB | Preflop | 0.190 | 0.2 | 7,860.45 | — | 1,630.9 | 488 |
| 100 BB | Flop | 0.985 | 1 | 3,735.28 | 334.35 | 497.6 | 1,757 |
| 100 BB | Turn | 0.975 | 1 | 178.03 | 15.58 | 431.9 | 2,701 |
| 100 BB | River | 0.832 | 1 | 0.42 | 0.48 | 8.8 | 2,595 |
| 12.5 BB | Preflop | 0.193 | 0.2 | 247.03 | 22.47 | 347.2 | — |
| 12.5 BB | Flop | 0.958 | 1 | 198.28 | 28.19 | 131.1 | 397 |

CPU time sums work across threads. Elapsed time includes setup and extraction. The 100 BB estimates count three decision nodes per street and merge interchangeable suits within each node. The short-stack flop counts one node. These groups include hands with very low reach and many correlated examples. They cannot be counted as unique, representative benchmark positions.

### How much does the betting line matter?

OpenSolver estimated the following tree sizes in MiB for the fixed example boards using the actual preflop ranges. A figure below 1 MiB still requires memory for the process.

| Stack | Preflop line | Flop | Turn | River |
| --- | --- | ---: | ---: | ---: |
| 100 BB | Limp, check | 410 | 329 | 1 |
| 100 BB | 2 BB, call | 511 | 423 | 1 |
| 100 BB | 2.5 BB, call | 470 | 392 | 1 |
| 100 BB | 3 BB, call | 438 | 366 | 1 |
| 100 BB | 2.5 BB, 10 BB, call | 169 | 137 | <1 |
| 100 BB | 2.5 BB, 10 BB, 25 BB, call | 24 | 16 | <1 |
| 12.5 BB | Limp, check | 228 | 165 | 1 |
| 12.5 BB | 2.5 BB, call | 102 | 66 | <1 |

The actual 100 BB single-raised flop used 497.6 MiB at peak. OpenSolver combines forced checkdowns into expected showdown values to avoid storing redundant river branches. At the same starting depth, reraised pots leave less room for further bets and often have narrower ranges.

## Twelve example decisions at 100 BB

Each row shows the most frequent action type after summing its sizes and the hand EV across all actions from the root of the current tree. Amounts in the action column are chips. A high action frequency measures the solver's strategy under this abstraction.

| Street | Hand | Action so far on this street | Leading action | Hand EV (BB) |
| --- | --- | --- | --- | ---: |
| Preflop | As Ah | Blinds posted | Raise 92.42% | 6.97 |
| Preflop | 7c 2d | Open to 250 | Fold 100% | −1.00 |
| Preflop | Ks Kh | 250, raise to 1,000 | Raise 100% | 20.02 |
| Flop | 7d 7c | First to act | Check 99.98% | 14.00 |
| Flop | As Ks | Check | Bet 82.94% | 5.61 |
| Flop | Th 9h | Bet 250 | Call 73.44% | 1.56 |
| Turn | 6s 6c | First to act | Check 99.18% | 11.42 |
| Turn | As 5s | Check | Bet 74.26% | 3.47 |
| Turn | Kd Qd | Bet 250 | Raise 73.84% | 6.82 |
| River | 3d 3c | First to act | Check 71.06% | 9.42 |
| River | Ac Qc | Bet 250 | Raise 71.12% | 5.22 |
| River | Ah Ad | Shove 9,750 | Call 100% | 102.50 |

The flop board was Qs 8d 7s. The separate turn board was Kh 9s 4s 6d. The river board was As Jd 8c 6s 3h. PokerKit replay and OpenSolver agreed on each actor, board, pot, commitments, effective stack and legal action types. Frequencies sum to one within 0.0001. The audit also rebuilt both players’ preflop weights from the action probabilities.

An independent PokerKit enumeration verified **1,694 river call EVs** against the opposing ranges. The maximum absolute difference was **0.002 chip** against a 0.02-chip tolerance. For example, Ah Ad always wins the final 20,000-chip pot on this board, giving 20,000 − 9,750 = 10,250 chips from calling.

## EV loss and interpolation

Preferred action accuracy and solver-supported action rate both aggregate sizes. EV loss also considers the amount. Subtract the chosen EV from the best available EV in the same tree. Report the result in BB and as a percentage of the current pot. A legal bet outside the listed size interval has no interpolated EV. Report missing values and coverage separately.

For each amount below, compare linear interpolation between neighboring bets with a separate solve that includes the exact bet. Both use the same cards, ranges, precision and betting horizon. A new size can change the equilibrium, so these differences capture both interpolation and the response to the new option. The checks do not remove any mixed decisions.

| Street | Added bet (chips) | Hand comparisons | Mean absolute action EV difference (BB) | Mean absolute loss difference (BB) | Largest loss difference (BB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Flop | 300 | 981 | 0.0171 | 0.0168 | 0.1493 |
| Turn | 300 | 943 | 0.0328 | 0.0316 | 0.1775 |
| River | 145 | 901 | 0.0234 | 0.0229 | 0.2538 |
| River | 300 | 901 | 0.0174 | 0.0179 | 0.0894 |
| River | 575 | 901 | 0.0394 | 0.0383 | 0.3243 |

Across 4,627 hand and size comparisons, the mean absolute difference in EV loss was **0.0254 BB**. The largest difference was **0.3243 BB**. The same river hands appear in three rows. These are observations from a few boards, so report interpolated results separately and avoid inferring precision from the sample size alone.

For 6s 6c on the turn, the 250- and 330-chip bets returned 1,113.75 and 1,125.53 chips. Interpolating a 300-chip bet gives 1,121.11 chips. Checking returned 1,142.36, so estimated loss was **0.2125 BB**, or **4.25%** of the 500-chip pot. With 300 explicitly available, direct loss was **0.2025 BB**. These tests cover opening bets. Off-grid raises and other boards still need separate validation before assuming the same accuracy.

## Scaling to 5,000

As a planning example, taking 25 decisions from each of 50 different flop trees would supply 1,250 flop decisions. At the two measured flop times that work would take roughly 24 minutes or 4.6 hours sequentially. Neither scenario predicts the full benchmark runtime. Starting stack, range, board, number of distinct lines and precision all affect the cost.

For ALLIN-91, solve preflop once per effective stack, measure varied boards at each depth and cap how many related positions come from a single tree. Verify coverage of both seats, all five action types and mixed decisions. Keep raw reference data separate from player inputs. Report how many decisions have direct, interpolated or unavailable EVs.

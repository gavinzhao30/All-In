# GPT-6.2 Sol vs. OpenSolver · Strategic evaluation v1

**GPT-6.2 Sol with medium reasoning chose a solver-supported action on 4,323 of 5,000 decisions (86.46%).** Every first reply was legal. Mean expected value (EV) loss was **1.369 big blinds (BB)** per covered decision, or **2.293% of the current pot**. Total metered cost was **$8.412450**.

[Results by street and depth](#results-by-street-and-depth) · [Disagreements](#where-sol-disagreed) · [EV coverage](#ev-loss-and-coverage) · [Configuration](#configuration) · [Cost](#cost-and-latency) · [Reproduction](#reproduce-the-results) · [Aggregate JSON](openai_strategic_v1.json)

## What the scores mean

| Measure | Result | How to read it |
| --- | ---: | --- |
| Preferred action accuracy | **3,804 / 5,000 · 76.08%** | Sol chose a most frequent action type after combining the solver’s sizes. |
| Solver-supported action rate | **4,323 / 5,000 · 86.46%** | Includes every preferred choice plus 519 other choices with at least 5% solver frequency. |
| Mean EV loss | **1.369 BB · 2.293% of pot** | Best available solver EV minus EV of Sol’s actual choice, including the size. Lower is better. |
| EV coverage | **4,890 / 5,000 · 97.80%** | 4,428 direct values and 462 interpolations. The other 110 decisions still count toward both action metrics. |
| Legal first replies | **5,000 / 5,000** | No invalid replies, exclusions or missing positions. The evaluated and legal denominators coincide. |

These are decisions in isolation. A model can choose an action that the solver rarely takes yet lose very little EV. Conversely, a bet can earn full action credit while losing EV because of its size. The [paired match evaluation](https://linear.app/gavin-zhao/issue/ALLIN-94) will measure realized profit against fixed opponents. This test cannot predict a win rate in BB per 100 hands.

## Results by street and depth

Every decision has equal weight. Action percentages use all decisions in the row. EV statistics use only the direct and interpolated decisions in that row. P95 is the nearest-rank 95th percentile. Each percentage loss divides by the pot before acting, then the report averages those percentages.

| Street | Decisions | Preferred | Supported | Direct | Interpolated | Missing | Mean BB | P95 BB | Mean % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 1,250 | 1,017 (81.36%) | 1,098 (87.84%) | 1,218 | 29 | 3 | 0.540 | 3.012 | 0.881% |
| Flop | 1,250 | 958 (76.64%) | 1,095 (87.60%) | 1,074 | 128 | 48 | 1.887 | 2.408 | 2.608% |
| Turn | 1,250 | 913 (73.04%) | 1,085 (86.80%) | 1,066 | 158 | 26 | 1.382 | 3.723 | 2.264% |
| River | 1,250 | 916 (73.28%) | 1,045 (83.60%) | 1,070 | 147 | 33 | 1.693 | 6.007 | 3.460% |

**Preflop had the highest agreement.** The river had the lowest support rate and the highest mean loss relative to pot. Flop mean loss in BB was higher, even though its P95 was lower. A few very large losses pull up the mean.

| Starting BB | Decisions | Preferred | Supported | Direct | Interpolated | Missing | Mean BB | P95 BB | Mean % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 12.5 BB | 1,000 | 773 (77.30%) | 880 (88.00%) | 930 | 62 | 8 | 0.231 | 0.617 | 2.004% |
| 25 BB | 1,000 | 770 (77.00%) | 882 (88.20%) | 895 | 81 | 24 | 0.326 | 1.441 | 1.870% |
| 50 BB | 1,000 | 757 (75.70%) | 837 (83.70%) | 908 | 62 | 30 | 0.947 | 4.764 | 2.124% |
| 100 BB | 1,000 | 764 (76.40%) | 871 (87.10%) | 858 | 119 | 23 | 1.758 | 5.107 | 2.370% |
| 200 BB | 1,000 | 740 (74.00%) | 853 (85.30%) | 837 | 138 | 25 | 3.599 | 11.484 | 3.103% |

**Losses grew with stack depth.** Preferred accuracy changed by only 3.3 percentage points between 12.5 BB and 200 BB, but mean loss rose from 0.231 to 3.599 BB. Larger stacks allow much larger losses in chips. Pot-relative loss also rose between those endpoints.

| Situation | Decisions | Preferred | Supported | Direct | Interpolated | Missing | Mean BB | P95 BB | Mean % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Button | 2,500 | 1,913 (76.52%) | 2,167 (86.68%) | 2,207 | 234 | 59 | 1.171 | 3.530 | 2.287% |
| Big blind | 2,500 | 1,891 (75.64%) | 2,156 (86.24%) | 2,221 | 228 | 51 | 1.565 | 3.925 | 2.300% |
| Calling would be all-in | 1,365 | 1,213 (88.86%) | 1,288 (94.36%) | 1,365 | 0 | 0 | 3.100 | 10.091 | 2.625% |
| Sol went all-in | 1,543 | 1,416 (91.77%) | 1,470 (95.27%) | 1,543 | 0 | 0 | 1.901 | 1.748 | 1.596% |

Only the first two rows split the sample by seat. The last two overlap with each other and with both seats. An all-in can be a call, bet or raise. The [JSON](openai_strategic_v1.json) also breaks down decisions by hand category and Sol’s chosen action.

## Where Sol disagreed

The reference group is the solver’s most frequent action type. When two types are equally frequent, the first maximum in solver order determines the row. The scorer accepts every type within 0.0001 of the maximum.

| Reference | Decisions | Preferred | Supported | Direct | Interpolated | Missing | Mean BB | P95 BB | Mean % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fold | 1,081 | 1,041 (96.30%) | 1,058 (97.87%) | 1,081 | 0 | 0 | 1.113 | 0.160 | 0.882% |
| Check | 399 | 219 (54.89%) | 315 (78.95%) | 337 | 59 | 3 | 0.324 | 1.683 | 1.258% |
| Call | 1,770 | 1,273 (71.92%) | 1,480 (83.62%) | 1,686 | 36 | 48 | 2.171 | 7.140 | 2.776% |
| Bet | 847 | 678 (80.05%) | 748 (88.31%) | 593 | 233 | 21 | 0.524 | 1.778 | 1.354% |
| Raise | 903 | 593 (65.67%) | 722 (79.96%) | 731 | 134 | 38 | 1.375 | 7.557 | 4.468% |

### Action counts

Read across each row to see what Sol chose. Four choices outside the diagonal received preferred credit under the tie rule.

| Reference ↓ / Sol → | Fold | Check | Call | Bet | Raise | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fold | 1,039 | 0 | 40 | 0 | 2 | 1,081 |
| Check | 0 | 219 | 0 | 180 | 0 | 399 |
| Call | 324 | 0 | 1,272 | 0 | 174 | 1,770 |
| Bet | 0 | 170 | 0 | 677 | 0 | 847 |
| Raise | 73 | 2 | 235 | 0 | 593 | 903 |
| **Total** | **1,436** | **391** | **1,547** | **857** | **769** | **5,000** |

* **Folding instead of calling** was the largest disagreement. Sol folded 324 times in the call group. Of those folds, 186 fell below the support threshold. The rest were meaningful alternatives.
* **Calling instead of raising** happened 235 times. The solver gave 124 of those calls less than 5% support.
* **Checking versus betting** went both ways. Sol bet in 180 check-led decisions and checked in 170 bet-led decisions. The overall betting totals alone hide this difference.

These counts describe this particular mix of positions. They do not establish that a different playing style would win more in a match.

| Decision | Decisions | Preferred | Supported | Direct | Interpolated | Missing | Mean BB | P95 BB | Mean % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preferred | 3,804 | 3,804 (100.00%) | 3,804 (100.00%) | 3,378 | 367 | 59 | 0.861 | 0.363 | 1.031% |
| Supported alternative | 519 | 0 (0.00%) | 519 (100.00%) | 452 | 55 | 12 | 1.700 | 3.198 | 2.213% |
| Unsupported legal | 677 | 0 (0.00%) | 0 (0.00%) | 598 | 40 | 39 | 4.085 | 19.744 | 9.765% |

The 677 unsupported choices were all legal poker actions. Of the 638 with measurable EV, median loss was 1.008 BB. Among the 507 measurable supported alternatives it was only 0.016 BB.

### How individual decisions were checked

These examples summarize individual traces. The full records are available in the checked-in benchmark and run. The last row uses a test fixture because the live run had no invalid replies.

| Situation | Sol’s choice | Preferred | Supported | EV loss |
| --- | --- | --- | --- | --- |
| Flop, facing a bet | Call | Yes | Yes | Direct, 0 BB |
| River, raise preferred | Call | No | Yes | Direct, 0.017 BB (0.496% of pot) |
| Turn, call preferred | Fold | No | No | Direct, 1.331 BB (11.094% of pot) |
| Turn, check preferred | Bet 3,200 into 5,400 | No | Yes | Between 2,700 and 3,564 chips, 0.129 BB (0.238% of pot) |
| Flop, bet preferred | Bet below the smallest solver size | Yes | Yes | Unavailable |
| Synthetic preflop, facing the big blind | Check | No | No | Invalid, excluded from EV |

For the interpolated bet, the chosen amount is 500 chips into an 864-chip interval. The scorer adds 500/864 of the difference between the endpoint EVs to the lower endpoint EV. It compares the result with the best EV available at that same decision.

## EV loss and coverage

| Method | Decisions | Mean BB | Median BB | P95 BB | Mean % pot | Median % pot | P95 % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 4,428 | 1.478 | 0 | 4.314 | 2.264% | 0% | 11.089% |
| Linear interpolation | 462 | 0.320 | 0.067 | 1.489 | 2.570% | 0.682% | 10.146% |
| **Combined** | **4,890** | **1.369** | **0** | **3.702** | **2.293%** | **0%** | **11.076%** |

**All 110 uncovered sizes were below the solver’s smallest size** for the same action. They comprised 24 bets and 86 raises. No extrapolation, substitution or extra solve was used. The frozen tree remains identical for later comparisons. Missing values are concentrated among smaller wagers and could affect comparisons with models that choose different sizes. Compare coverage alongside mean loss.

The [interpolation validation](strategic_scoring_validation_v1.md#interpolation-checks) found mean absolute loss differences of 0.0254 BB for tested bets and 0.1175 BB for tested raises when compared with trees containing the exact size. Those probes covered selected situations, so neither value bounds the error on a new decision.

### Why the median is zero

Sol matched the best recorded EV on **3,040** covered decisions. At the other extreme, **131** decisions lost more than 10 BB each and accounted for **79.46%** of total measured BB loss. This is why the 1.369 BB mean can coexist with a zero median.

Before any Sol calls, [ALLIN-92](strategic_scoring_validation_v1.md#why-the-most-frequent-choice-can-lose-ev) identified 94 positions where the solver’s own most frequent choice lost more than 10 BB against its highest recorded EV. Its convergence target applies to a whole tree. Rarely reached decisions can still have large differences. These 94 positions were selected from the solver alone, independently of Sol’s results.

| Sample | Decisions | Preferred | Supported | Direct | Interpolated | Missing | Mean BB | P95 BB | Mean % pot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full benchmark | 5,000 | 3,804 (76.08%) | 4,323 (86.46%) | 4,428 | 462 | 110 | 1.369 | 3.702 | 2.293% |
| Flagged subset | 94 | 43 (45.74%) | 87 (92.55%) | 92 | 0 | 2 | 33.564 | 155.253 | 25.397% |
| Other positions | 4,906 | 3,761 (76.66%) | 4,236 (86.34%) | 4,336 | 462 | 108 | 0.751 | 3.040 | 1.850% |

The 92 covered flagged decisions contributed **46.14%** of Sol’s total measured BB loss. Removing the preidentified subset lowers the mean to 0.751 BB on 4,798 covered decisions. This is a sensitivity check only. **All 5,000 decisions remain in the primary benchmark.**

## Configuration

### Model and benchmark

| Setting | Value |
| --- | --- |
| Model requested and returned | [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · `gpt-6.2-sol` · medium reasoning |
| Generation | Responses API, standard service, 2,048 maximum output tokens including reasoning, truncation disabled, `store=false` |
| Instructions | [poker_decision_v1](../prompts/poker_decision_v1.txt), shared with the technical evaluation. Choose one independent action with a whole-chip street total for bets and raises. |
| Visible information | Own hole cards, board, stacks, roles, commitments, pot, blinds, legal actions and sizes, current action history and full visible match history |
| Held back | Opponent hole cards, future cards, IDs, ranges, derived statistics, solver strategies, values and other answers |
| Sampling | 155 trees, 5 depths × 4 streets × 250 decisions. Each cell has 125 button and 125 big blind decisions. Seed 9105000. |
| Collection | First 100 IDs with four workers, then 4,900 with 20 workers. One scored reply per ID, no corrections to a returned move. |
| Comparability | [Technical v1](openai_technical_v1.md) uses the same GPT-6.2 Sol model, medium reasoning and decision prompt. Its 100 decisions have their own cost and pass rate. |

All cases start on hand one. Earlier match history is therefore empty. The benchmark cannot measure opponent adaptation. The 1,250 flop decisions share 50 distinct flops. Positions can share a tree, board or betting line. Equal weighting across depths and streets serves coverage and does not reproduce the frequency of these situations in cash games.

### OpenSolver

| Setting | Frozen value |
| --- | --- |
| Version and game | OpenSolver 0.1.0, heads-up no-limit cash, equal stacks, 50/100 chips, no rake or ante |
| Starting stacks | 12.5, 25, 50, 100 and 200 BB, 1,000 decisions each |
| Ranges | All combinations initially, then solved ranges conditioned on earlier actions and card removal |
| Convergence targets | Preflop 0.2 BB per 100 hands, postflop 0.2% of the street’s starting pot |
| Preflop tree | 100 weighted flops. Betting through the flop. Open to 2, 2.5 or 3 BB, isolate to 3, 4 or 5 BB. Three-bet 3×, 4× or 5×, four-bet 2.2×, 2.5× or 3×, five-bet 2×. All-in included. |
| Current postflop street | Bets of 25%, 33%, 50%, 66%, 75%, 100%, 125%, 150% or 200% pot. Raises to 2.5×, 3× or 4×. All-in included. At most one non-all-in raise. |
| Later streets | Half-pot, pot or all-in bets, all-in raises. Flop solves allow betting through turn. Turn solves include river betting. River solves end on the river. |
| Model sizing | Any legal amount. A bet or raise specifies the player’s total contribution on this street, including earlier chips. |

The [benchmark report](strategic_benchmark_v1.md) documents sampling and independent checks. The [solver configuration](../configs/opensolver.json), [manifest](../benchmarks/strategic/v1/manifest.json) and [scoring rules](../configs/strategic_scoring_v1.json) identify the exact reference set. All EV comparisons use one tree per decision. The finite action menus and limited lookahead make the results conditional on this configuration.

## Cost and latency

| Phase | Replies | Input tokens | Output tokens | Of which reasoning | Mean seconds | Median seconds | P95 seconds | Metered USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Checkpoint | 100 | 53,298 | 6,620 | 5,489 | 2.213 | 1.824 | 4.697 | $0.172796 |
| Remaining | 4,900 | 2,601,742 | 303,617 | 247,892 | 1.966 | 1.357 | 4.505 | $8.239654 |
| **Combined** | **5,000** | **2,655,040** | **310,237** | **253,381** | **1.971** | **1.362** | **4.527** | **$8.412450** |

The checkpoint included five positions per street and depth combination. All 100 were legal, 74 preferred, 88 supported and 98 EV-covered. Its cost projected to $8.6398 for the full set. The same 100 replies were reused and counted once. Latencies measure individual requests during concurrent collection.

| Street | Input tokens | Output tokens | Mean seconds | Metered USD |
| --- | ---: | ---: | ---: | ---: |
| Preflop | 606,541 | 44,185 | 1.550 | $1.654932 |
| Flop | 647,305 | 59,357 | 1.764 | $1.888180 |
| Turn | 683,533 | 89,749 | 2.114 | $2.264556 |
| River | 717,661 | 116,946 | 2.456 | $2.604782 |

At the [recorded rates](../configs/openai_strategic_v1.json), USD per million tokens was $2 for uncached input, $0.10 for cached input and $10 for output. There were zero cached tokens. Reasoning tokens are already in the output count. The total is `(2,655,040 × 2 + 310,237 × 10) / 1,000,000`, about **$0.00168249 per decision**. This estimates the cost of metered replies. The account ledger determines final billing.

## Reproduce the results

The [aggregate JSON](openai_strategic_v1.json) contains all denominators, method-specific loss distributions, action counts, hashes and usage. Git tracks the frozen benchmark, original live decision journals, checkpoint, plan and individual scores. Use these files only for evaluation.

1. Activate the [project environment](../README.md#quick-start). The frozen manifest, inputs and references are checked in under `runs/strategic-v1/` and the original plan, checkpoint and 100 decision journals are under `runs/openai-strategic-v1/live/`.
2. Run the [offline report](../scripts/report_openai_strategic.py) from the repository root. It writes a local `summary.json` and refreshes `scores.jsonl`. The second command checks the full aggregate against the published JSON.

```sh
python -m scripts.report_openai_strategic
python -c "import json,pathlib as p,sys; read=lambda path: json.loads(p.Path(path).read_text(encoding='utf-8')); sys.exit(read('runs/openai-strategic-v1/live/summary.json') != read('reports/openai_strategic_v1.json'))"
```

3. To export the verified aggregate again, use `python -m scripts.report_openai_strategic --publish`. All report commands work offline. Run `python -m unittest tests.test_openai_strategic` for the [fixture tests](../tests/test_openai_strategic.py) on a clean checkout without any private records.
4. For Qwen, supply the same player inputs and save the checkpoint’s own first responses in the [compact reply format](../docs/strategic-scoring.md). Run `python -m scripts.score_strategic runs/qwen.jsonl --name qwen` against the same held-out cases. No OpenAI calls or solver reruns are needed.

### Verification performed

* The [collector](../scripts/run_openai_strategic.py) froze IDs, model settings, prompt, solver and scoring hashes and the 94 diagnostic IDs before collection. The replay checked every recorded request against the exact player input and verified all 5,000 unique response IDs, returned model names, legal moves and chip amounts.
* A second calculation grouped frequencies, recomputed EVs using the surrounding sizes and checked both units, counts and missing values. Per-reply costs agreed with aggregate token arithmetic. Replaying the same replies through the model-independent compact path reproduced every score.
* The frozen plan SHA-256 is `4d71b715ba776702a8e4d18ed15aef7716b264148dc86a795cad06b124b37a74`. The [JSON](openai_strategic_v1.json) also records the ordered score digest and the separate input and reference hashes. The API returned a model alias. Saved replies are the reproducible record. Future live generations can change.

### Collecting replies

To rehearse with the frozen benchmark, run `python -m scripts.run_openai_strategic` and then `python -m scripts.report_openai_strategic --mock`. Mock files are separate from live files.

**Paid execution only.** With the [local API setup](../docs/openai-client.md#settings-and-live-access), these commands reproduce the original collection schedule.

```sh
python -m scripts.run_openai_strategic --live --pilot-only --workers 4
python -m scripts.run_openai_strategic --live --workers 20
```

The [live configuration](../configs/openai_strategic_v1.json) is uncapped. A fresh directory can incur the cost of a new run. Resume with the same directory and settings. The collector reuses completed IDs and retries transient failures with unchanged input. A request with a start record and no result requires reconciliation before resuming. Never replace an actual first reply to improve its score.

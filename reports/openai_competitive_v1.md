# GPT-6.2 Sol vs. Slumbot · Competitive evaluation v1

**GPT-6.2 Sol lost 675.73 big blinds (BB) over 5,000 hands against Slumbot, averaging −13.51 BB per 100 hands.** The 95% confidence interval spans **−44.42 to +16.03 BB/100**. The sample leaves both a long-run loss and a long-run profit plausible against this opponent.

[Results](#results) · [Where the chips went](#where-the-chips-went) · [Betting patterns](#betting-patterns) · [Example hands](#example-hands) · [Match design](#match-design) · [API costs](#api-costs) · [Reproduction](#reproduction)

| Question | Finding |
| --- | --- |
| Did the match reach its target? | All 100 sessions completed 50 hands each. All 5,000 settlements matched the server totals. |
| Where did the loss come from? | Sol gained 1,309.50 BB at showdown and lost 1,985.23 BB in hands that ended with a fold. |
| What stood out in the betting? | Slumbot raised 80 of Sol’s 522 river bets. Sol raised 6 of Slumbot’s 524. |
| How much did the run cost? | Account credits fell by **$208.58** over the reporting period. The local estimate of **$169.52** omitted cache-write pricing. The [cost reconciliation](#api-costs) explains the difference and the limits of attribution. |

[Combined match records](../runs/openai-competitive-v1/) · [Audited results in JSON](openai_competitive_v1.json) · [Match protocol](../docs/slumbot-protocol.md)

## Results

| Seat | Hands | Net chips | Net BB | BB/100 | 95% interval, BB/100 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Overall** | **5,000** | **−67,573** | **−675.73** | **−13.51** | **−44.42 to +16.03** |
| Button / small blind | 2,498 | −40,588 | −405.88 | −16.25 | −57.27 to +22.56 |
| Big blind | 2,502 | −26,985 | −269.85 | −10.79 | −50.55 to +31.78 |

Sol won 2,139 hands (42.78%), lost 2,798 (55.96%) and split 63 (1.26%). Win rate in BB/100 weights each result by the chips won or lost. A 200 BB win offsets 200 losses of one big blind each.

The button posts the small blind and acts first before the flop. The big blind acts first after the flop. Seat rates use the actual number of hands dealt in each seat. The estimates differ by 5.46 BB/100, small relative to the uncertainty in either rate.

![Win rates by seat with 95% confidence intervals](figures/slumbot-seats.png)

### How the match unfolded

Sol lost 1,096.70 BB in the first 2,500 hands and won 420.97 BB in the second 2,500. Cumulative winnings reached their low of −1,134.90 BB at hand 2,508. Sol recovered 459.17 BB from there to the end. The horizontal axis follows deals in order across all sessions.

![Cumulative winnings through all 5,000 hands](figures/slumbot-cumulative.png)

Sol finished ahead in 42 sessions and behind in 58. The mean session lost 6.76 BB and the median lost 12.50 BB. Session 44 had the largest loss (−310.35 BB) and session 71 had the largest gain (+316.50 BB). The model started every session with empty history, so the second-half recovery gives little evidence about learning across sessions.

![Distribution of net winnings across 100 sessions](figures/slumbot-sessions.png)

## Where the chips went

### How hands ended

Each row counts a hand once and credits its **entire net result** to the way it ended. For example, a river fold includes chips invested preflop, on the flop and on the turn. In the first four rows, a win means Slumbot folded and a loss means Sol folded.

| Ending | Hands | Sol wins | Sol losses | Splits | Net BB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Preflop fold | 1,818 | 720 | 1,098 | 0 | −539.75 |
| Flop fold | 1,033 | 395 | 638 | 0 | −487.35 |
| Turn fold | 611 | 293 | 318 | 0 | −67.14 |
| River fold | 540 | 215 | 325 | 0 | −890.99 |
| Showdown | 998 | 516 | 419 | 63 | +1,309.50 |
| **Total** | **5,000** | **2,139** | **2,798** | **63** | **−675.73** |

River folds accounted for the largest loss among these groups. Sol won 1,387.30 BB when Slumbot folded on the river and lost 2,278.29 BB when Sol folded there. Assessing whether a specific fold was profitable requires estimating what Sol could win by continuing against Slumbot’s possible holdings. The ledger shows only the outcome of the action taken.

### Final pot size

The final pot includes both players’ matched chips after returning any unmatched bet. A 400 BB pot puts both players’ full 200 BB stacks at risk.

| Final pot in BB | Hands | Wins | Losses | Splits | Net BB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Under 5 | 2,761 | 1,117 | 1,631 | 13 | −669.75 |
| 5 to under 20 | 1,758 | 781 | 944 | 33 | −729.38 |
| 20 to under 50 | 385 | 184 | 190 | 11 | −61.95 |
| 50 to under 100 | 58 | 38 | 18 | 2 | +632.35 |
| 100 to under 400 | 31 | 17 | 13 | 1 | +153.00 |
| 400 | 7 | 2 | 2 | 3 | 0.00 |

Sol lost **1,399.13 BB in the 4,519 pots below 20 BB**. Just 96 pots reached 50 BB or more, yet those hands earned **785.35 BB**. The seven full-stack showdowns broke even. A single 200 BB win or loss contributes 4 BB/100 to the overall result, which helps explain the wide confidence interval.

## Betting patterns

These counts describe what happened in this match. Starting hands, board cards, position, bet sizes and earlier actions affect which decisions each player faces. The same hand can appear in several analyses below.

### Preflop

| First action on the button | Sol · 2,498 hands | Slumbot · 2,502 hands |
| --- | ---: | ---: |
| Raise | 1,759 (70.42%) | 2,247 (89.81%) |
| Call the big blind, also called a limp | 397 (15.89%) | 0 (0.00%) |
| Fold | 342 (13.69%) | 255 (10.19%) |

Slumbot opened to 2 BB on every raise. Sol most often opened to 2.5 BB (1,027 hands) or 2 BB (586). Together these sizes accounted for 91.70% of Sol’s opening raises. The remaining opens ranged from 2.25 to 3.5 BB.

| Big blind facing an opening raise | Opportunities | Fold | Call | Re-raise (3-bet) |
| --- | ---: | ---: | ---: | ---: |
| Sol | 2,247 | 362 (16.11%) | 1,463 (65.11%) | 422 (18.78%) |
| Slumbot | 1,759 | 232 (13.19%) | 1,141 (64.87%) | 386 (21.94%) |

When Slumbot re-raised Sol’s open, Sol folded 215 times, called 151 times and raised again 20 times. Those 386 hands cost Sol **1,171.00 BB** in total. When Sol re-raised Slumbot’s open, Slumbot folded 221 times, called 161 times and raised again 40 times. Sol earned **775.35 BB** across those 422 hands. These totals include later betting and any subsequent raises.

### Responses to the first bet on each postflop street

Each row uses the number of bets faced by the responding player. A check followed by a raise counts as a raise. Subsequent re-raises fall outside this table.

| Street | Responding player | Bets faced | Fold | Call | Raise |
| --- | --- | ---: | ---: | ---: | ---: |
| Flop | Sol | 1,057 | 567 | 427 | 63 (5.96%) |
| Flop | Slumbot | 933 | 364 | 465 | 104 (11.15%) |
| Turn | Sol | 588 | 290 | 280 | 18 (3.06%) |
| Turn | Slumbot | 688 | 284 | 359 | 45 (6.54%) |
| River | Sol | 524 | 262 | 256 | 6 (1.15%) |
| River | Slumbot | 522 | 211 | 231 | 80 (15.33%) |

The largest difference came on the river. Facing those 80 raises, Sol folded 62 times, called 17 times and re-raised once. Sol finished those hands with 8 wins, 71 losses and 1 split for **−892.75 BB**. This group overlaps the river-fold and showdown rows above. Its result alone cannot establish whether Sol bet too often, folded too often, or faced especially strong hands.

## Example hands

These three examples illustrate settlement and the information available at a decision. The hand IDs match line numbers in the [chronological ledger](../runs/openai-competitive-v1/hands.jsonl). All amounts below are in BB.

| Hand | Sol’s cards and position | Board | Action and outcome |
| --- | --- | --- | --- |
| 1,640 | A♦ 10♠ · button | K♠ J♠ 4♣ 9♣ K♦ | Sol called a preflop re-raise to 7.5, then bet 5 on the flop and 17.5 on the turn. Both bets were called. On the river Sol bet 50 and folded to a raise to 170. Sol lost **80**. Slumbot’s cards remained hidden. |
| 2,284 | 10♥ 10♣ · button | A♠ 10♦ 2♥ 8♣ Q♣ | Sol flopped three tens. On the river Sol bet 60, faced an all-in raise to 161 and called. Slumbot showed Q♥ Q♦ for three queens. Sol lost **200**. |
| 3,116 | 2♥ 2♦ · big blind | Q♥ 10♣ 2♠ K♥ K♦ | Sol flopped three twos and made a full house on the river. Sol checked and called Slumbot’s last 128. Slumbot showed A♦ J♦ for a straight. Sol won **200**. |

## Match design

| Setting | Value |
| --- | --- |
| Run | `slumbot-sol-v1`, December 28, 2026 at 09:35 to December 31 at 10:56 UTC |
| Rules | [slumbot_v1](../configs/slumbot_v1.json), two players, cash-game scoring, no rake deducted |
| Model | GPT-6.2 Sol (`gpt-6.2-sol`), medium reasoning, standard tier |
| Instructions | [poker_decision_v1](../prompts/poker_decision_v1.txt), maximum 2,048 output tokens |
| Opponent | Hosted Slumbot, heads-up no-limit Texas Hold’em. The server controls the cards and seat assignments. |
| Stakes | 50 / 100 chips, fresh 20,000-chip stacks per player every deal |
| Schedule | 100 sessions of 50 completed hands, 5,000 of 5,000 reached |
| Information | Own cards, visible board and actions, legal sizes, all completed public hands within the current session |
| Decisions | The model chooses the action and exact legal street total. PokerKit checks legality. |
| Stopping rule | Target set before reviewing aggregate winnings. The runner tracked a $215 spending limit using its local cost formula. |
| Completion | 5,000 unique hands, zero partial sessions, zero missing hand IDs and zero duplicate rows |

The [hand ledger](../runs/openai-competitive-v1/hands.jsonl) starts at hand 1 and ends at hand 5,000. The initial 50 hands are session one and count once. The original first 50 settlements, decision records and server messages match the beginning of the combined files byte for byte. Session two started with a fresh server connection. Each session clears model history, and the last hand of a session includes all 49 earlier visible hands. The model receives raw history without computed opponent statistics. Only disclosed showdown cards enter the opponent’s history.

The [decision client](../src/all_in/clients/decision.py) sends the current state and history as one JSON input. Sol receives its stack, the opponent’s visible stack, the pot, call cost and legal bet or raise bounds. It returns one action. For example, a raise to 750 chips after posting a 100-chip big blind adds 650 chips. A call that uses the last chips is still a call. The client supplies neither solver advice nor computed opponent tendencies.

### Scoring and uncertainty

The primary metric measures realized chip profit per 100 hands from Sol’s perspective. Slumbot’s reported winnings are checked against each settlement. Folds return unmatched chips, and a split contributes zero. Every settled deal counts, including 255 hands in which Slumbot folded before Sol had a decision.

**BB/100 = (−67,573 chips ÷ 100 chips per BB) × (100 ÷ 5,000 hands) = −13.5146.**

The [scorer](../src/all_in/slumbot/scoring.py) draws 100 whole sessions with replacement 10,000 times using seed 97098. Each draw recomputes the ratio of total winnings to total hands. The 2.5th and 97.5th percentiles give the interval. Sampling whole sessions preserves the shared history within each session. A separate calculation from ending stacks reproduced the three rates and interval endpoints.

The interval captures variation across the observed sessions. It cannot quantify how the result would change against other opponents, at other stack depths or with longer memory. The [strategic evaluation](openai_strategic_v1.md) measures agreement with OpenSolver and expected value loss on separate positions. Those scores and the realized profits here answer different questions.

### Comparing a future Qwen run

Use the same 200 BB starting stacks, 100 sessions of 50 hands, full visible history, instructions, legal-action checks and inclusion rules. Slumbot offers no documented seed for paired deals. Compare independent runs using **Qwen BB/100 minus Sol BB/100**. Resample whole sessions independently for each model and report the interval for the difference. A positive difference means Qwen earned more per 100 hands. Record the dates, model settings, actual seats and any changes to hosted play. [Comparison command](../docs/slumbot-protocol.md#run-and-score-a-match)

## Operational results

### Actions on completed hands

| Street | Check | Bet | Call | Raise | Fold | Decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 0 | 0 | 2,059 | 2,203 | 1,098 | 5,360 |
| Flop | 2,049 | 933 | 460 | 66 | 638 | 4,146 |
| Turn | 1,186 | 688 | 297 | 20 | 318 | 2,509 |
| River | 713 | 522 | 273 | 7 | 325 | 1,840 |
| **Total** | **3,948** | **2,143** | **3,089** | **2,296** | **2,379** | **13,855** |

Sol made 2.77 decisions per completed hand. The table counts every action, including repeated decisions on a street. The seventh river raise was a re-raise after Slumbot raised Sol’s bet. On Slumbot’s wire protocol, bets and raises share the same code, so the audited JSON combines them as 4,439 actions under `b`.

### Requests and runtime

| Measure | Observed |
| --- | ---: |
| Slumbot requests, including 5,005 deals and 13,863 actions | 18,868 |
| Decisions in completed hands | 13,855 |
| Decisions on five interrupted deals | 8 |
| Model requests including retries | 13,971 |
| Valid actions returned | 13,863 |
| Input tokens, including cached | 80,723,366 |
| Cached input tokens | 165,050 |
| Output tokens, including reasoning | 771,071 |
| Reasoning tokens | 614,912 |
| Median / mean request latency | 1.98 s / 6.47 s |
| Runner elapsed time | 42 h 34 min |

The model returned a valid action on 13,863 of 13,971 requests (99.23%). The 108 unsuccessful requests all recovered on retry. Every completed hand used the model’s own actions. The mean latency includes long delays during interruptions. Elapsed time sums the runner’s recorded intervals, including stalls, with gaps between process restarts excluded.

### How session history affected input volume

Average input grew from **494 tokens per request on hand 1** to **11,249 on hand 50**. Every decision repeated the session’s visible history. The last ten hands of each session used 33.55% of all recorded input tokens, compared with 5.32% for the first ten.

| Hand within each session | Requests with usage | Input tokens | Mean tokens per request |
| --- | ---: | ---: | ---: |
| 1–10 | 2,877 | 4,295,496 | 1,493 |
| 11–20 | 2,722 | 10,027,831 | 3,684 |
| 21–30 | 2,855 | 16,847,792 | 5,901 |
| 31–40 | 2,775 | 22,470,354 | 8,097 |
| 41–50 | 2,634 | 27,081,893 | 10,282 |

This table includes the eight decisions on interrupted deals at their original session positions. Only 165,050 of 80,723,366 input tokens (0.20%) came from cache reads. Each request bundled the changing game state and prior hands in a single message. Reusing a cached prefix requires an exact match through an eligible message boundary. [OpenAI prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)

## API costs

**The account owner reported a $208.58 drop in credits over the evaluation period.** The runner estimated $169.52 from the recorded token counts, leaving a **$39.06 difference**. The runner priced cache writes as ordinary input. The logs support cache writes as a likely explanation for most of the difference. Exact attribution requires the organization’s itemized billing data.

### What the runner recorded

| Item | USD |
| --- | ---: |
| Input including cache reads, with the ordinary rate applied to writes | $161.133137 |
| Output including reasoning | $7.710710 |
| Combined run, including $0.134256 for interrupted deals | **$168.843847** |
| Earlier excluded play during the schedule change | $0.672114 |
| **Local estimate including excluded play** | **$169.515961** |
| Account credit decrease during the period | $208.58 |
| **Difference from local estimate** | **$39.06** |

The [budget forecast](slumbot_budget_v1.md) used 2.58 decisions per hand from the first session. The full run averaged 2.77 on completed hands. The local estimate for the combined run averaged 3.38 cents per hand. Allocating the entire account decrease to this evaluation gives **4.17 cents per hand** and leaves **$6.42** of the $215 allocation. That calculation assumes all balance changes during the period came from this evaluation.

The [manifest](../runs/openai-competitive-v1/manifest.json) and [audit JSON](openai_competitive_v1.json) preserve the original calculation in `metered_usd` and `total_metered_usd`. The $7.755244 local reservation included $0.672114 of excluded play already counted above and $7.083130 set aside for uncertain requests. Adding that reserve to the observed balance decrease could double-count charges.

### Estimating the missing cache-write cost

| Per million tokens | Runner rate | Standard GPT-6.2 Sol rate |
| --- | ---: | ---: |
| Ordinary input | $2.00 | $2.00 |
| Cache read | $0.10 | $0.10 |
| 30-minute cache write | $2.00 | $2.50 |
| Output, including reasoning | $10.00 | $10.00 |

The difference is **$0.50 per million tokens written**. The [client](../src/all_in/clients/openai_client.py) saved input, cache-read, output and reasoning counts. It omitted `cache_write_tokens`, so the exact write volume is unavailable. Top-level instructions are outside the eligible prefix on Sol. [Model prices](https://developers.openai.com/api/docs/models/gpt-6.2-sol) · [Cache eligibility and billing](https://developers.openai.com/api/docs/guides/prompt-caching)

1. Across the combined run and earlier excluded play, the logs show 81,051,293 input tokens. On all 27 requests with cache reads, exactly 208 input tokens remained outside the read. Use 208 as an estimate of the tokens outside each cacheable prefix.
2. For each request, subtract 208 from input tokens. If the remainder reaches the 1,024-token minimum, subtract tokens already read from cache and assume the rest were written. This gives approximately 77.34 million tokens written and **$38.67** of additional cost.
3. Adding that estimate to $169.52 yields **$208.19**, about $0.39 below the reported decrease. Varying the assumed overhead from 150 to 250 tokens gives premiums of $39.08 to $38.38. This sensitivity check shows how the assumption affects the estimate.

Requests with missing usage and other account activity could also affect the difference. The reconciliation source is the organization’s daily **Cost data** export grouped by line item for December 28–31, 2026, UTC. [OpenAI export instructions](https://help.openai.com/en/articles/20001072-exporting-monthly-usage-details-from-the-api-usage-dashboard)

## Integrity and interruptions

The audit counts completed hands in the settlement ledger and records interrupted attempts in the message log. This explains why the JSON shows zero excluded ledger rows and five entries in `interrupted_deals`.

- **5,000 unique settlements** matched Slumbot’s signed winnings and available server counters. All 100 sessions reached 50 scored hands. Each saved model input was checked against the visible state and its hash, and each returned action was checked against the submitted move.
- **108 unsuccessful model requests** comprised 104 network errors, two timeouts and two HTTP 403 responses. The runner recovered on identical decision inputs. No fallback poker action was substituted.
- **Five deals lacked server confirmation** at slots 2,749, 2,924, 3,045, 3,062 and 3,217. Each time the runner paused, preserved the unresolved attempt, retired the server token and requested a fresh deal. Replacement decisions received distinct IDs. The [message log](../runs/openai-competitive-v1/messages.jsonl) records these attempts with `excluded_attempt`. Their outcomes are unknown. If interruptions correlate with the pot or game state, excluding them could bias the result.
- **The earlier schedule change** left 12 completed hands and one interrupted hand outside the agreed session length. The [excluded records](../runs/openai-competitive-v1/excluded/) retain their costs and original identifiers for audit. They contribute no observations to the 5,000-hand ledger.

## Reproduction

| File | What to check |
| --- | --- |
| [Run manifest](../runs/openai-competitive-v1/manifest.json) | Protocol, model, prompt hash, timestamps, usage, budget and stop reason |
| [Hand ledger](../runs/openai-competitive-v1/hands.jsonl) | One row per scored hand, with cards, actions, matched pot, ending stacks and net chips |
| [Slumbot messages](../runs/openai-competitive-v1/messages.jsonl) | Each deal or move, the server response and any interrupted attempt |
| [Decision journal](../runs/openai-competitive-v1/decisions.jsonl.gz) | Exact input, request attempts, raw replies, action validation, usage and latency |
| [Audit JSON](openai_competitive_v1.json) | Overall and seat scores, session totals in chips, bootstrap settings and operational counts |

Use `hand_id` to join the ledger and server messages, then `decision_id` and `attempt` to inspect a model request and its result. For example, hand 1,640 is hand 40 of session 33. Its last decision includes 39 completed hands plus the current action sequence.

From the repository root with Python 3.14, install the [protocol dependencies](../docs/slumbot-protocol.md#offline-adapter). All commands below run offline.

```sh
python -m scripts.score_slumbot runs/openai-competitive-v1/hands.jsonl --output runs/competitive-check
python -m scripts.describe_slumbot_match
python -m scripts.audit_slumbot_match runs/openai-competitive-v1 --output runs/competitive-check/audit.json
```

The [scorer](../scripts/score_slumbot.py) checks settlements and estimates win rates. The [descriptive analysis](../scripts/describe_slumbot_match.py) prints the hand, betting and input breakdowns and cache-write estimates. The [full audit](../scripts/audit_slumbot_match.py) reconstructs every decision, checks the action sequence, verifies the original cost formula and validates server totals. Compare its output with the [published JSON](openai_competitive_v1.json).

To regenerate the three figures with Matplotlib 3.11.2, run the following command.

```sh
python -m scripts.plot_slumbot reports/openai_competitive_v1.json runs/openai-competitive-v1/hands.jsonl reports/figures
```

# GPT-6.2 Sol against Slumbot

**Sol lost 675.73 big blinds over 5,000 hands, or 13.51 BB per 100 hands.** The 95% confidence interval runs from −44.42 to +16.03 BB/100. The sample shows a loss, but the interval spans zero. These hands leave the direction of Sol’s long-run edge against Slumbot uncertain.

[Combined dataset](../runs/openai-competitive-v1/) · [Machine-readable results](openai_competitive_v1.json) · [Protocol](../docs/slumbot-protocol.md) · [Reproduction](#reproduction)

## Results

| Seat | Hands | Net chips | Net BB | BB/100 | 95% interval, BB/100 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Overall** | **5,000** | **−67,573** | **−675.73** | **−13.51** | **−44.42 to +16.03** |
| Button / small blind | 2,498 | −40,588 | −405.88 | −16.25 | −57.27 to +22.56 |
| Big blind | 2,502 | −26,985 | −269.85 | −10.79 | −50.55 to +31.78 |

Sol won 2,139 hands, lost 2,798 and split 63. There were 998 showdowns. Each seat’s rate uses the actual number of hands dealt in that seat. The wide intervals make the observed seat difference hard to interpret.

![Win rates by seat with 95% confidence intervals](figures/slumbot-seats.png)

### How the match unfolded

Cumulative winnings reached a low of −1,134.90 BB at hand 2,508. Sol recovered 459.17 BB from there to the end. The horizontal axis follows deals in order across all sessions.

![Cumulative winnings through all 5,000 hands](figures/slumbot-cumulative.png)

Sol finished ahead in 42 sessions and behind in 58. The median session lost 12.50 BB. Individual session totals ranged from −310.35 to +316.50 BB, so a few large pots can materially affect the measured rate.

![Distribution of net winnings across 100 sessions](figures/slumbot-sessions.png)

## Match design

| Setting | Value |
| --- | --- |
| Dates | December 28–31, 2026, UTC |
| Model | GPT-6.2 Sol (`gpt-6.2-sol`), medium reasoning, standard tier |
| Instructions | [poker_decision_v1](../prompts/poker_decision_v1.txt), maximum 2,048 output tokens |
| Opponent | Hosted Slumbot, heads-up no-limit Texas Hold’em |
| Stakes | 50 / 100 chips, fresh 20,000-chip stacks per player every deal |
| Schedule | 100 sessions of 50 completed hands, 5,000 of 5,000 reached |
| Information | Own cards, visible board and actions, legal sizes, all completed public hands within the current session |
| Decisions | The model chooses the action and exact legal street total. PokerKit checks legality. |

The [hand ledger](../runs/openai-competitive-v1/hands.jsonl) starts at hand 1 and ends at hand 5,000. The initial 50 hands are session one and count once. The original first 50 settlements, decision records and server messages match the beginning of the combined files byte for byte. Session two started with a fresh server connection. Each session clears model history, and the last hand of a session includes all 49 earlier visible hands. The model receives raw history without computed opponent statistics. Only disclosed showdown cards enter the opponent’s history.

### Scoring and uncertainty

For each hand, divide the client’s signed net chip winnings by 100 chips per BB. Sum those values and multiply by 100 divided by the hand count. Folds return unmatched chips, and a split contributes zero. Only realized client winnings enter the score.

The [scorer](../src/all_in/slumbot/scoring.py) draws 100 whole sessions with replacement 10,000 times using seed 97098. Each draw recomputes the ratio of total winnings to total hands. The 2.5th and 97.5th percentiles give the interval. Sampling whole sessions preserves the shared history within each session. A separate calculation from ending stacks reproduced the three rates and interval endpoints.

The result covers this opponent at 200 BB under these settings. It gives limited evidence about other opponents, stack depths or longer adaptation windows. Slumbot controls deals and seat assignments. Future Qwen comparisons should repeat the same protocol on independent deals and independently resample each model’s sessions to estimate the difference. Record changes in hosted conditions and model settings.

## Operational results

| Measure | Observed |
| --- | ---: |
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

The mean includes long delays during interruptions. The median describes a typical request more closely. Elapsed time sums the runner’s recorded intervals, including stalls, with gaps between process restarts excluded.

On completed hands Sol checked 3,948 times, called 3,089 times, folded 2,379 times, raised 2,296 times and bet 2,143 times. Slumbot folded on 255 deals before a model decision was needed.

## API costs

| Item | USD |
| --- | ---: |
| Input including cached tokens | $161.133137 |
| Output including reasoning | $7.710710 |
| Combined run, including $0.134256 for interrupted deals | **$168.843847** |
| Earlier excluded play during the schedule change | $0.672114 |
| **Total metered competitive spend** | **$169.515961** |
| Additional reservation for requests with unknown billing | $7.083130 |
| Remaining headroom under the $215 limit after reservations | $38.400909 |

The [manifest](../runs/openai-competitive-v1/manifest.json) records rates per million tokens of $2 for input, $0.10 for cached input and $10 for output. The combined run averaged 3.38 cents per completed hand. Input accounted for about 95% of its metered cost. On completed hands Sol made 2.77 decisions per hand, above the 2.58 used in the [budget forecast](slumbot_budget_v1.md).

The manifest’s $7.755244 reservation includes $0.672114 of known excluded spend already counted above. The remaining $7.083130 is a conservative allowance for missing usage, including the earlier interrupted request. Provider billing determines any additional charges.

## Integrity and interruptions

- **5,000 unique settlements** matched Slumbot’s signed winnings and available server counters. All 100 sessions reached 50 scored hands. Each saved model input was checked against the visible state and its hash, and each returned action was checked against the submitted move.
- **108 unsuccessful model requests** comprised 104 network errors, two timeouts and two HTTP 403 responses. The runner recovered on identical decision inputs. No fallback poker action was substituted.
- **Five deals lacked server confirmation** at slots 2,749, 2,924, 3,045, 3,062 and 3,217. Each time the runner paused, preserved the unresolved attempt, retired the server token and requested a fresh deal. Replacement decisions received distinct IDs. The [message log](../runs/openai-competitive-v1/messages.jsonl) records these attempts with `excluded_attempt`. Their outcomes are unknown. If interruptions correlate with the pot or game state, excluding them could bias the result.
- **The earlier schedule change** left 12 completed hands and one interrupted hand outside the agreed session length. The [excluded records](../runs/openai-competitive-v1/excluded/) retain their costs and original identifiers for audit. They contribute no observations to the 5,000-hand ledger.

## Reproduction

From the repository root with Python 3.14, install the [protocol dependencies](../docs/slumbot-protocol.md#offline-adapter). All commands below run offline. The JSONL decision stream is compressed as [one gzip file](../runs/openai-competitive-v1/decisions.jsonl.gz) containing the raw inputs, replies, retries, usage and cost records for the combined run.

```sh
python -m scripts.score_slumbot runs/openai-competitive-v1/hands.jsonl --output runs/competitive-check
python -m scripts.audit_slumbot_match runs/openai-competitive-v1 --output runs/competitive-check/audit.json
```

The first command checks settlements and estimates win rates. The second also reconstructs every decision, checks the action sequence, reconciles token costs and validates server totals. Compare its output with the [published JSON](openai_competitive_v1.json). To regenerate the three figures with Matplotlib 3.11.2, run the following command.

```sh
python -m scripts.plot_slumbot reports/openai_competitive_v1.json runs/openai-competitive-v1/hands.jsonl reports/figures
```

# OpenAI technical pilot · ALLIN-11

**10 of 10 positions returned a legal decision.** Each first model reply was complete, parsed as one JSON object, matched the response schema and used a legal action. All five wagers were within the inclusive chip limits. The ten replies cost **$0.01938990** at the recorded token rates. Mean response time was **3.50 seconds** and median response time was **3.18 seconds**.

This is a small interface test. It cannot establish playing strength. The approved technical set has **100 total positions**, including these ten. [ALLIN-12](https://linear.app/gavin-zhao/issue/ALLIN-12) has 90 left.

## Decisions and manual checks

Each row corresponds to one returned decision on December 26, 2026 UTC. Amounts are whole chips. The check column shows the legal wager range or the call cost. Added chips account for earlier commitments on the same street.

| Case | Action | Check | Added | Input | Cached | Output | Reasoning | Seconds | USD |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [PF-001](../benchmarks/v1/preflop/PF-001.json) | Raise to 20 | 20–430 | 15 | 433 | 0 | 85 | 70 | 2.496 | 0.00070725 |
| [PF-014](../benchmarks/v1/preflop/PF-014.json) | Raise to 220 | 135–1,000 | 195 | 2,791 | 0 | 227 | 212 | 3.334 | 0.00311475 |
| [PF-024](../benchmarks/v1/preflop/PF-024.json) | Call | 32 | 32 | 471 | 0 | 246 | 235 | 2.550 | 0.00146025 |
| [FL-001](../benchmarks/v1/flop/FL-001.json) | Bet 16 | 10–975 | 16 | 489 | 0 | 132 | 117 | 3.858 | 0.00096075 |
| [FL-016](../benchmarks/v1/flop/FL-016.json) | Raise to 260 | 147–1,723 | 241 | 528 | 0 | 209 | 194 | 3.021 | 0.00133650 |
| [TN-001](../benchmarks/v1/turn/TN-001.json) | Bet 80 | 10–943 | 80 | 534 | 0 | 151 | 136 | 4.625 | 0.00108000 |
| [TN-014](../benchmarks/v1/turn/TN-014.json) | Call | 80 | 80 | 2,395 | 0 | 184 | 173 | 2.150 | 0.00262425 |
| [RV-001](../benchmarks/v1/river/RV-001.json) | Call all-in | 400 | 400 | 565 | 0 | 94 | 83 | 1.479 | 0.00084675 |
| [RV-015](../benchmarks/v1/river/RV-015.json) | Call | 150 | 150 | 593 | 0 | 946 | 935 | 7.345 | 0.00470175 |
| [RV-025](../benchmarks/v1/river/RV-025.json) | Call | 150 | 150 | 2,581 | 2,432 | 503 | 492 | 4.143 | 0.00255765 |
| **Total** | **10 legal** | | | **11,380** | **2,432** | **2,777** | **2,647** | | **0.01938990** |

- **Raises passed 3/3.** For PF-014, the player already had 25 chips committed. Raising to 220 adds 195. On FL-016 the player already had 19 chips in, so the raise to 260 adds 241.
- **Bets passed 2/2 and calls passed 5/5.** On RV-001 the player called with the last 400 chips. The reply correctly omitted an amount. PF-024 allowed only a raise to 70, but the model chose a legal call.
- **Coverage limits.** These decisions exercised one all-in call. The model never chose a check, fold, all-in bet or all-in raise. Those response types remain untested in this live sample.

## Cost and scaling

Cached tokens are included in input. Reasoning tokens are included in output. Using the [standard model rates](https://developers.openai.com/api/docs/models/gpt-5.4-mini), the cost in USD is (8,948 × 0.75 + 2,432 × 0.075 + 2,777 × 4.50) / 1,000,000. The mean per decision was **$0.001939**. These are usage-based amounts for returned decisions. Account billing is reconciled separately.

| Scope | Additional positions | Estimated additional USD | Estimated total USD including pilot |
| --- | ---: | ---: | ---: |
| **Selected · 100** | **90** | **0.1508** | **0.1702** |
| For comparison only · 1,000 | 990 | 1.6977 | 1.7171 |

The pilot includes three positions with prior hands. Only eight of the full 100 have prior hands. For each group, the [runner](../scripts/run_openai_pilot.py) estimates input tokens from the observed ratio of input tokens to prompt and turn bytes. It applies that ratio to the remaining inputs, adds the group's mean output tokens and assumes no future cache hits. The 1,000-position scenario assumes 900 more positions with the same mix as v1. No additional positions were run for these projections.

Reasoning length and cache hits can change costs considerably. RV-015 alone used 946 output tokens, over a third of the pilot's output. These estimates are for planning only.

## Reproduction

- [Frozen cases](../benchmarks/pilots/technical_pilot_v1.json) from [technical suite v1](../benchmarks/v1/benchmark-manifest.json), with complete player-visible history. PF-014 included 12 prior hands. TN-014 and RV-025 each included eight.
- [Exact instructions](../prompts/poker_decision_v1.txt) and [settings](../configs/openai_pilot.json) for `gpt-5.4-mini-2026-03-17`, low reasoning effort, 2,048 maximum output tokens, 60-second socket timeout and standard service. The pilot has no dollar cap.
- One decision per ID. The first model reply determines format and legality scores. Raw logs stay local.
- Run `python -m scripts.run_openai_pilot --report` in the original checkout to recompute metrics from the local journal without sending requests. See the [client guide](../docs/openai-client.md#technical-pilot) for offline reproduction.

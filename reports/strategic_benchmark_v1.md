# Strategic benchmark v1

The frozen set contains **5,000** heads-up no-limit cash decisions from **155** reference trees. Each stack and street combination has 125 button decisions and 125 big blind decisions. Generation and validation ran locally with no model API calls.

| Starting stack | Preflop | Flop | Turn | River | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12.5 BB | 250 | 250 | 250 | 250 | 1000 |
| 25 BB | 250 | 250 | 250 | 250 | 1000 |
| 50 BB | 250 | 250 | 250 | 250 | 1000 |
| 100 BB | 250 | 250 | 250 | 250 | 1000 |
| 200 BB | 250 | 250 | 250 | 250 | 1000 |

## How to read the benchmark

Each position represents the first hand of a match. The sample balances stacks, streets and seats by design. These proportions do not estimate how often situations arise in live cash games.

The table counts the action with the highest solver probability in each position after adding together all sizes of the same action. The private references retain the full strategy and expected value (EV) for each size, including mixed decisions.

| Leading action | Positions | Share |
| --- | ---: | ---: |
| Fold | 1,081 | 21.6% |
| Check | 399 | 8.0% |
| Call | 1,770 | 35.4% |
| Bet | 847 | 16.9% |
| Raise | 903 | 18.1% |

The [OpenSolver configuration](../configs/opensolver.json) uses 100 weighted flops for preflop play and allows betting through at most one additional street. After the current street, bets are limited to half pot, pot or all-in, and raises are all-in. Each later street starts with the ranges implied by earlier actions, weighting each hand by how often the solver takes that line. The resulting EVs depend on those ranges and sizing options.

## Quality and resource checks

All inputs replayed in PokerKit and matched a unique private reference. Every retained hand had at least one possible opponent holding with positive weight after accounting for visible cards. For all **820** river decisions where calling was legal, an independent calculation enumerated opponent hands and checked the call EV. The largest discrepancy was **0.0093 chip** against a tolerance of 0.02 chip.

Selection skipped 684 duplicate or reserved candidates and 1 with no compatible opponent hand. The generator continued through the seeded candidate order to fill the same seat, street and stack quotas. All solver trees passed the convergence and payoff checks.

| Street | CPU seconds in accepted reference trees | Peak working set (MiB) |
| --- | ---: | ---: |
| flop | 105,880.2 | 478.2 |
| river | 13.7 | 8.7 |
| turn | 4,210.8 | 400.5 |
| preflop | 22,796.5 | 2,214.9 |

The working directory uses about 0.41 GiB. CPU seconds add work across solver threads and cover the trees represented in the final set. The 25-position cap limits repeated situations from one postflop tree.

## Reuse

Run the validation command in the [benchmark guide](../benchmarks/strategic/v1/README.md). The [manifest](../benchmarks/strategic/v1/manifest.json) publishes hashes for the private ordered IDs, player inputs and references. The [coverage file](../benchmarks/strategic/v1/coverage.json) provides aggregate breakdowns. Keep the reserved position fingerprints out of future training and tuning datasets.

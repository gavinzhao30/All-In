# Strategic scoring v1 validation

[ALLIN-92](https://linear.app/gavin-zhao/issue/ALLIN-92) · [Scoring guide](../docs/strategic-scoring.md) · [Benchmark](strategic_benchmark_v1.md) · [Frozen rules](../configs/strategic_scoring_v1.json)

**All three scoring checks passed across 5,000 positions each.** Three synthetic strategies produced 15,000 legal decisions with direct EVs. The highest-EV strategy scored zero loss on every decision. The full repository suite passed 112 tests. Model API cost was **$0**.

These results validate the grader. The synthetic strategies have access to the private references. [ALLIN-93](openai_strategic_v1.md) reports independent decisions from GPT-6.2 Sol with medium reasoning.

## Scoring rules

| Measure | Calculation | Interpretation |
| --- | --- | --- |
| Preferred action accuracy | Share choosing a type within 0.0001 of the highest combined solver frequency | Agreement with a leading solver choice |
| Solver-supported action rate | Share choosing a preferred type or a type with at least 5% combined frequency | Credit for meaningful alternatives in mixed strategies |
| EV loss | Best available EV minus the EV of the chosen action and size | Value given up at that decision in BB and as a percentage of the current pot |

The scorer sums frequencies across sizes before comparing action types. All legal raises at a position receive the same two action scores. Their EVs can differ. The first actual model reply determines the score. Each table below uses one decision per position per synthetic strategy.

## Full benchmark checks

| Synthetic strategy | Preferred | Supported | Mean loss (BB) | Median loss (BB) | P95 loss (BB) | Mean loss (% pot) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Highest-frequency type | 5,000/5,000 (100%) | 5,000/5,000 (100%) | 1.2899 | 0 | 0.4272 | 1.502% |
| Least frequent type meeting 5% | 3,588/5,000 (71.76%) | 5,000/5,000 (100%) | 0.8302 | 0 | 0.5907 | 1.109% |
| Highest-EV action and size | 4,338/5,000 (86.76%) | 4,897/5,000 (97.94%) | 0 | 0 | 0 | 0% |

The first two strategies choose the most frequent size within their selected type. The third compares every listed size directly. For each strategy, the five stack groups, four street groups and five reference-action groups each reconcile to 5,000. All replies were legal, so the evaluated and legal denominators coincide.

### Why the most frequent choice can lose EV

In the first strategy, **94 decisions (1.88%) contributed 94.42% of aggregate loss**. Each lost more than 10 BB against the highest saved EV. Of these, 73 were calls, 14 folds and 7 raises. The 100 BB and 200 BB groups accounted for 60 of the 94 decisions.

The 24 river calls in that group were independently recomputed by enumerating compatible opposing holdings, weighting showdown outcomes and subtracting river commitments. The largest difference from the saved call EV was below 0.0003 chip. This checks the arithmetic conditional on the saved ranges.

OpenSolver's convergence target applies to the tree as a whole. A decision reached with very little probability can still have a large gap between the most frequent action and the highest-EV action. The benchmark gives each selected decision equal weight, so a few such gaps can dominate mean BB loss. Read the mean alongside the median, P95, pot-relative loss and stack breakdowns. These figures describe the sampled decisions and cannot be converted directly to a cash-game win rate.

## Interpolation checks

The scorer uses an exact value when available. For an intermediate wager it interpolates between adjacent sizes of the same action. For the comparison, an additional OpenSolver tree explicitly offered the chosen size. Both trees used the same board, ranges, stack and precision target. Each loss used the best action in its own tree.

| Street | Wager in chips | Hand comparisons | Mean absolute EV difference (BB) | Mean absolute loss difference (BB) | Largest loss difference (BB) |
| --- | --- | ---: | ---: | ---: | ---: |
| Flop | Bet 300 | 981 | 0.0171 | 0.0168 | 0.1493 |
| Turn | Bet 300 | 943 | 0.0328 | 0.0316 | 0.1775 |
| River | Bet 145 | 901 | 0.0234 | 0.0229 | 0.2538 |
| River | Bet 300 | 901 | 0.0174 | 0.0179 | 0.0894 |
| River | Bet 575 | 901 | 0.0394 | 0.0383 | 0.3243 |
| River | Raise to 700 facing 250 | 847 | 0.1697 | 0.1006 | 0.4436 |
| River | Raise to 875 facing 250 | 847 | 0.2270 | 0.1345 | 0.5584 |

The five [development bet checks](opensolver_feasibility_v2.md#ev-loss-and-interpolation) contributed 4,627 comparisons with a mean absolute loss difference of **0.0254 BB**. Two new river raise checks contributed 1,694 comparisons with a mean of **0.1175 BB**. Raise totals of 700 and 875 fall between 625–750 and 750–1,000 chips respectively.

The same river holdings appear at several sizes. The raise checks cover one board and betting line. Adding a size can change the equilibrium, so the differences capture both interpolation error and the solver's response to the extra option. The scorer reports direct and interpolated estimates separately. Legal amounts outside the available interval retain their action scores and have unavailable EV.

## Hand calculations and recovery tests

| Check | Verified result |
| --- | --- |
| Mixed strategy | Two raises at 30% and 25% combine to beat a 40% call. A 5% fold receives support credit. |
| Ties and noise | Both exact leaders receive preferred credit. A 0.00009 gap qualifies, 0.00011 falls outside tolerance and a 4.999% alternative falls below support. |
| Negative values | Interpolating −1 and −4 chips at their midpoint gives −2.5. Relative to −1, loss is 0.15 BB or 10% of a 15-chip pot with a 10-chip blind. |
| All-ins | Short calls, short raises and full-stack bets keep the correct action type. |
| Missing size | A legal raise below or above the available bracket earns its type scores. Its loss is unavailable. |
| Invalid output | Malformed JSON, the wrong schema, an unavailable action or an illegal amount misses both action metrics. |
| Timeout and recovery | An identical retry supplies the first scoreable reply. A connection failure alone leaves the ID pending. |
| Resume after a failure | A malformed first model reply still counts when a later retry returns a valid action. |
| Integrity | Altered reference files, mismatched input hashes, duplicate compact records and unknown IDs are rejected. |
| Command-line check | With the API key unset, a 19-reply file for 20 selected IDs reported one pending ID. Supplying all 20 yielded 19 legal replies, one invalid reply, 10 direct EVs and nine unavailable EVs. |

In a separate hand-checked group with five evaluated replies, four were legal. Three preferred choices yielded **60% of evaluated** and **75% of legal**. Four supported choices yielded **80%** and **100%** respectively. Two exact EVs and one interpolated EV gave **75% legal EV coverage**. A pending ID and an excluded reference contributed to neither denominator.

## Reproduce

From the repository root with the [project environment](../README.md#quick-start) active, run the following commands. The unit tests use checked-in fixtures. The full synthetic checks use the checked-in ALLIN-91 inputs and references. The optional size comparisons also require the [local solver and development trees](../docs/solver-integration.md#reproduce-the-validation).

```sh
python -m unittest discover -s tests -q
python -m scripts.validate_strategic_scoring --sizes
```

Omit `--sizes` for synthetic scoring alone. The [validation script](../scripts/validate_strategic_scoring.py) writes aggregate measurements to `runs/strategic-scoring-validation.json`. The [scoring guide](../docs/strategic-scoring.md) explains the saved-reply format and per-model reports.

The [benchmark manifest](../benchmarks/strategic/v1/manifest.json) pins the reference files and selection order. The canonical SHA-256 of the v1 scoring rules is `5c38bbcbbe6af0eff885c391eae11502e727f16b48c2e987e4dcf48354d298db`.

# Strategic benchmark v1

**5,000 held-out decisions** from **155 OpenSolver trees** form a common test for the OpenAI baseline and future Qwen models. Each decision pairs the information available to a player with a separate reference strategy for that player's exact cards. Generation and validation ran locally with **$0 in model API costs**.

[Configuration](#opensolver-configuration) · [Sampling](#how-positions-were-selected) · [Coverage](#what-the-solver-preferred) · [Validation](#validation-results) · [Compute](#compute-and-storage) · [Reproduction](#reproducing-the-report)

## Benchmark design

Each stack and street combination contains **125 button decisions and 125 big blind decisions**. The last column counts river spots in which the acting player could legally call, regardless of which action the solver preferred.

| Starting stack | Preflop | Flop | Turn | River | Total | River calls checked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12.5 BB | 250 | 250 | 250 | 250 | 1,000 | 161 |
| 25 BB | 250 | 250 | 250 | 250 | 1,000 | 163 |
| 50 BB | 250 | 250 | 250 | 250 | 1,000 | 160 |
| 100 BB | 250 | 250 | 250 | 250 | 1,000 | 166 |
| 200 BB | 250 | 250 | 250 | 250 | 1,000 | 170 |
| **All stacks** | 1,250 | 1,250 | 1,250 | 1,250 | **5,000** | **820** |

Each case starts on hand one of a match. The model sees its hole cards, public board, pot, stacks, commitments, legal actions and the complete visible betting history. Prior match history is empty. The benchmark measures decisions in isolation. Evaluating adaptation to an opponent requires repeated hands.

## OpenSolver configuration

| Setting | Value |
| --- | --- |
| Solver | [OpenSolver 0.1.0](https://github.com/weston/OpenSolver/tree/e3aa3756006121bf833de440236d211dd69a8851) · revision `e3aa37560061` |
| Game | Heads-up no-limit Texas Hold’em cash, equal starting stacks |
| Blinds and costs | Small blind 50 chips, big blind (BB) 100 chips, ante 0, rake 0 |
| Preflop board sample | 100 weighted flops from the pinned OpenSolver subset |
| Starting ranges | All two-card combinations preflop. Later streets use the solved ranges after prior actions and card removal. |
| Preflop convergence target | 0.2 BB per 100 hands (0.2 chip per hand) |
| Postflop convergence target | 0.2% of the pot at the start of the decision street |
| Strategy checks | Frequencies between 0 and 1, sum within 0.0001 of 1, finite EVs |
| Expected value (EV) | Direct values for solved actions and sizes. The scoring helper uses linear interpolation between adjacent sizes of the same action. |
| Resources per solver process | 12 threads, 8 GiB tree estimate limit, 3-hour timeout |

The convergence target limits the exploitability OpenSolver reports for the entire betting tree. For example, a postflop solve starting with 1,000 chips in the pot has a target of 2 chips. The validator allows 0.0005 chip for rounding in the printed result. Individual hand EVs can have different errors.

### Betting options

| Decision | Sizes available to the solver |
| --- | --- |
| Button open, in BB | 2, 2.5, 3, all-in |
| Big blind raise after a limp, in BB | 3, 4, 5, all-in |
| Preflop three-bet | 3×, 4×, 5×, all-in |
| Preflop four-bet | 2.2×, 2.5×, 3×, all-in |
| Preflop five-bet | 2×, all-in |
| Bet on the current postflop street | 25%, 33%, 50%, 66%, 75%, 100%, 125%, 150%, 200% of pot, or all-in |
| Raise on the current postflop street | 2.5×, 3×, 4× the bet, or all-in. After one non-all-in raise, a further raise must be all-in. |
| Bet on a later street | 50%, 100% of pot, or all-in |
| Raise on a later street | All-in only |

Check, call and fold are available wherever legal. Multipliers specify the **total** wager on the street. For example, a 3× raise facing a 200-chip bet makes the total 600 chips. The tree builder rounds amounts to whole chips, applies legal minimums and stack limits, and merges duplicate sizes.

### How far each solve looks ahead

| Decision street | Last street with betting | What happens next if both players stay in |
| --- | --- | --- |
| Preflop | Flop | Turn and river run out without betting |
| Flop | Turn | River runs out without betting |
| Turn | River | Showdown after river betting |
| River | River | Showdown when betting closes |

For example, a flop solve uses the expanded flop sizes and the smaller turn menu. A separate decision starting on the turn uses the expanded turn sizes and allows river betting. Expected values depend on these limits and the ranges entering each solve.

## How positions were selected

1. **Solve preflop at each depth.** Both seats start with full ranges. The 100 weighted flops approximate possible boards inside each preflop solve.
2. **Choose betting lines and boards.** The generator cycles through preflop lines grouped by raise count, samples from the three highest-weight eligible lines in each group, and draws five cards without replacement. The frozen flop positions span **50 distinct flops**. Several positions share a board and differ in private cards or betting history.
3. **Carry ranges forward.** For each observed action, hands that take that action more often receive more weight. After the closing check or call, the next street starts from those conditional ranges. Public cards remove conflicting holdings.
4. **Balance the sample.** The generator alternates seats and samples across decision points and hand strengths. Each postflop tree contributes at most 25 positions. Mixed strategies remain eligible.
5. **Freeze the order.** Seed `9105000` controls selection and shuffling. Each successive block of 20 positions contains one decision from every stack and street combination. This lets different models use the same balanced subset.

The sample deliberately includes rare hands and betting lines. Its percentages describe this test set. Shared boards and betting lines also mean that the 5,000 decisions are correlated.

## What the solver preferred

For each position, the report adds the probabilities of all sizes of the same action and counts the action with the highest combined probability. In 18 exact ties, the first leading action in solver order gets the count so each position appears once. The separate reference retains every size, frequency and expected value (EV).

| Leading action | Preflop | Flop | Turn | River | Total | Share of all decisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fold | 428 | 195 | 205 | 253 | 1,081 | 21.6% |
| Check | 2 | 143 | 144 | 110 | 399 | 8.0% |
| Call | 553 | 438 | 436 | 343 | 1,770 | 35.4% |
| Bet | 0 | 252 | 275 | 320 | 847 | 16.9% |
| Raise | 267 | 222 | 190 | 224 | 903 | 18.1% |

An opening preflop wager above the big blind counts as a raise. An all-in keeps its underlying action type, which can be a call, bet or raise. In **1,365** positions, calling would commit the player's entire remaining stack.

### Hand strength and board texture

The 1,250 preflop decisions include 335 pocket pairs, 455 unpaired hands with a queen or higher and 460 other unpaired hands. Postflop, PokerKit ranks the best five-card hand available at the decision point, including combinations made entirely on the board.

| Made hand | Postflop decisions | Share of 3,750 |
| --- | ---: | ---: |
| High card | 646 | 17.2% |
| One pair | 844 | 22.5% |
| Two pair | 774 | 20.6% |
| Three of a kind | 674 | 18.0% |
| Straight | 313 | 8.3% |
| Flush | 163 | 4.3% |
| Full house | 212 | 5.7% |
| Four of a kind | 111 | 3.0% |
| Straight flush | 13 | 0.3% |

The following counts use the first three community cards for every postflop decision, including turn and river spots. Each row describes the same 3,750 decisions from a different angle.

| Flop feature | Decision counts |
| --- | --- |
| Suits | 1,350 rainbow, 2,100 two-tone, 300 monotone |
| Repeated ranks | 600 with a repeated rank, 3,150 with three distinct ranks |
| Rank spread, ace high | 1,125 with highest and lowest ranks at most four apart, 2,625 farther apart |

## Validation results

| Check | Result |
| --- | --- |
| Identity and replay | All 5,000 unique IDs matched one player input and one separate reference. PokerKit replayed each decision and verified the acting seat, cards, pot, stacks and legal actions. |
| Card removal | Every retained hand had positive reach and at least one compatible opponent holding with positive weight. |
| Solver output | All 155 retained trees passed convergence and payoff checks. The two root EVs summed to zero preflop and to the street’s starting pot postflop, within 0.02 chip. |
| River call EV | All 820 legal river calls passed. The largest absolute difference was **0.0093 chip** against a 0.02-chip tolerance. |

A river call ends the betting, so its EV can be checked independently. The audit enumerated compatible opponent hands, weighted each showdown by the opponent's range, split ties evenly and subtracted the caller's total investment on the river. This checks the payoff calculation given the reference range. Earlier streets depend on future betting and runouts.

Selection skipped 684 duplicate or reserved candidates and 1 with no compatible opponent hand. The duplicate check treats suit permutations, reordered hole cards or flop cards, and equivalent chip scales as the same decision. The generator took the next eligible hand in the seeded order to fill each quota. The run recorded no rejected solves.

## Using the references to score a model

The model can choose any legal whole-chip wager. Action agreement uses the combined probabilities above. **EV loss** also accounts for size and equals the best available EV minus the EV of the chosen move at that decision. Divide the loss in chips by 100 to express it in BB, or by the current pot and multiply by 100 to express it as a percentage of the pot.

The [EV helper](../src/all_in/solvers/ev.py) uses the saved EV for an exact match. For a wager between two sizes of the same action, it estimates EV by linear interpolation. Outside those bounds it returns an unavailable value. Model reports should give the coverage of direct, interpolated and unavailable values so readers can judge how much of the comparison relies on estimates.

## Compute and storage

| Starting street | Trees | CPU seconds | Share of CPU time | Peak memory per process (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Preflop | 5 | 22,796.5 | 17.15% | 2,214.9 |
| Flop | 50 | 105,880.2 | 79.67% | 478.2 |
| Turn | 50 | 4,210.8 | 3.17% | 400.5 |
| River | 50 | 13.7 | 0.01% | 8.7 |

The accepted trees used **36.9 CPU-hours** in total. CPU time adds work across threads, including reused solves. Parallel execution can make elapsed time shorter. Peak memory is the largest working set observed for one process on each street. The local benchmark directory occupies about 0.41 GiB.

## Reproducing the report

With the [project environment](../README.md#quick-start) active and the generated solver trees in `runs/strategic-v1/` alongside the checked-in inputs and references, run the following from the repository root. The command validates the frozen inputs, references and saved trees before publishing aggregate results.

```sh
python -m scripts.publish_strategic_summary
```

- [Benchmark guide](../benchmarks/strategic/v1/README.md) · [OpenSolver setup](../docs/solver-integration.md) · [Solver settings](../configs/opensolver.json) · [Sampling plan](../configs/strategic_benchmark_v1.json)
- [Manifest](../benchmarks/strategic/v1/manifest.json) records the solver version, seed and SHA-256 hashes for the solver binary, flop subset, configuration, ordered IDs, player inputs, references and coverage.
- [Coverage data](../benchmarks/strategic/v1/coverage.json) includes additional counts by seat, draw, betting situation and pot type.

Only the player-visible turn goes to the model. Keep the hand-to-reference mapping and solver outputs out of model inputs. Exclude frozen positions and equivalent suit permutations or chip-scaled variants from training and tuning.

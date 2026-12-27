# Can All In use OpenSolver for strategic evaluation?

[ALLIN-90](https://linear.app/gavin-zhao/issue/ALLIN-90) · December 27, 2026 · [Run instructions](../docs/solver-integration.md) · [Exact settings and hands](../configs/opensolver.json)

**Yes, with limits.** All 13 standard solves reached their numerical targets. Eight of the 12 example decisions also kept a stable action distribution. Start [ALLIN-91](https://linear.app/gavin-zhao/issue/ALLIN-91) with a target of **5,000 positions** and keep **10,000** as the expansion option. Test fresh ranges and stack depths before committing to either count. The preflop results need particular care because the standard tree stops betting after the flop.

These results measure the local solver setup. No model was evaluated, no OpenAI credits were used and none of the development examples should enter the held-out set.

## How the test worked

The machine ran Windows 11 on an Intel Core Ultra 9 386H with 32 GB of RAM. We used eight solver threads, [OpenSolver 0.1.0](https://github.com/weston/OpenSolver/tree/e3aa3756006121bf833de440236d211dd69a8851), Python 3.14.7 and PokerKit 0.7.9. The [setup guide](../docs/solver-integration.md) identifies the release and the [configuration](../configs/opensolver.json) pins the executable checksum.

- **Game.** Heads-up cash, blinds of 50/100, 10,000 chips per player (100 BB), no rake or ante. The button posts the small blind. The big blind acts first after the flop. PokerKit replay and OpenSolver agreed on the actor, board, pot, commitments, effective stack and legal action types at all sampled nodes. Each solver amount passed the normal legality check.
- **Preflop.** Both players start with all hands. The tree includes limping, opening to 2.5 BB or going all in. The standard raise sequence after a 2.5 BB open is 10 BB, 23 BB and all in. The upstream generator samples 25 weighted flops. Turn and river cards run out without further betting.
- **Postflop.** Each street starts a separate tree with the precise history and hypothetical ranges in the configuration. The ranges were chosen for testing and have yet to be derived from prior actions. Initial bets allow 33%, 66% and 100% pot on the flop, 50% and 100% on the turn, and 50%, 100% and 150% on the river. Either player can also shove or raise all in on the starting street. Later streets allow checks and one 66% bet. The model retains the full set of legal whole-chip sizes.

## Acceptance criteria

1. Require reported exploitability at or below **0.5 BB per 100 hands** preflop (0.5 chip per hand here) or **0.5% of the starting pot** postflop. Allow 0.0005 chip for printed precision. These targets scale with the blind or pot. Check sensitivity by reducing both limits to 40% of their original values.
2. Require an acting hand weight of at least 0.01, a compatible opposing range, finite EVs, probabilities in [0, 1] and a sum within 0.0001 of one. This filters very low-reach hands and allows for rounded solver output. Check that both root EVs sum to the pot carried into the tree within 0.02 chip.
3. Rerun with an extra 2 BB open preflop or 75% bet postflop. Also change the preflop sample to ten weighted flops. For every comparison, require the same leading action type and at most a **five percentage point** change in any action type's frequency after summing over sizes.
4. Keep stable mixes. Exclude hands missing from a comparison or failing the stability rule. Five points is a practical starting tolerance for shifts that could change how a mixed action is scored. Recheck borderline cases at tighter settings before freezing the benchmark. [ALLIN-92](https://linear.app/gavin-zhao/issue/ALLIN-92) will define scoring thresholds and ties.

A tree can meet its numerical target while a particular hand still changes substantially. These checks address different sources of error.

## Decisions inspected

The table gives the most frequent action type in the base solve, its combined probability, and the hand's EV across all actions. EVs are in chips from the tree root, including preflop blinds when applicable. The change column gives the largest shift for any action type across the standard comparisons. The separate depth test follows below. Amounts in the action history are street totals in chips.

| Street | Hand | Action so far this street | Leading type | Hand EV | Max change (points) | Stable |
| --- | --- | --- | --- | ---: | ---: | --- |
| Preflop | As Ah | Blinds posted | Raise 90.81% | 615.51 | 8.76 | No |
| Preflop | 7c 2d | Open to 250 | Fold 100% | −100.00 | 0.18 | Yes |
| Preflop | Ks Kh | 250, raise to 1,000 | Raise 100% | 1,687.26 | 0.00 | Yes |
| Flop | 8h 8c | First to act | Bet 93.51% | 1,056.50 | 6.04 | No |
| Flop | As Ks | Check | Check 57.84% | 510.77 | 35.47 | No |
| Flop | Th 9h | Bet 330 | Call 100% | 313.21 | 0.00 | Yes |
| Turn | 6s 6c | First to act | Bet 70.40% | 1,753.93 | 11.28 | No |
| Turn | As 5s | Check | Bet 100% | 473.95 | 0.00 | Yes |
| Turn | Kd Qd | Bet 500 | Call 100% | 1,300.58 | 0.00 | Yes |
| River | Js Jh | First to act | Check 99.94% | 3,383.11 | 0.60 | Yes |
| River | Ac Qc | Bet 1,000 | Call 100% | 2,156.79 | 0.00 | Yes |
| River | Ah Ad | Shove 9,000 | Call 100% | 11,000.00 | 0.00 | Yes |

The smaller flop sample produced the largest change for preflop aces. The tighter accuracy target produced the largest change for all three unstable postflop examples. In particular, As Ks on Qs 8d 7s shifted by over 35 points. A single label would hide that uncertainty.

### Independent payoff check

The [audit](../scripts/verify_opensolver.py) recalculated **1,910 river call EVs** at two nodes across three configurations. It removed card conflicts, ranked each possible showdown with PokerKit, counted ties as half wins and weighted each opponent hand by its reach at that node. The largest absolute difference was **0.0029 chip**, below the 0.02-chip tolerance for printed EVs and weights.

On As Jd 8c 6s 3h, Ac Qc facing 1,000 returned 2,156.794 chips in OpenSolver and 2,156.795 by enumeration. Ah Ad facing 9,000 always wins the final 20,000 pot. The calculated call EV is 11,000 and the solver reported 11,000.001. This validates the card mapping and payoff calculation given the opposing range. It leaves the quality of the ranges and earlier-street strategies open.

## Runtime, memory and yield

Each row covers one base tree and three inspected decision nodes. Wall time includes setup and extraction. CPU time, mean active cores and peak working set measure the solver process only. Windows CPU counters are coarse for the shortest runs. The last column counts hand and node combinations after grouping equivalent suits at each node. A group passes if at least one exact hand passes all comparisons.

| Street | Base wall (s) | CPU (s) | Mean cores | Peak (MiB) | Wall with comparisons (s) | Stable / candidates |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preflop | 4.083 | 24.359 | 7.32 | 91.3 | 16.642 | 209 / 466 |
| Flop | 3.786 | 28.938 | 7.65 | 317.4 | 15.823 | 340 / 636 |
| Turn | 0.077 | 0.141 | 1.94 | 12.5 | 0.276 | 597 / 954 |
| River | 0.058 | 0.016 | 0.32 | 6.5 | 0.162 | 583 / 871 |

| Reported exploitability (chips) | Base | Tighter target | Extra size | Ten flops |
| --- | ---: | ---: | ---: | ---: |
| Preflop | 0.499 | 0.196 | 0.435 | 0.496 |
| Flop | 2.434 | 0.992 | 2.450 | — |
| Turn | 4.808 | 1.849 | 4.791 | — |
| River | 8.036 | 3.946 | 9.678 | — |

The 13 standard runs took **32.90 seconds** combined, excluding file writes and the separate audit. The largest solver working set was **402.6 MiB** on the expanded flop tree. The 1,729 passing groups out of 2,927 share boards, ranges and betting lines. Counting all of them as independent examples would overstate coverage.

### What changes when preflop play includes turn betting?

A separate ten-flop solve with betting through the turn reached **0.477 chip** of exploitability in **469.73 seconds**, using 3,705.84 CPU seconds (7.90 cores on average) and 918.1 MiB of peak working set. The standard 180-second timeout was too short. This test uses a 540-second process limit. The timing uses a completed, uninterrupted run.

Adding this comparison to the standard checks reduced preflop yield from **209 to 161 of 466**. All three example hands kept their earlier pass or fail result, but the largest shift for As Ah increased to 9.19 points. The depth test also uses fewer flops than the base tree, so the difference can reflect both changes. Require the additional check for preflop references. Betting all the way through the river at 100 BB remains unverified.

## Planning for 5,000 or 10,000 positions

For illustration, assume a fresh validated preflop tree supplies 100 positions and cap each new postflop tree at 25 positions across its three nodes to reduce repetition. Use equal numbers of flop, turn and river trees. Include all standard comparison solves and one preflop depth test in each estimate.

| Target | Fresh trees per postflop street | Total base trees | Sequential solve time | Saved extracts |
| ---: | ---: | ---: | ---: | ---: |
| 5,000 | 66 | 199 | ~26 minutes | ~420 MiB |
| 10,000 | 132 | 397 | ~44 minutes | ~828 MiB |

For 5,000, take 100 + 3 × 66 × 25 and trim 50 surplus cases. For 10,000, use 100 + 3 × 132 × 25. Each group of three postflop trees adds about 16.26 seconds under the measured settings. The estimates exclude range construction, extra stack depths, retries, rejections, filtering, audits and model inference. Larger betting trees can change runtime dramatically.

Before scaling, test several new board textures and stack depths with ranges conditioned on the actual betting line. Recheck preflop sensitivity to deeper betting and larger flop samples. Replace the illustrative allocation with measured yields, cap correlated cases, and record any coverage gaps. Keep the development hands and their close variants separate from both training and evaluation.

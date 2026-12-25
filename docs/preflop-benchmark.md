# Preflop benchmark

These 25 saved decisions form the preflop portion of the [frozen 100-position benchmark](../benchmarks/v1/benchmark-manifest.json). Every case is **evaluation only**. The files contain no model responses. See the [75 postflop positions and full audit](postflop-benchmark.md) for the rest of v1.

## Use the cases

1. Select an ID from the [manifest](../benchmarks/v1/preflop-manifest.json). Send only the contents of its [turn input](turn-input.md) file to the model. Keep filenames, tags, references, this guide and the manifest outside the prompt.
2. Save the model's first reply separately with the ID, benchmark version, input digest and run settings. Use the [action checker](action-response.md) to check the reply without changing the position.
3. Score format and legality on all 25 cases. Only PF-025 has a verified strategy reference. Report its result separately. A legal move in any other case has unknown strategic quality.

Keep the positions, earlier hands, solution and related variants out of training and prompt tuning. An OpenAI response is a comparison point. It cannot serve as a verified answer key.

## Position index

The cases cover five button openings, five big blind decisions, five responses to three-bets, five more complex betting sequences and five short-stack decisions. The mix is deliberately balanced for coverage. It does not estimate the frequency of situations in a live match.

**Depth** is the smaller starting stack in big blinds (BB). Pot, call cost and inclusive raise totals are in chips. A raise total includes all chips the player has already committed. A dash means the player cannot raise.

| ID | Situation | Cards | Depth (BB) | Pot | Call | Raise to |
| --- | --- | --- | ---: | ---: | ---: | --- |
| [PF-001](../benchmarks/v1/preflop/PF-001.json) | Suited ace on the button | As 4s | 27 | 15 | 5 | 20–430 |
| [PF-002](../benchmarks/v1/preflop/PF-002.json) | Suited connector open | 6h 5h | 51 | 6 | 2 | 8–204 |
| [PF-003](../benchmarks/v1/preflop/PF-003.json) | Weak offsuit open | 7h 2c | 100 | 6 | 2 | 8–400 |
| [PF-004](../benchmarks/v1/preflop/PF-004.json) | Premium pair at depth | Ah Ac | 210 | 15 | 5 | 20–2100 |
| [PF-005](../benchmarks/v1/preflop/PF-005.json) | Offsuit broadway open | Ks Jd | 100 | 15 | 5 | 20–1000 |
| [PF-006](../benchmarks/v1/preflop/PF-006.json) | Defend a minimum open | 3h 3s | 20 | 30 | 10 | 30–200 |
| [PF-007](../benchmarks/v1/preflop/PF-007.json) | Check or isolate a limp | Jc 4d | 71 | 20 | Check | 20–960 |
| [PF-008](../benchmarks/v1/preflop/PF-008.json) | Deep defense against a large open | Qc 8d | 211 | 55 | 35 | 80–2110 |
| [PF-009](../benchmarks/v1/preflop/PF-009.json) | Opening price sensitivity | 8s 7s | 100 | 32 | 12 | 34–1000 |
| [PF-010](../benchmarks/v1/preflop/PF-010.json) | Opening price sensitivity | 8s 7s | 100 | 51 | 31 | 72–1000 |
| [PF-011](../benchmarks/v1/preflop/PF-011.json) | Suited broadway facing a three-bet | As Qs | 100 | 120 | 60 | 150–1000 |
| [PF-012](../benchmarks/v1/preflop/PF-012.json) | Shallow three-bet defense | Qh Jh | 23 | 200 | 92 | 238–460 |
| [PF-013](../benchmarks/v1/preflop/PF-013.json) | Middle pair facing a three-bet | 7h 7c | 72 | 222 | 142 | 324–1440 |
| [PF-014](../benchmarks/v1/preflop/PF-014.json) | Response to earlier play | Ad Js | 100 | 105 | 55 | 135–1000 |
| [PF-015](../benchmarks/v1/preflop/PF-015.json) | Response to earlier play | Ad Js | 100 | 105 | 55 | 135–1000 |
| [PF-016](../benchmarks/v1/preflop/PF-016.json) | Limp facing isolation | Ac 7s | 36 | 88 | 48 | 116–720 |
| [PF-017](../benchmarks/v1/preflop/PF-017.json) | Big blind facing a limp-reraise | 8h 7h | 33 | 298 | 148 | 371–1020 |
| [PF-018](../benchmarks/v1/preflop/PF-018.json) | Big blind facing a four-bet | Jd Js | 52 | 276 | 110 | 303–520 |
| [PF-019](../benchmarks/v1/preflop/PF-019.json) | Deep minimum four-bet | Ah 5h | 180 | 258 | 68 | 231–2170 |
| [PF-020](../benchmarks/v1/preflop/PF-020.json) | Button facing a five-bet | Kh Kc | 200 | 305 | 117 | 328–800 |
| [PF-021](../benchmarks/v1/preflop/PF-021.json) | Short button with a shove option | Qs Jc | 8 | 15 | 5 | 20–80 |
| [PF-022](../benchmarks/v1/preflop/PF-022.json) | Short blind facing a small open | 6h 6d | 13 | 71 | 31 | 82–260 |
| [PF-023](../benchmarks/v1/preflop/PF-023.json) | Call capped by the smaller stack | Qh Jd | 5 | 100 | 40 | — |
| [PF-024](../benchmarks/v1/preflop/PF-024.json) | Only a short all-in raise fits | 9h 9c | 7 | 78 | 32 | Only 70 |
| [PF-025](../benchmarks/v1/preflop/PF-025.json) | Exact all-in call facing a short raise | As Ah | 12 | 229 | 11 | — |

### Worked example

In [PF-011](../benchmarks/v1/preflop/PF-011.json), each seat starts with 1,000 chips at blinds of 5 and 10. The button opens to 30 and the big blind reraises to 90. The pot is 120 because each total includes its blind. The button owes 60 to call. The last increase was 60, so the next full raise starts at 150. Raising to 225 would add 195 more chips.

PF-023 covers a short call. The gap is 80 but the player has only 40 left. PF-024 covers a short raise. The previous raise was from 23 to 55, so a full raise would need 87. The player can only raise all-in to 70.

## Generation and paired comparisons

The [generator](../scripts/generate_preflop.py) uses Python 3.14 and seed `90517`. Each of the 15 randomized cases uses its own stream keyed by ID. The template limits the choices of cards, depth, blinds and prior raises. Six cases are hand-designed. The remaining four form two comparison pairs.

| Pair | What changes | What stays fixed |
| --- | --- | --- |
| PF-009 and PF-010 | The opponent opens to 22 or 41. This changes the price, pot, commitments and legal raise range. | Cards, positions, starting stacks, blinds and prior history |
| PF-014 and PF-015 | Only the 12 completed hands. In six opportunities the opponent reraises five times in one match and once in the other. | Entire current decision, plus each earlier hand's starting stacks, player cards and payout |

The [two histories](../scripts/preflop_history.py) contain only raw player-visible events and results. The counts above are for the evaluator. A change in the model's action is evidence to investigate, not proof that it adapted profitably.

| Effective stack | 5–15 BB | 20–40 BB | 50–75 BB | 100 BB | 150–250 BB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cases | 5 | 5 | 4 | 7 | 4 |

## PF-025 strategy reference

**Calling is strictly better than folding** under a fair deal, no rake and a chip expected value objective. The opponent is all-in. Calling costs the last 11 chips and creates a 240-chip pot. The break-even equity is 11 / 240, about 4.58%.

This original calculation establishes a lower bound on pocket aces' equity for every possible opposing holding. It needs no assumption about how often the opponent bluffs. It counts only a subset of favorable boards.

1. Fix the two opposing cards. There are 48 unseen cards and 1,712,304 possible five-card boards. Consider each of the 91 opposing rank pairs, including pairs of equal rank.
2. Count five distinct board ranks that contain neither an ace nor an opposing hole-card rank. Discard any board where the opponent can make a straight, including an ace-low straight.
3. Keep only suit assignments with at most two cards of each suit on the board. This prevents a flush. There are 360 assignments with suit counts 2-2-1 and 240 with counts 2-1-1-1. All 600 are possible because none of the chosen ranks are in either hand.
4. On these boards the opponent can have at most a pocket pair. The player wins with aces against every other holding and gets at least half against the remaining two aces. Count those ties as half and give every uncounted board zero credit.

The [validator](../scripts/validate_benchmark.py) enumerates the rank sets. The minimum after tie adjustment is 184 full-win equivalents. The equity floor is 184 × 600 / 1,712,304 ≈ **6.45%**. Calling therefore earns at least **4.47 chips** relative to folding. The calculation establishes the action for this exact decision, without estimating the full EV or judging any earlier raise.

## Verify or reproduce

Run from the repository root using the [Python environment](../README.md#quick-start). The standard audit needs only `jsonschema` beyond the standard library.

```sh
python -m pip install "jsonschema>=4.18,<5"
python scripts/validate_benchmark.py --preflop-only
python -m unittest tests.test_preflop_benchmark -v
```

The audit checks the [manifest schema](../schemas/benchmark-manifest.schema.json), stable IDs, counts, player-visible history, cards, chip accounting, legal sizes, paired comparisons and reference. Each digest is SHA-256 of the turn serialized as compact UTF-8 JSON with sorted keys. The [tests](../tests/test_preflop_benchmark.py) also regenerate the entire set in a temporary directory and compare it with the committed files.

For an independent check of the current decisions, install the tested PokerKit version and replay the betting prefixes. Unknown opponent cards stay unknown.

```sh
python -m pip install "pokerkit==0.7.9"
python scripts/validate_benchmark.py --preflop-only --pokerkit
```

To inspect a new copy without changing the benchmark, generate it under the ignored local runs directory.

```sh
python scripts/generate_preflop.py --output runs/preflop-check
python scripts/validate_benchmark.py --preflop-only --root runs/preflop-check
```

All of these checks run locally without an API key.

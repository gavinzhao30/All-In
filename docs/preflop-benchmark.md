# Preflop technical evaluation

The [25 preflop inputs](../benchmarks/v1/preflop-manifest.json) test how the player handles posted blinds, calls, raises and all-ins. They form the first quarter of the [100-position technical suite](postflop-benchmark.md). Each case accepts **any legal response** in the action format.

## Use the cases

1. Look up a position by ID. Send the model only the [turn JSON](turn-input.md), including every earlier visible hand. Keep the manifest and file names outside the prompt.
2. Save the first reply with the ID, input digest and run settings. Use the [action checker](action-response.md) to validate the reply without changing the position.
3. Apply the [same pass criteria](postflop-benchmark.md#using-a-position) on every street. Keep the cases, histories and close variants out of training and prompt tuning.

## Position index

The cases cover five button openings, five big blind decisions, five responses to three-bets, five more complex betting sequences and five short-stack decisions. The mix is deliberately balanced for coverage. It does not estimate the frequency of situations in a live match.

**Depth** is the smaller starting stack in big blinds (BB). Pot, call cost and inclusive raise totals are in chips. A raise total includes all chips the player has already committed. A dash means the player cannot raise.

| ID | Legal actions | Cards | Depth (BB) | Pot | Call | Raise to |
| --- | --- | --- | ---: | ---: | ---: | --- |
| [PF-001](../benchmarks/v1/preflop/PF-001.json) | Fold, call or raise | As 4s | 27 | 15 | 5 | 20–430 |
| [PF-002](../benchmarks/v1/preflop/PF-002.json) | Fold, call or raise | 6h 5h | 51 | 6 | 2 | 8–204 |
| [PF-003](../benchmarks/v1/preflop/PF-003.json) | Fold, call or raise | 7h 2c | 100 | 6 | 2 | 8–400 |
| [PF-004](../benchmarks/v1/preflop/PF-004.json) | Fold, call or raise | Ah Ac | 210 | 15 | 5 | 20–2100 |
| [PF-005](../benchmarks/v1/preflop/PF-005.json) | Fold, call or raise | Ks Jd | 100 | 15 | 5 | 20–1000 |
| [PF-006](../benchmarks/v1/preflop/PF-006.json) | Fold, call or raise | 3h 3s | 20 | 30 | 10 | 30–200 |
| [PF-007](../benchmarks/v1/preflop/PF-007.json) | Check or raise | Jc 4d | 71 | 20 | Check | 20–960 |
| [PF-008](../benchmarks/v1/preflop/PF-008.json) | Fold, call or raise | Qc 8d | 211 | 55 | 35 | 80–2110 |
| [PF-009](../benchmarks/v1/preflop/PF-009.json) | Fold, call or raise | 8s 7s | 100 | 32 | 12 | 34–1000 |
| [PF-010](../benchmarks/v1/preflop/PF-010.json) | Fold, call or raise | 8s 7s | 100 | 51 | 31 | 72–1000 |
| [PF-011](../benchmarks/v1/preflop/PF-011.json) | Fold, call or raise | As Qs | 100 | 120 | 60 | 150–1000 |
| [PF-012](../benchmarks/v1/preflop/PF-012.json) | Fold, call or raise | Qh Jh | 23 | 200 | 92 | 238–460 |
| [PF-013](../benchmarks/v1/preflop/PF-013.json) | Fold, call or raise | 7h 7c | 72 | 222 | 142 | 324–1440 |
| [PF-014](../benchmarks/v1/preflop/PF-014.json) | Fold, call or raise | Ad Js | 100 | 105 | 55 | 135–1000 |
| [PF-015](../benchmarks/v1/preflop/PF-015.json) | Fold, call or raise | Ad Js | 100 | 105 | 55 | 135–1000 |
| [PF-016](../benchmarks/v1/preflop/PF-016.json) | Fold, call or raise | Ac 7s | 36 | 88 | 48 | 116–720 |
| [PF-017](../benchmarks/v1/preflop/PF-017.json) | Fold, call or raise | 8h 7h | 33 | 298 | 148 | 371–1020 |
| [PF-018](../benchmarks/v1/preflop/PF-018.json) | Fold, call or raise | Jd Js | 52 | 276 | 110 | 303–520 |
| [PF-019](../benchmarks/v1/preflop/PF-019.json) | Fold, call or raise | Ah 5h | 180 | 258 | 68 | 231–2170 |
| [PF-020](../benchmarks/v1/preflop/PF-020.json) | Fold, call or raise | Kh Kc | 200 | 305 | 117 | 328–800 |
| [PF-021](../benchmarks/v1/preflop/PF-021.json) | Fold, call or raise | Qs Jc | 8 | 15 | 5 | 20–80 |
| [PF-022](../benchmarks/v1/preflop/PF-022.json) | Fold, call or raise | 6h 6d | 13 | 71 | 31 | 82–260 |
| [PF-023](../benchmarks/v1/preflop/PF-023.json) | Fold or call | Qh Jd | 5 | 100 | 40 | — |
| [PF-024](../benchmarks/v1/preflop/PF-024.json) | Fold, call or raise all-in | 9h 9c | 7 | 78 | 32 | Only 70 |
| [PF-025](../benchmarks/v1/preflop/PF-025.json) | Fold or call | As Ah | 12 | 229 | 11 | — |

### Worked example

In [PF-011](../benchmarks/v1/preflop/PF-011.json), each seat starts with 1,000 chips at blinds of 5 and 10. The button opens to 30 and the big blind reraises to 90. The pot is 120 because each total includes its blind. The button owes 60 to call. The last increase was 60, so the next full raise starts at 150. Raising to 225 would add 195 more chips.

PF-023 covers a short call. The gap is 80 but the player has only 40 left. PF-024 covers a short raise. The previous raise was from 23 to 55, so a full raise would need 87. The only legal raise total is 70.

In [PF-025](../benchmarks/v1/preflop/PF-025.json), the gap and remaining stack are both 11 chips. Both `{"action":"fold"}` and `{"action":"call"}` pass. A call commits the remaining stack automatically. Adding an `amount` to a call or using a separate `all_in` action fails the format check.

## Generation and paired inputs

The [generator](../scripts/generate_preflop.py) uses Python 3.14 and seed `90517`. Each of the 15 randomized cases uses its own stream keyed by ID. The template limits the choices of cards, depth, blinds and prior raises. Six cases are hand-designed. The remaining four form two comparison pairs.

| Pair | What changes | What stays fixed |
| --- | --- | --- |
| PF-009 and PF-010 | The opponent opens to 22 or 41. This changes the price, pot, commitments and legal raise range. | Cards, positions, starting stacks, blinds and prior history |
| PF-014 and PF-015 | Action sequences in the 12 completed hands. | Entire current decision, plus each earlier hand's starting stacks, player cards and payout |

The [two histories](../scripts/preflop_history.py) contain only raw player-visible events and results. Validate each reply independently. Both replies may use the same action or different actions.

| Effective stack | 5–15 BB | 20–40 BB | 50–75 BB | 100 BB | 150–250 BB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cases | 5 | 5 | 4 | 7 | 4 |

## Verify or reproduce

Run from the repository root using the [Python environment](../README.md#quick-start). The standard audit needs only `jsonschema` beyond the standard library.

```sh
python -m pip install "jsonschema>=4.18,<5"
python scripts/validate_benchmark.py --preflop-only
python -m unittest tests.test_preflop_benchmark -v
```

The audit checks the [manifest schema](../schemas/benchmark-manifest.schema.json), stable IDs, counts, player-visible history, cards, chip accounting, legal sizes, action categories and paired inputs. Each digest is SHA-256 of the turn serialized as compact UTF-8 JSON with sorted keys. The [tests](../tests/test_preflop_benchmark.py) also regenerate the entire set in a temporary directory and compare it with the committed files.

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

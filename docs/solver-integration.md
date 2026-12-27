# Using OpenSolver with All In

[Feasibility results](../reports/opensolver_feasibility_v1.md) · [Configuration](../configs/opensolver.json) · [Linear task](https://linear.app/gavin-zhao/issue/ALLIN-90)

OpenSolver computes offline reference strategies for heads-up no-limit cash decisions. PokerKit establishes the legal state. The model remains free to choose any legal whole-chip amount. Keep solver outputs, ranges and benchmark answers out of all model requests. The 12 examples here are development fixtures and must stay outside the strategic evaluation set.

## Install on Windows

Start with the [project setup](../README.md#quick-start). The integration uses Python 3.14, PokerKit and jsonschema. It needs no model API key or GPU. The tested [OpenSolver source](https://github.com/weston/OpenSolver/tree/e3aa3756006121bf833de440236d211dd69a8851) is [MIT licensed](https://github.com/weston/OpenSolver/blob/e3aa3756006121bf833de440236d211dd69a8851/LICENSE). This setup targets 64-bit Windows 10 or 11 with AVX2. See the [upstream Windows instructions](https://github.com/weston/OpenSolver/blob/e3aa3756006121bf833de440236d211dd69a8851/README.md#install-opensolver-on-windows).

1. Use the [official Windows release](https://github.com/weston/OpenSolver/releases/tag/windows-latest). The tested installer is [OpenSolver-0.1.0-windows-x64-setup-e3aa37560061.exe](https://github.com/weston/OpenSolver/releases/download/windows-latest/OpenSolver-0.1.0-windows-x64-setup-e3aa37560061.exe). The latest release changes over time.
2. Verify the download before running it. In PowerShell, run the following from the download folder.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\OpenSolver-0.1.0-windows-x64-setup-e3aa37560061.exe
```

The tested installer SHA-256 is `f35fb7fe93ddb21af55fde9c61b07d147500335ffd30a58876a3b518e4614dd6`. If the pinned release is unavailable, review a replacement release and repeat validation before updating the configuration.

3. Install for the current Windows user. The program uses `%LOCALAPPDATA%\Programs\OpenSolver\solver.exe`. For a different location set `OPENSOLVER_EXE` to the full path of the engine executable. Leave the matching `tools` and `flops` folders next to it. The desktop viewer is optional.
4. From the All In root with the virtual environment active, verify the binary hash, readiness and version, solve a small river tree and independently check two call EVs.

```sh
python -m scripts.verify_opensolver
```

## Run the validation

| Command | Purpose |
| --- | --- |
| `python -m unittest tests.test_opensolver_client tests.test_solver_adapter -v` | Exercise the adapter and process error handling without an installed solver. |
| `python -m scripts.benchmark_solver --street river` | Test one street, including alternative configurations. |
| `python -m scripts.benchmark_solver` | Run all 13 standard solves and write a local summary. |
| `python -m scripts.benchmark_solver --reuse` | Reuse completed runs when the recorded configuration, code and helper file hashes match. |
| `python -m scripts.verify_opensolver --audit` | Check the saved runs, replay inputs and recalculate every available river call EV. |
| `python -m scripts.benchmark_solver --depth-test` | Run a separate, more expensive preflop test with ten sampled flops and betting through the turn. |
| `python -m scripts.verify_opensolver --audit-depth` | After both runs, repeat the audit and count preflop hands that also survive the depth test. |

The benchmark runs sequentially. A full run writes `runs/opensolver/summary.json` and separate files for each tree. Each tree file holds its UPI commands, convergence results, resource measurements and extracted decision nodes. The hand records contain frequencies, per-action EVs, the hand’s overall EV and range weight. These local extracts support offline review. They do not contain an entire resumable solver tree. Keep the directory private and preserve a copy before changing configurations. A failed solve raises an error and does not write its partial solution. Check timestamps before using earlier reports.

## How the adapter works

1. The [position adapter](../src/all_in/solvers/position_adapter.py) replays scripted prefixes through PokerKit. The small blind is the button and acts first preflop. OpenSolver calls that seat IP. The big blind is OOP and acts first postflop. Each position has a standard [turn input](turn-input.md). Private ranges stay in the solver setup.
2. The [client](../src/all_in/solvers/opensolver_client.py) starts a fresh local Universal Poker Interface process per tree. It checks readiness, sends the tree commands, waits for the requested accuracy and reads the final results. Timeouts and failed convergence reject the solve. The upstream preflop script estimates memory against a 4 GiB tree budget. This estimate does not cap the entire process.
3. The adapter locates the requested node by the current street’s action sequence. It checks board, actor, pot, commitments and effective stack. It validates each child through the standard [response checker](action-response.md) and requires coverage of every legal action type at the sampled node. These fixtures use equal starting stacks and whole-chip sizes.
4. The [extractor](../src/all_in/solvers/solution.py) locates the exact two-card combination in the solver’s hand order. It reads both ranges, action frequencies and the acting hand’s EV at each child. It filters blocked hands, negligible reach and absent opposing matchups. The comparison sums probabilities over sizes of the same action type.
5. The [benchmark runner](../scripts/benchmark_solver.py) compares each base solution with a stricter accuracy target and an expanded betting tree. The preflop test also varies the weighted flop sample. The [audit](../scripts/verify_opensolver.py) uses PokerKit hand rankings to enumerate the legal opposing holdings on the river.

### Interpreting values

EV is measured in chips from the root of the solved tree. Divide by 100 for big blinds in this configuration. Preflop, the blinds count toward personal investment. Postflop, the pot carried into the starting street is dead money. The two root EVs must sum to that dead money in the no-rake game.

For a call on the river, remove opposing hands that conflict with the board or the acting hand. Weight wins as one and ties as half, using the opponent’s range at the decision. Multiply this equity by the final pot and subtract the chips the acting player contributed since the root, including the call. This independently checks the payoff given the solver’s range. It does not establish that the range itself is optimal.

### Limits of this validation

The [configuration](../configs/opensolver.json) contains the exact hand histories, allowed sizes and assumed ranges. The postflop ranges are hypothetical starting distributions for isolated tests. They are not inferred from a solved preflop strategy. Before creating held-out positions, specify ranges conditional on the observed betting history and check sensitivity to the range assumptions. Retain numerical convergence and stability measurements with every candidate.

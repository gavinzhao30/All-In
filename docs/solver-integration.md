# Using OpenSolver with All In

[Feasibility results](../reports/opensolver_feasibility_v2.md) · [Configuration](../configs/opensolver.json) · [Linear task](https://linear.app/gavin-zhao/issue/ALLIN-90)

OpenSolver computes offline reference strategies for heads-up no-limit cash decisions. PokerKit establishes the legal state. The model remains free to choose any legal whole-chip amount. Keep solver outputs, ranges and benchmark answers out of all model requests. The examples here are development fixtures and must stay outside the strategic evaluation set.

## Install on Windows

Start with the [project setup](../README.md#quick-start). The integration uses Python 3.14, PokerKit and jsonschema. It needs no model API key or GPU. The tested [OpenSolver source](https://github.com/weston/OpenSolver/tree/e3aa3756006121bf833de440236d211dd69a8851) is [MIT licensed](https://github.com/weston/OpenSolver/blob/e3aa3756006121bf833de440236d211dd69a8851/LICENSE). This setup targets 64-bit Windows 10 or 11 with AVX2. See the [upstream Windows instructions](https://github.com/weston/OpenSolver/blob/e3aa3756006121bf833de440236d211dd69a8851/README.md#install-opensolver-on-windows).

1. Use the [official Windows release](https://github.com/weston/OpenSolver/releases/tag/windows-latest). The tested installer is [OpenSolver-0.1.0-windows-x64-setup-e3aa37560061.exe](https://github.com/weston/OpenSolver/releases/download/windows-latest/OpenSolver-0.1.0-windows-x64-setup-e3aa37560061.exe). The latest release changes over time.
2. Verify the download before running it. In PowerShell, run the following from the download folder.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\OpenSolver-0.1.0-windows-x64-setup-e3aa37560061.exe
```

The tested installer SHA-256 is `f35fb7fe93ddb21af55fde9c61b07d147500335ffd30a58876a3b518e4614dd6`. If the pinned release is unavailable, review a replacement release and repeat validation before updating the configuration.

3. Install for the current Windows user. The program uses `%LOCALAPPDATA%\Programs\OpenSolver\solver.exe`. For a different location set `OPENSOLVER_EXE` to the full path of the engine executable. Leave the matching `tools` and `flops` folders next to it. The desktop viewer is optional.
4. From the project root with the virtual environment active, verify the engine checksum, version, readiness and weighted subset.

```sh
python -m scripts.verify_opensolver
```

## Reproduce the validation

Run these commands from the repository root. All steps are offline. The first command also works without a solver installation.

```sh
python -m unittest discover -s tests -q
python -m scripts.benchmark_solver
python -m scripts.verify_opensolver --audit
python -m scripts.solver_capacity
```

The [runner](../scripts/benchmark_solver.py) first solves preflop. It reuses this strategy to start three independent postflop trees. It also measures interpolation error with individual off-grid bets. A separate [capacity check](../scripts/solver_capacity.py) estimates preflop memory at the five frozen benchmark depths, estimates postflop trees with solved ranges at two depths and runs a 12.5 BB example. See the [strategic benchmark guide](../benchmarks/strategic/v1/README.md) for generation and validation of the 5,000 held-out decisions.

Use `python -m scripts.benchmark_solver --reuse` to resume. It matches completed solves by solver checksum, UPI commands, target, thread count and decision inputs. A normal run without the flag recomputes the main examples. The capacity check reuses matching preflop solves.

The ignored directory `runs/opensolver-v2/` holds the preflop messages, per-street extracts, EV validation cases and local summary. The short-stack example uses its own subdirectory. The solver client rejects invalid convergence measurements, engine errors and timeouts. An interrupted run can leave earlier results in place. Audit the completed run against its configuration before using it.

## What the solver sees

* PokerKit [replays each prefix](../src/all_in/solvers/position_adapter.py). The button posts the small blind and acts first preflop. OpenSolver labels this seat IP. The big blind is OOP. Only the player receives their own hole cards. Each solver child is checked against the [legal action contract](action-response.md).
* The [preflop builder](../src/all_in/solvers/opensolver_client.py) uses the upstream helper for the blind structure, legal preflop raises and the 100 weighted boards. Its `--depth none` creates a skeleton. The [tree builder](../src/all_in/solvers/tree.py) supplies whole-chip flop betting lines at each non-all-in exit before the engine builds the game.
* Postflop starts from each seat’s reach weights on the observed preflop line. Multiply the final caller's or checker's hand weights by the solved frequency for that last action. Keep the other seat's weights unchanged. OpenSolver removes public-card conflicts. The development turn and river cases reuse these preflop-derived ranges after checked streets. Earlier postflop checks do not further condition these examples.
* The expanded menu applies to the decision street only. Later betting streets allow checks, 50% or 100% pot bets, shoves, calls, folds and all-in raises. Each solve permits betting on the decision street and at most one more street. Preflop ends betting on the flop, flop on the turn and turn on the river. A river solve covers the river. Later cards run out with no bets. Rounded sizes are capped by the stack, duplicate sizes collapse and short all-ins remain available.
* The [client](../src/all_in/solvers/opensolver_client.py) estimates each actual tree before allocation. The configured 8 GiB ceiling applies to the tree estimate. Actual process memory can be higher. Solver storage uses the small strategy format. Keep sufficient RAM free for Windows and other processes.

## Reading the results

[Extracted EVs](../src/all_in/solvers/solution.py) use chips relative to the start of the tree. Divide by 100 for BB. In preflop solves the blinds count toward personal investment. Postflop the existing pot is dead money. The two root values must sum to that pot within 0.02 chip. Each reachable hand needs a compatible opposing holding, finite EVs and probabilities in [0, 1] summing to one within 0.0001. Allow 0.0005 chip for the solver's printed convergence precision. Keep mixed decisions.

The [audit](../scripts/verify_opensolver.py) replays the positions and independently prices river calls. It removes blocked cards, ranks each showdown with PokerKit, awards half the pot for a tie and weights outcomes by the opposing range. Subtract all of the actor's investment since the tree root, including the call. This verifies payoffs conditional on the given range.

[EV loss](../src/all_in/solvers/ev.py) is the best available action EV minus the chosen EV. Report the difference divided by the big blind and as a percentage of the current pot. Use the exact listed EV when possible. Between two sizes of the same action type, linearly interpolate the action EV by whole-chip street total. Outside that interval mark EV unavailable. A missing estimate carries no zero-loss credit.

An interpolation test adds one specific off-grid bet to an otherwise identical solve. Compare the interpolated loss in the original tree with direct loss in the expanded tree. Each loss uses its own tree's best alternative. The observed difference includes any change to the equilibrium when the new bet is available. These additional solves measure approximation error only and never decide which hands to retain.

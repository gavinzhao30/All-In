# OpenSolver strategic benchmark v1

The [frozen set](../../../reports/strategic_benchmark_v1.md) contains 5,000 decisions, with 250 per street at each of five effective
stack depths. A fixed seed controls board selection, candidate order and the
round-robin evaluation order. Every case starts a match with empty prior history.
Turn and river cases carry the solver's conditional ranges through earlier
actions in that hand. Mixed strategies remain eligible. The generator skips hands
that block every positive-weight opponent holding. The validator checks this
condition for every position and independently prices every legal river call.

Run from the repository root with the project virtual environment active and the
[pinned OpenSolver release](../../../docs/solver-integration.md) installed.

```sh
python -m scripts.generate_strategic_benchmark
python -m scripts.validate_strategic_benchmark
python -m scripts.publish_strategic_summary
```

The generator saves solved trees to `runs/strategic-v1/` as it goes. Restart the
same command to reuse those trees. Use `--stack 25` to work on an individual depth
and `--freeze` to join five completed depths. Give separate workers separate
depths so they never write the same tree. Review memory and convergence failures
in the depth directories when a stratum falls short. Use a new output directory
for a new version after the set is frozen.

Git tracks the finalized coverage, ordered manifest, inputs and references in
`runs/strategic-v1/`. Generated trees and intermediate candidates stay local.
Pass only each `turn` object to the model. The reference file maps each ID to
the hand, node, per-size action probabilities, EVs and tree record. Exclude frozen decision fingerprints and their suit-permuted
or chip-scaled equivalents from future data used for training or tuning.

"""Publish aggregate evidence after the complete strategic benchmark passes audit."""

import argparse
from collections import Counter
from pathlib import Path

from scripts.generate_strategic_benchmark import WORK, read
from scripts.solve_preflop import write
from scripts.strategic_positions import digest
from scripts.validate_strategic_benchmark import lines, verify
from src.all_in.solvers.opensolver_client import ROOT


def publish(work, root):
    coverage = verify(work)
    private = read(work / "manifest.json")
    public = dict(private)
    public["positions"] = len(private["ordered_ids"])
    public["order_sha256"] = digest(public.pop("ordered_ids"))
    public["coverage_sha256"] = digest(coverage)
    directory = root / "benchmarks/strategic/v1"
    write(directory / "manifest.json", public)
    write(directory / "coverage.json", coverage)
    failures = Counter()
    for path in (work / "depths").glob("*/*.failed"):
        reason = read(path)["reason"]
        kind = ("memory" if "budget" in reason else "unconverged" if "Unconverged" in reason
                else "timeout" if "seconds" in reason else "other rejected solves")
        failures[kind] += 1
    rejected = Counter()
    for path in (work / "depths").glob("*/selection.jsonl"):
        for row in lines(path):
            rejected[row["reason"]] += row["candidates"]
    report = root / "reports/strategic_benchmark_v1.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    rows = ["| Starting stack | Preflop | Flop | Turn | River | Total |",
            "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for depth, streets in coverage["stack_by_street"].items():
        values = [streets[s] for s in ("preflop", "flop", "turn", "river")]
        cells = " | ".join(str(n) for n in values)
        rows.append(f"| {depth} BB | {cells} | {sum(values)} |")
    counts = coverage["leading_action"]
    actions = ("fold", "check", "call", "bet", "raise")
    action_rows = "\n".join(
        f"| {action.title()} | {counts[action]:,} | {counts[action]/public['positions']:.1%} |"
        for action in actions
    )
    peak_rows = "\n".join(f"| {st} | {coverage['cpu_seconds'][st]:,.1f} | {peak:,.1f} |"
                          for st, peak in coverage["peak_working_set_mib"].items())
    fail_counts = ", ".join(f"{kind} {n:,}" for kind, n in sorted(failures.items()))
    failure_summary = (f"Rejected solves included {fail_counts}." if failures
                       else "All solver trees passed the convergence and payoff checks.")
    gib = sum(p.stat().st_size for p in work.rglob("*") if p.is_file()) / 1024**3
    report.write_text(
        f"""# Strategic benchmark v1

The frozen set contains **{public['positions']:,}** heads-up no-limit cash decisions from **{coverage['trees']}** reference trees. Each stack and street combination has 125 button decisions and 125 big blind decisions. Generation and validation ran locally with no model API calls.

{chr(10).join(rows)}

## How to read the benchmark

Each position represents the first hand of a match. The sample balances stacks, streets and seats by design. These proportions do not estimate how often situations arise in live cash games.

The table counts the action with the highest solver probability in each position after adding together all sizes of the same action. The private references retain the full strategy and expected value (EV) for each size, including mixed decisions.

| Leading action | Positions | Share |
| --- | ---: | ---: |
{action_rows}

The [OpenSolver configuration](../configs/opensolver.json) uses 100 weighted flops for preflop play and allows betting through at most one additional street. After the current street, bets are limited to half pot, pot or all-in, and raises are all-in. Each later street starts with the ranges implied by earlier actions, weighting each hand by how often the solver takes that line. The resulting EVs depend on those ranges and sizing options.

## Quality and resource checks

All inputs replayed in PokerKit and matched a unique private reference. Every retained hand had at least one possible opponent holding with positive weight after accounting for visible cards. For all **{coverage['river_ev_checks']}** river decisions where calling was legal, an independent calculation enumerated opponent hands and checked the call EV. The largest discrepancy was **{coverage['max_river_ev_error_chips']:.4f} chip** against a tolerance of 0.02 chip.

Selection skipped {rejected['duplicate or reserved']:,} duplicate or reserved candidates and {rejected['no compatible opponent']:,} with no compatible opponent hand. The generator continued through the seeded candidate order to fill the same seat, street and stack quotas. {failure_summary}

| Street | CPU seconds in accepted reference trees | Peak working set (MiB) |
| --- | ---: | ---: |
{peak_rows}

The working directory uses about {gib:.2f} GiB. CPU seconds add work across solver threads and cover the trees represented in the final set. The 25-position cap limits repeated situations from one postflop tree.

## Reuse

Run the validation command in the [benchmark guide](../benchmarks/strategic/v1/README.md). The [manifest](../benchmarks/strategic/v1/manifest.json) publishes hashes for the private ordered IDs, player inputs and references. The [coverage file](../benchmarks/strategic/v1/coverage.json) provides aggregate breakdowns. Keep the reserved position fingerprints out of future training and tuning datasets.
""", encoding="utf-8")
    print(f"Wrote {report}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=WORK)
    args = parser.parse_args()
    publish(args.output, ROOT)

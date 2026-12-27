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
    duplicates = sum(row["candidates"] for path in (work / "depths").glob("*/selection.jsonl")
                     for row in lines(path))
    report = root / "reports/strategic_benchmark_v1.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    rows = ["| Starting stack | Preflop | Flop | Turn | River | Total |",
            "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for depth, streets in coverage["stack_by_street"].items():
        values = [streets[s] for s in ("preflop", "flop", "turn", "river")]
        cells = " | ".join(str(n) for n in values)
        rows.append(f"| {depth} BB | {cells} | {sum(values)} |")
    counts = ", ".join(f"{action} {n:,}" for action, n in sorted(coverage["leading_action"].items()))
    peak_rows = "\n".join(f"| {st} | {coverage['cpu_seconds'][st]:,.1f} | {peak:,.1f} |"
                          for st, peak in coverage["peak_working_set_mib"].items())
    fail_counts = ", ".join(f"{kind} {n:,}" for kind, n in sorted(failures.items())) or "None"
    gib = sum(p.stat().st_size for p in work.rglob("*") if p.is_file()) / 1024**3
    report.write_text(
        f"""# Strategic benchmark v1

The frozen set contains **{public['positions']:,}** heads-up no-limit cash decisions from **{coverage['trees']}** reference trees. Each stack and street combination has 125 button decisions and 125 big blind decisions. Generation and validation ran locally with no model API calls.

{chr(10).join(rows)}

The leading solver action counts were {counts}. Estimates and frequencies are conditional on the pinned OpenSolver game and the observed betting line. Turn and river ranges include the action weights from the prior solved street. Every example is the first hand of a match.

## Quality and resource checks

All inputs replayed in PokerKit and matched a private reference. An independent calculation checked **{coverage['river_ev_checks']}** river calls with a largest discrepancy of **{coverage['max_river_ev_error_chips']:.4f} chip**. Selection encountered {duplicates:,} duplicate or reserved candidates. Recorded solver failures by cause were {fail_counts}.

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

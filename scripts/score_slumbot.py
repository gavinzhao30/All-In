"""Produce Markdown and JSON from portable Slumbot hand exports."""

import argparse
import json
from pathlib import Path

from src.all_in.slumbot.journal import write_json
from src.all_in.slumbot.scoring import load_hands, score


def _rate(value):
    return "—" if value is None else f"{value:+.2f}"


def _ci(row):
    return " to ".join(map(_rate, row["ci95"])) if row["ci95"] else "—"


def markdown(report):
    lines = [
        "# Slumbot results", "", f"Run **{report['run_id']}**", "",
        "| Seat | Included hands | Sessions | Net chips | Net BB | BB/100 | 95% CI | Interpretation |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for name, row in {"Overall": report["overall"], **report["by_seat"]}.items():
        lines.append(f"| {name} | {row['hands']} | {row['sessions']} | {row['net_chips']} | "
                     f"{row['net_bb']:+.2f} | {_rate(row['bb_per_100'])} | {_ci(row)} | "
                     f"{row['interpretation']} |")
    lines.extend(["", f"Settled {report['settled']} · Unresolved {report['unresolved']} · "
                  f"Excluded {report['excluded']} · Duplicate rows ignored {report['duplicates']} · "
                  f"Partial sessions {report['partial_sessions']}", ""])
    for reason, count in report["exclusions"].items():
        lines.append(f"- {count} excluded for `{reason}`")
    if "difference" in report:
        diff = report["difference"]
        other = report["reference"]
        lines.extend(["", "## Independent comparison", "",
                      f"Reference **{other['run_id']}** played {other['overall']['hands']} hands "
                      f"at {_rate(other['overall']['bb_per_100'])} BB/100. "
                      f"Candidate minus reference is {_rate(diff['bb_per_100'])} BB/100 "
                      f"(95% CI {_ci(diff)}, {diff['interpretation']})."])
    boot = report["bootstrap"]
    lines.extend(["", "## Method", "",
                  "Divide signed client winnings by the big blind, sum and multiply by 100 "
                  "over the included hand count. Each draw resamples whole sessions with replacement "
                  "and recomputes this ratio. Comparisons draw each model independently.", "",
                  f"{boot['method']}. Seed {boot['seed']}, {boot['samples']:,} draws. "
                  f"Intervals require at least {boot['minimum_sessions']} contributing sessions.", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hands", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = score(load_hands(args.hands), load_hands(args.reference) if args.reference else None)
    root = args.output or args.hands.parent
    root.mkdir(parents=True, exist_ok=True)
    write_json(root / "score.json", report)
    (root / "score.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report["overall"]))


if __name__ == "__main__":
    main()

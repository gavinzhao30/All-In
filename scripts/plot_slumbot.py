"""Render the three figures from offline audit output and chronological hand records."""

import argparse
import json
from itertools import accumulate
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator


INK = "#163147"
TEAL = "#087F73"
RED = "#B3402E"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.spines.left": False, "axes.spines.bottom": False, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK})


def panel(title, subtitle):
    fig, ax = plt.subplots(figsize=(10, 4.6))
    fig.subplots_adjust(left=.13, right=.95, bottom=.16, top=.77)
    fig.text(.06, .9, title, weight="bold", fontsize=17)
    fig.text(.06, .835, subtitle, fontsize=11)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=8)
    return fig, ax


def save(fig, folder, name):
    fig.savefig(folder / f"slumbot-{name}.png", dpi=145, facecolor="white")
    plt.close(fig)


def plot(report, hands, folder):
    folder.mkdir(parents=True, exist_ok=True)
    values = list(accumulate((row["net_bb"] for row in hands if row["included"]), initial=0))
    overall = report["overall"]
    fig, ax = panel("Cumulative winnings against Slumbot",
                    f"{overall['hands']:,} hands in deal order   /   Final return {values[-1]:+,.2f} BB")
    ax.grid(axis="y", color="#DFE7ED")
    ax.axhline(0, color=INK, lw=.9)
    ax.plot(values, color=TEAL, lw=1.25)
    ax.scatter(len(values)-1, values[-1], color=INK, zorder=3, clip_on=False)
    ax.set(xlabel="Hands played", ylabel="Net big blinds", xlim=(0, len(values)))
    save(fig, folder, "cumulative")

    plan = report["manifest"]["plan"]["protocol"]
    sessions = [n / plan["big_blind"] for n in report["session_net_chips"]]
    fig, ax = panel("Distribution of session returns",
                    f"{len(sessions)} sessions   /   {plan['hands_per_session']} hands per full session")
    ax.hist(sessions, bins="auto", color=TEAL, edgecolor="white")
    ax.axvline(0, color=INK, lw=1.2, ls="--")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(axis="y", color="#DFE7ED")
    ax.set(xlabel="Net big blinds per session", ylabel="Sessions")
    save(fig, folder, "sessions")

    fig, ax = panel("Win rate by seat", "Points show BB/100. Lines show 95% session bootstrap intervals.")
    ax.axvline(0, color=INK, ls="--", lw=1)
    ax.grid(axis="x", color="#DFE7ED")
    for i, row in enumerate([report["by_seat"]["BB"], report["by_seat"]["BTN"], overall]):
        rate = row["bb_per_100"]
        if rate is None:
            continue
        color = TEAL if rate >= 0 else RED
        if row["ci95"]:
            low, high = row["ci95"]
            ax.hlines(i, low, high, lw=3, color=color)
        ax.scatter(rate, i, s=85, color=color, zorder=3)
        ax.annotate(f"{rate:+.2f}", (rate, i), xytext=(0, 12), textcoords="offset points",
                    ha="center", weight="bold")
    ax.set(yticks=[0,1,2], yticklabels=["Big blind", "Button", "Overall"], ylim=(-.45,2.6),
           xlabel="Big blinds per 100 hands")
    ax.margins(x=.14)
    save(fig, folder, "seats")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("hands", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.hands.open(encoding="utf-8") as data:
        plot(json.loads(args.report.read_text(encoding="utf-8")), map(json.loads, data), args.output)

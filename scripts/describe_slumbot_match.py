"""Reproduce the descriptive tables in the Sol report from the audited v1 logs."""

import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


DATA = Path("runs/openai-competitive-v1")


def describe_hands():
    groups = defaultdict(list)
    actions = defaultdict(Counter)
    opens = defaultdict(Counter)
    responses = defaultdict(Counter)
    river_replies = Counter()
    with (DATA / "hands.jsonl").open(encoding="utf-8") as stream:
        for row in map(json.loads, stream):
            if not row["included"]:
                continue
            hand = row["visible"]
            result = hand["result"]
            moves = hand["action_history"][2:]  # Skip the two posted blinds.
            ending = "showdown" if result["showdown"] else moves[-1]["street"] + " fold"
            pot = result["final_pot"] / row["big_blind"]
            floor = max(size for size in (0, 5, 20, 50, 100, 400) if size <= pot)
            for key in (row["seat"], ending, f"pot band starting at {floor} BB"):
                groups[key].append(row["net_chips"])

            opening = moves[0]
            opens[opening["actor"]][(opening["action"], opening.get("amount"))] += 1
            if opening["action"] == "raise":
                responses["preflop", moves[1]["actor"]][moves[1]["action"]] += 1
                if moves[1]["action"] == "raise":
                    responses["facing 3-bet", opening["actor"]][moves[2]["action"]] += 1
                    groups[f'{row["seat"]} in 3-bet pots'].append(row["net_chips"])
            for index, move in enumerate(moves):
                street = move["street"]
                if move["actor"] == "player":
                    actions[street][move["action"]] += 1
                if move["action"] == "bet":
                    reply = moves[index + 1]
                    responses[street, reply["actor"]][reply["action"]] += 1
                    if street == "river" and reply["actor"] == "opponent" and reply["action"] == "raise":
                        river_replies[moves[index + 2]["action"]] += 1
                        groups["Slumbot raised Sol's river bet"].append(row["net_chips"])

    for key, chips in sorted(groups.items()):
        print(key, len(chips), "hands,", sum(x > 0 for x in chips), "wins,",
              sum(x < 0 for x in chips), "losses,", chips.count(0), "splits,",
              f"{sum(chips) / 100:+,.2f} BB")
    for label, counts in [("Button opens", opens), ("Sol actions", actions), ("Replies", responses)]:
        for key, group in counts.items():
            print(label, key, group.total(), dict(group))
    print("Sol facing a river raise after betting", dict(river_replies))


def describe_usage():
    by_hand = defaultdict(list)
    read_remainders = Counter()
    inputs = []
    archive = DATA / "excluded" / "slumbot-sol-v1.jsonl"
    with (
        gzip.open(DATA / "decisions.jsonl.gz", "rt", encoding="utf-8") as matched,
        archive.open(encoding="utf-8") as excluded,
    ):
        for stream in (matched, excluded):
            for row in map(json.loads, stream):
                usage = row.get("usage")
                if not usage:
                    continue
                total, cached = usage["input_tokens"], usage["cached_tokens"]
                inputs.append((total, cached))
                if cached:
                    read_remainders[total - cached] += 1
                if stream is matched:
                    by_hand[row["hand_number"]].append(total)

    for first in range(1, 51, 10):
        counts = [n for hand in range(first, first + 10) for n in by_hand[hand]]
        print(f"Hands {first}-{first + 9}", len(counts), "requests,",
              sum(counts), "input tokens, mean", round(mean(counts), 2))
    print("Mean input at hands 1 and 50", mean(by_hand[1]), mean(by_hand[50]))
    print("Non-read tokens on cache hits", dict(read_remainders))
    # Sensitivity estimate only. The journal lacks actual cache-write counts.
    for overhead in (150, 208, 250):
        writes = sum(max(0, total - overhead - cached) for total, cached in inputs
                     if total - overhead >= 1024)
        print(overhead, "tokens outside prefix,", writes, "assumed writes,",
              f"${writes * 0.50 / 1_000_000:.6f} estimated premium")


if __name__ == "__main__":
    describe_hands()
    describe_usage()

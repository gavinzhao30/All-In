"""Complete the frozen v1 evaluation. Only --live can send paid requests."""

import argparse
import json
import os
from collections import Counter
from decimal import Decimal

from scripts.generate_preflop import digest
from scripts.run_openai_pilot import (
    FROZEN_V1, ROOT, TECHNICAL_RETRIES, JournalReader, has_reply, prepare,
)
from src.all_in.clients import DecisionClient, MockClient, OpenAIClient
from src.all_in.clients.budget import Usage
from src.all_in.clients.decision import validate_reply
from src.all_in.clients.openai_client import Reply
from scripts.score_technical import build_report


def partition(turns, pilot):
    remaining = [key for key in turns if key not in pilot]
    streets = Counter(turns[key]["table"]["street"] for key in remaining)
    if len(remaining) != 90 or streets != dict(preflop=22, flop=23, turn=23, river=22):
        raise ValueError("Unexpected main evaluation schedule.")
    return remaining


def inspect(client, turns, ids, *, complete):
    """Validate saved results before spending or combining either batch."""
    log = client.log
    if not log.latest.keys() <= set(ids):
        raise ValueError("Unexpected position in journal.")
    grouped = {}
    for entry in log.outcomes:
        key = entry["decision_id"]
        turn = turns[key]
        if (entry["case_id"] != key or entry["input_sha256"] != digest(turn)
                or entry["run_id"] != client.run_id):
            raise ValueError(f"{key} does not match the frozen input.")
        if not has_reply(entry):
            continue
        if client.transport.mode == "live" and entry["returned_model"] != client.settings.model:
            raise ValueError(f"Unexpected model for {key}.")
        # Reapply the checker to the unchanged text. Preserve API completion failures.
        status = entry["status"]
        envelope = status if status in ("incomplete", "unexpected_output", "refusal") else "completed"
        checked = validate_reply(turn, Reply(entry["raw_reply"], None, envelope))
        if checked != (status, entry["action"], entry["chips_added"]):
            raise ValueError(f"Reply and recorded checks disagree for {key}.")
        if entry["usage"] is not None:
            cost = client.budget.cost(Usage(**entry["usage"]))
            if cost != Decimal(entry["cost_usd"]):
                raise ValueError(f"Incorrect cost for {key}.")
        replies = grouped.setdefault(key, [])
        if replies and replies[-1]["status"] == "valid":
            raise ValueError(f"Duplicate decision for {key}.")
        replies.append(entry)
    if complete:
        pending = [k for k in ids if k not in grouped or not has_reply(log.latest[k])]
        if pending:
            raise ValueError(f"Incomplete {client.run_id}. Pending {len(pending)}, first {pending[0]}.")
    return grouped


def run(transport, *, log_dir=ROOT / "runs", read_only=False, pilot_only=False):
    settings, prompt, turns, pilot = prepare()
    remaining = partition(turns, pilot)
    mode = transport.mode

    def open_batch(batch, existing):
        name = f"technical-{batch}-v1-{mode}"
        path = log_dir / (name + ".jsonl")
        if existing and (not path.is_file() or not path.stat().st_size):
            raise FileNotFoundError(f"Missing decision journal for {name}.")
        return DecisionClient(transport, settings=settings, run_id=name,
                              suite_digest=FROZEN_V1, log_dir=log_dir)

    # Live runs must reuse the exact pilot. A mock rehearsal can create its own.
    with open_batch("pilot", mode == "live" or read_only) as client:
        if mode == "mock" and not read_only:
            for key in pilot:
                client.decide(turns[key], decision_id=key, case_id=key,
                              technical_retries=TECHNICAL_RETRIES)
        first = inspect(client, turns, pilot, complete=True)
        if client.prompt != prompt:
            raise ValueError("Pilot instructions changed.")
    print("Verified 10 pilot decisions. Scheduled 90 distinct positions.", flush=True)
    if pilot_only:
        return

    with open_batch("main", read_only) as client:
        if client.prompt != prompt:
            raise ValueError("Main instructions changed.")
        if not read_only:
            inspect(client, turns, remaining, complete=False)
            for index, key in enumerate(remaining, 1):
                record = client.decide(turns[key], decision_id=key, case_id=key,
                                       technical_retries=TECHNICAL_RETRIES)
                if not has_reply(record):
                    raise RuntimeError(f"Paused at {key} ({record['status']}). "
                                       "Inspect the journal before resuming.")
                if mode == "live" and record["returned_model"] != settings.model:
                    raise ValueError(f"Unexpected model for {key}.")
                print(f"{index}/90 {key} {record['status']} "
                      f"main metered USD {client.budget.spent}", flush=True)
        main = inspect(client, turns, remaining, complete=True)

    return build_report(settings, prompt, turns, pilot, first | main, mode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--live", action="store_true",
                       help="Run only the remaining 90 with the uncapped pilot settings.")
    group.add_argument("--check", action="store_true", help="Verify the live pilot offline.")
    group.add_argument("--report", action="store_true", help="Read the two live journals offline.")
    parser.add_argument("--write-json", action="store_true",
                        help="With --report, refresh the combined GitHub data file.")
    args = parser.parse_args()
    if args.write_json and not args.report:
        parser.error("--write-json requires --report")
    if args.check or args.report:
        report = run(JournalReader(), read_only=True, pilot_only=args.check)
    else:
        transport = (OpenAIClient(proxy_url=os.getenv("ALLIN_HTTPS_PROXY"))
                     if args.live else MockClient())
        report = run(transport)
    if report:
        print(json.dumps(report["overall"], indent=2))
        if args.write_json:
            path = ROOT / "reports/openai_technical_v1.json"
            path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

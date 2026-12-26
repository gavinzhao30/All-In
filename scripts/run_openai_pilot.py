"""Run the ten fixed ALLIN-11 turns. Default to an isolated offline rehearsal."""

import argparse
import hashlib
import json
import os
from collections import Counter
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from scripts.generate_preflop import digest
from scripts.validate_benchmark import DEFAULT_OUTPUT, FROZEN_V1, read, validate_complete
from src.all_in.clients import DecisionClient, MockClient, OpenAIClient, Settings
from src.all_in.clients.budget import Budget, Usage
from src.all_in.clients.decision import TRANSIENT_ERRORS


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/openai_pilot.json"
MANIFEST = ROOT / "benchmarks/pilots/technical_pilot_v1.json"
PILOT_HASH = "2c37ff0838e17ea55b570e7fabcbfd3167d3620821441116e364e22fb089121a"
SETTINGS_HASH = "a70c53fc04899305412e5ffff8fd05964535ff87f9326360fb35023f9f581d6e"
TECHNICAL_RETRIES = 3


def has_reply(record):
    return (record["event"] == "result"
            and record["status"] not in TRANSIENT_ERRORS | {"context_overflow"}
            and not record["status"].startswith("http_"))


def prepare():
    settings = Settings.load(CONFIG)
    manifest = read(MANIFEST)
    if digest(asdict(settings)) != SETTINGS_HASH or settings.max_retries != 0:
        raise ValueError("Pilot settings differ from the frozen configuration.")
    if digest(manifest) != PILOT_HASH or manifest["suite_sha256"] != FROZEN_V1:
        raise ValueError("Pilot selection changed.")
    prompt_file = ROOT / "prompts" / (settings.prompt_version + ".txt")
    prompt = prompt_file.read_text(encoding="utf-8").strip()
    if hashlib.sha256(prompt.encode()).hexdigest() != manifest["prompt_sha256"]:
        raise ValueError("Prompt changed.")
    entries = validate_complete()
    turns = {e["id"]: read(DEFAULT_OUTPUT / e["file"]) for e in entries}
    ids = manifest["case_ids"]
    if len(ids) != 10 or len(set(ids)) != 10 or not set(ids) <= turns.keys():
        raise ValueError("Expected ten distinct technical positions.")
    return settings, prompt, turns, ids


def forecast(settings, prompt, turns, results):
    """Estimate remaining v1 spend, weighting long histories by their actual prevalence."""
    budget = Budget(settings)
    measured = {r["case_id"]: Usage(**r["usage"]) for r in results if r.get("usage")}
    attempted = {r["case_id"] for r in results}
    if len(attempted) != 10:
        return None
    remaining = Decimal(0)
    typical_hundred = Decimal(0)
    # Estimate input tokens from compact prompt bytes within each history group.
    # Assume no future cache hits. Reasoning is included in observed output.
    for history in (False, True):
        sizes = {
            key: len(prompt.encode()) + len(json.dumps(turn, sort_keys=True,
                                                       separators=(",", ":")).encode())
            for key, turn in turns.items() if bool(turn["match_history"]) == history
        }
        sample = sizes.keys() & measured.keys()
        if not sample:
            return None
        pending = sizes.keys() - attempted
        input_rate = Decimal(sum(measured[k].input_tokens for k in sample)) / sum(
            sizes[k] for k in sample)
        output_mean = Decimal(sum(measured[k].output_tokens for k in sample)) / len(sample)
        remaining += (input_rate * sum(sizes[k] for k in pending) * budget.input
                      + output_mean * len(pending) * budget.output) / 1_000_000
        typical_hundred += (input_rate * sum(sizes.values()) * budget.input
                            + output_mean * len(sizes) * budget.output) / 1_000_000
    return {"remaining_90": remaining, "hypothetical_remaining_990": remaining + 9 * typical_hundred}


def summarize(settings, prompt, turns, attempts, mode):
    # The private journal handles reservations. Only model replies enter the report.
    replies = [r for r in attempts if has_reply(r)]
    first, latest = {}, {}
    for r in replies:
        first.setdefault(r["case_id"], r)
        latest[r["case_id"]] = r
    results = list(latest.values())
    known = [r for r in replies if r.get("usage") is not None]
    spend = sum((Decimal(r["cost_usd"]) for r in known), Decimal(0))
    usage = {field: sum(r["usage"][field] for r in known) for field in Usage.__annotations__}
    status = Counter(r["status"] for r in results)
    latencies = [r["latency_ms"] for r in results]
    summary = {
        "mode": mode, "scheduled": 10, "positions_with_reply": len(results),
        "first_reply_passes": sum(r["status"] == "valid" for r in first.values()),
        "outcomes": dict(status), "metered_results": len(known), "tokens": usage,
        "mean_latency_ms": round(sum(latencies) / len(latencies), 3) if latencies else None,
        "known_cost_usd": str(spend),
        "unmetered_replies": len(replies) - len(known),
    }
    if mode == "live":
        estimate = forecast(settings, prompt, turns, results)
        if estimate:
            estimate["total_100"] = spend + estimate["remaining_90"]
            estimate["hypothetical_1000"] = spend + estimate["hypothetical_remaining_990"]
        summary["cost_usd"] = ({k: format(v, ".9f") for k, v in estimate.items()}
                               if estimate else None)
    return summary


def run(transport, *, log_dir=ROOT / "runs", report_only=False):
    settings, prompt, turns, ids = prepare()
    mode = "live" if report_only else transport.mode
    run_id = "technical-pilot-v1-" + mode
    if report_only and not (log_dir / (run_id + ".jsonl")).is_file():
        raise FileNotFoundError("No live pilot journal found.")
    # Read-only reporting never calls decide or constructs an authenticated client.
    with DecisionClient(transport, settings=settings, run_id=run_id,
                        suite_digest=FROZEN_V1, log_dir=log_dir) as client:
        if client.prompt != prompt or not client.log.latest.keys() <= set(ids):
            raise ValueError("Run does not match the pilot.")
        for key in ids:
            if report_only:
                record = client.log.latest.get(key)
                if record is None:
                    continue
            else:
                record = client.decide(turns[key], decision_id=key, case_id=key,
                                       technical_retries=TECHNICAL_RETRIES)
            if record["input_sha256"] != digest(turns[key]) or record["case_id"] != key:
                raise ValueError("Pilot record mismatch.")
            if not has_reply(record):
                if report_only:
                    continue
                # Stop on an outage. Resume with the same ID when service returns.
                break
            print(key, record["status"], record.get("latency_ms"), "ms",
                  "USD", record.get("cost_usd"), "reused" if record.get("reused") else "",
                  flush=True)
        return summarize(settings, prompt, turns, client.log.outcomes, mode)


class JournalReader:
    mode = "live"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--live", action="store_true",
                       help="Use OpenAI with no dollar cap. Retry technical failures only.")
    group.add_argument("--report", action="store_true",
                       help="Read the existing live journal without sending requests.")
    args = parser.parse_args()
    if args.report:
        summary = run(JournalReader(), report_only=True)
    else:
        transport = (OpenAIClient(proxy_url=os.getenv("ALLIN_HTTPS_PROXY"))
                     if args.live else MockClient())
        summary = run(transport)
    print(json.dumps(summary, indent=2))
    if sum(summary["outcomes"].values()) != 10:
        raise SystemExit("Incomplete pilot. Inspect the local journal.")
    if summary["unmetered_replies"]:
        print("Totals exclude replies without usage data.")


if __name__ == "__main__":
    main()

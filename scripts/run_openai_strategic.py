"""Collect the frozen strategic baseline. Only --live opens a network connection."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from decimal import Decimal
import hashlib
import json
import os
import threading
import time

from scripts.generate_strategic_benchmark import read
from scripts.run_openai_pilot import has_reply
from scripts.score_strategic import MANIFEST, ROOT, load_cases, load_rules
from scripts.solve_preflop import write
from scripts.strategic_positions import digest
from scripts.validate_strategic_scoring import synthetic
from src.all_in.clients import DecisionClient, MockClient, OpenAIClient, Settings
from src.all_in.clients.decision import TRANSIENT_ERRORS, _payload
from src.all_in.scoring.aggregate import summarize
from src.all_in.scoring.strategic import score_position
from src.all_in.clients.openai_client import Reply
from src.all_in.solvers.ev import loss

CONFIG = ROOT / "configs/openai_strategic_v1.json"
RUNS = ROOT / "runs/openai-strategic-v1"
PILOT = 100
SHARDS = 100
CONFIG_HASH = "e82223f9a629959971a45c518915e78914d770776f73265f959a272dd8d1ae3e"
BENCHMARK_HASH = "b3bdf5e0962a5d6e73bd8f5e21b027bb1f77c5667e6618603b2bac0f31e33cc6"
OUTLIER_HASH = "e1bc7d65ba0951bfa10e6a7241100795b5666b8a4178b6058ae66225357c81bc"


def prepare():
    settings = Settings.load(CONFIG)
    cases = load_cases()
    rules = load_rules()
    prompt = (ROOT / "prompts" / (settings.prompt_version + ".txt")).read_text(encoding="utf-8").strip()
    prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
    manifest = read(MANIFEST)
    if (digest(asdict(settings)) != CONFIG_HASH or digest(manifest) != BENCHMARK_HASH
            or prompt_hash != read(ROOT / "benchmarks/pilots/technical_pilot_v1.json")["prompt_sha256"]):
        raise ValueError("Frozen strategic run configuration changed.")
    # Define the diagnostic subset from the solver alone, before collecting replies.
    outliers = []
    for entry in synthetic(cases, "preferred"):
        turn, ref = cases[entry["id"]]
        ev = loss(ref["strategy"], json.loads(entry["raw_reply"]),
                  turn["game"]["big_blind"], turn["table"]["pot"])
        if ev["loss_bb"] > 10:
            outliers.append(entry["id"])
    if digest(outliers) != OUTLIER_HASH:
        raise ValueError("ALLIN-92 sensitivity set changed.")
    first = next(iter(cases.values()))[0]
    request = _payload(settings, prompt, first)
    if json.loads(request["input"]) != first or request["instructions"] != prompt:
        raise ValueError("Unexpected model input.")
    plan = dict(benchmark=manifest, settings=asdict(settings), prompt_sha256=prompt_hash,
                scoring_sha256=digest(rules), ids=list(cases), sensitivity_ids=outliers,
                pilot=PILOT, shards=SHARDS)
    return settings, cases, plan


def collect_one(client, key, turn):
    """Retry only transport failures. A model's first response is final."""
    previous = client.log.latest.get(key)
    if previous and has_reply(previous):
        return previous
    if previous and previous["event"] == "start":
        raise RuntimeError(f"Unresolved in-flight request for {key}.")
    for attempt in range(4):
        if attempt:
            time.sleep(client.settings.retry_delay_seconds * 2**(attempt - 1))
        record = client.decide(turn, decision_id=key, case_id=key,
                               technical_retries=1 if previous else 0)
        if has_reply(record):
            return record
        if record["status"] not in TRANSIENT_ERRORS:
            break
        previous = record
    raise RuntimeError(f"{key} pending after {record['status']}. Resume the same run.")


def model_reply(entry):
    status = entry["status"]
    envelope = status if status in ("refusal", "incomplete", "unexpected_output") else "completed"
    return Reply(entry["raw_reply"], None, envelope)


def collect(transport, settings, cases, plan, directory, workers, pilot_only=False):
    directory.mkdir(parents=True, exist_ok=True)
    frozen = directory / "plan.json"
    if frozen.exists() and read(frozen) != plan:
        raise ValueError("Existing schedule changed.")
    if not frozen.exists():
        write(frozen, plan)
    signature = digest(plan)
    stop = threading.Event()
    lock = threading.Lock()
    finished = {}
    started = time.monotonic()
    ids = plan["ids"]
    pilot = plan["pilot"]
    shards = plan["shards"]
    rules = load_rules()

    def worker(index, batch):
        name = f"decisions-{index:03d}"
        with DecisionClient(transport, settings=settings, log_dir=directory,
                            run_id=name, suite_digest=signature) as client:
            if hashlib.sha256(client.prompt.encode()).hexdigest() != plan["prompt_sha256"]:
                raise ValueError("Prompt changed during run.")
            if not client.log.latest.keys() <= set(ids[index::shards]):
                raise ValueError("Unexpected ID in journal.")
            for key in batch:
                if stop.is_set():
                    return
                turn = cases[key][0]
                result = collect_one(client, key, turn)
                if result["input_sha256"] != digest(turn) or result["case_id"] != key:
                    raise ValueError("Journal differs from the frozen player view.")
                if transport.mode == "live" and result["returned_model"] != settings.model:
                    raise ValueError(f"Unexpected returned model {result['returned_model']}.")
                with lock:
                    finished[key] = result
                    if len(finished) % 50 == 0 or len(finished) == 1:
                        spend = sum(Decimal(r["cost_usd"] or "0") for r in finished.values())
                        print(f"{len(finished)}/{len(ids)} replies, USD {spend:.6f}, "
                              f"{time.monotonic()-started:.0f}s this invocation", flush=True)

    def phase(start, end, concurrency):
        groups = [[] for _ in range(shards)]
        for offset in range(start, end):
            groups[offset % shards].append(ids[offset])
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(worker, i, group) for i, group in enumerate(groups) if group]
            try:
                for future in as_completed(futures):
                    future.result()
            except BaseException:
                stop.set()
                for future in futures:
                    future.cancel()
                raise

    phase(0, pilot, min(4, workers))
    rows = [score_position(*cases[k], model_reply(finished[k]), rules) for k in ids[:pilot]]
    totals = summarize(rows)
    metered = sum(Decimal(r["cost_usd"] or 0) for r in finished.values())
    checkpoint = dict(overall=totals, pilot_usd=str(metered),
                      forecast_usd=str(metered * len(ids) / pilot),
                      mean_ms=sum(r["latency_ms"] for r in finished.values()) / pilot,
                      tokens={k: sum((r["usage"] or {}).get(k, 0) for r in finished.values())
                              for k in ("input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens")})
    write(directory / "pilot.json", checkpoint)
    print("Pilot", totals["outcomes"], "projected USD", checkpoint["forecast_usd"], flush=True)
    if not pilot_only:
        if not totals["legal"] or any(r["usage"] is None for r in finished.values()):
            raise RuntimeError("Inspect pilot format and metering before expanding.")
        phase(pilot, len(ids), workers)
    return finished


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Send paid OpenAI requests.")
    parser.add_argument("--pilot-only", action="store_true")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, SHARDS+1))
    args = parser.parse_args()
    settings, cases, plan = prepare()
    transport = OpenAIClient(proxy_url=os.getenv("ALLIN_HTTPS_PROXY")) if args.live else MockClient()
    collect(transport, settings, cases, plan, RUNS / transport.mode, args.workers, args.pilot_only)

"""Score saved decisions offline. No transport, credentials or solver process required."""

import argparse
import json
from pathlib import Path

from scripts.generate_strategic_benchmark import WORK, output_lines, read
from scripts.run_openai_pilot import has_reply
from scripts.solve_preflop import write
from scripts.strategic_positions import digest, encoded
from scripts.validate_strategic_benchmark import lines
from src.all_in.clients.logging import identifier
from src.all_in.clients.openai_client import Reply
from src.all_in.scoring.aggregate import aggregate
from src.all_in.scoring.strategic import score_position
from src.all_in.solvers.opensolver_client import ROOT, checksum, settings

RULES = ROOT / "configs/strategic_scoring_v1.json"
MANIFEST = ROOT / "benchmarks/strategic/v1/manifest.json"
RULES_SHA256 = "5c38bbcbbe6af0eff885c391eae11502e727f16b48c2e987e4dcf48354d298db"


def load_rules():
    rules = read(RULES)
    if digest(rules) != RULES_SHA256:
        raise ValueError("Scoring v1 rules changed. Version new rules before use.")
    return rules


def load_cases(work=WORK, count=None):
    public = read(MANIFEST)
    private = read(work / "manifest.json")
    ids = private.pop("ordered_ids")
    expected = {k: v for k, v in public.items()
                if k not in ("positions", "order_sha256", "coverage_sha256")}
    if (len(ids) != public["positions"] or len(set(ids)) != len(ids)
            or digest(ids) != public["order_sha256"] or digest(settings()) != public["config_sha256"]
            or private != expected):
        raise ValueError("Benchmark manifest mismatch.")
    if count is not None and not 1 <= count <= len(ids):
        raise ValueError("Invalid selection size.")
    inputs, refs = work / "inputs.jsonl", work / "references.jsonl"
    for path in (inputs, refs):
        if checksum(path) != public[path.stem + "_sha256"]:
            raise ValueError(f"Frozen {path.name} hash mismatch.")
    cases = {}
    for key, item, ref in zip(ids, lines(inputs), lines(refs), strict=True):
        if item["id"] != key or ref["id"] != key:
            raise ValueError("Position ID mismatch.")
        if count is None or len(cases) < count:
            cases[key] = (item["turn"], ref)
    return cases


def first_replies(records, cases):
    """Accept either one raw response per ID or one sequential DecisionClient journal."""
    replies = {}
    if not records or records[0].get("event") != "run":
        for record in records:
            if set(record) - {"id", "raw_reply", "input_sha256"}:
                raise ValueError("Expected compact reply records or a full journal with a header.")
            key = record["id"]
            if key not in cases or key in replies or not isinstance(record["raw_reply"], str):
                raise ValueError(f"Unknown ID, duplicate or missing raw text for {key}.")
            if "input_sha256" in record and record["input_sha256"] != digest(cases[key][0]):
                raise ValueError(f"Input changed for {key}.")
            replies[key] = Reply(record["raw_reply"], None)
        return replies

    header = records[0]
    if header.get("version") != 1:
        raise ValueError("Unknown journal version.")
    pending = None
    attempts = {}
    for record in records[1:]:
        key = record["decision_id"]
        if (record["run_id"] != header["run_id"] or key not in cases
                or record["case_id"] not in (None, key)
                or record["input_sha256"] != digest(cases[key][0])):
            raise ValueError(f"Unexpected run or input for {key}.")
        event = record["event"]
        if event in ("start", "blocked"):
            if pending or record["attempt"] != attempts.get(key, 0) + 1:
                raise ValueError(f"Conflicting attempt for {key}.")
            if event == "blocked":
                continue
            if record["input"] != encoded(cases[key][0]).decode():
                raise ValueError(f"Changed request for {key}.")
            pending = (key, record["attempt"])
            attempts[key] = record["attempt"]
            continue
        if event != "result" or pending != (key, record["attempt"]):
            raise ValueError(f"Unmatched result for {key}.")
        pending = None
        if not has_reply(record):
            if record["raw_reply"] is not None:
                raise ValueError(f"Transport failure contains model output for {key}.")
            continue
        if key in replies:
            continue
        status = record["status"]
        envelope = status if status in ("incomplete", "unexpected_output", "refusal") else "completed"
        replies[key] = Reply(record["raw_reply"], None, envelope)
    return replies


def evaluate(cases, records):
    rules = load_rules()
    replies = first_replies(records, cases)
    rows = [score_position(turn, ref, replies.get(key), rules)
            for key, (turn, ref) in cases.items()]
    cfg = settings()
    summary = aggregate(rows, sorted(cfg["positions_by_stack_bb"], key=float))
    summary.update(scoring_version=rules["version"], scoring_sha256=digest(rules),
                   benchmark_sha256=digest(read(MANIFEST)), selected_ids_sha256=digest(list(cases)),
                   full_benchmark=len(cases) == cfg["benchmark_positions"])
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replies", type=Path)
    parser.add_argument("--name", required=True, type=identifier)
    parser.add_argument("--count", type=int, help="Evaluate a prefix of the frozen order.")
    parser.add_argument("--benchmark", type=Path, default=WORK)
    args = parser.parse_args()
    directory = ROOT / "runs/strategic-scores" / args.name
    if args.replies.resolve() in (directory / "scores.jsonl", directory / "summary.json"):
        parser.error("Use a separate input journal.")
    cases = load_cases(args.benchmark, args.count)
    records = lines(args.replies)
    rows, summary = evaluate(cases, records)
    summary.update(name=args.name, journal_sha256=digest(records), scores_sha256=digest(rows))
    directory.mkdir(parents=True, exist_ok=True)
    output_lines(directory / "scores.jsonl", rows)
    write(directory / "summary.json", summary)
    print(json.dumps(summary["overall"], indent=2))
    print("Complete" if summary["complete"] else "Incomplete", directory)
    if not summary["complete"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

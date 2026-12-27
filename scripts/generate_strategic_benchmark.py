"""Generate the private 5,000-decision OpenSolver benchmark and resume by tree."""

import argparse
from collections import Counter
import json
from pathlib import Path

from scripts.benchmark_solver import ROUNDS, check_result
from scripts.solve_preflop import OUTPUT as FEASIBILITY, run_preflop, write
from scripts.strategic_positions import DECK, choose, digest, encoded, excluded_inputs, seeded
from scripts.strategic_solver import preflop_lines, preflop_nodes, solve_board
from src.all_in.solvers.opensolver_client import ROOT, SolverError, checksum, settings


WORK = ROOT / "runs/strategic-v1"
PLAN = ROOT / "configs/strategic_benchmark_v1.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def append(path, row):
    with path.open("ab") as handle:
        handle.write(encoded(row) + b"\n")


def output_lines(path, rows):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as handle:
        for row in rows:
            handle.write(encoded(row) + b"\n")
    tmp.replace(path)


def source_at(cfg, chips, work):
    local = dict(cfg, stack=chips)
    if chips in (cfg["stack"], 1250):
        raw = FEASIBILITY if chips == cfg["stack"] else FEASIBILITY / "short"
        if (raw / "preflop-source.json").exists():
            return run_preflop(local, reuse=True, output=raw)
    return run_preflop(local, reuse=True, output=work / "preflop" / str(chips), benchmark=True)


def solve_with_retry(cfg, street, board, prior, ranges, order, seed, detail):
    for attempt in range(2):
        try:
            return solve_board(cfg, street, board, prior, ranges, order,
                               seeded(*seed), detail)
        except (TimeoutError, BrokenPipeError) as error:
            if attempt:
                raise
            print(f"Retrying {street} after {error}", flush=True)


def run_depth(cfg, plan, work, depth, exclusions):
    chips = int(float(depth) * cfg["big_blind"])
    local = dict(cfg, stack=chips)
    out = work / "depths" / str(chips)
    out.mkdir(parents=True, exist_ok=True)
    identity = digest([local, plan])
    lock = out / "plan.json"
    if lock.exists() and read(lock)["hash"] != identity:
        raise ValueError(f"Existing cache for {depth} BB uses a different plan.")
    write(lock, {"hash": identity})
    source = source_at(cfg, chips, work)
    check_result(source["results"], source["target_chips"], 0)
    counts = {st: {"BTN": plan["per_depth_street"] // 2, "BB": plan["per_depth_street"] // 2}
              for st in ROUNDS}
    rows = {st: [] for st in ROUNDS}
    seen = set(exclusions)
    selection_log = out / "selection.jsonl"
    selection_log.write_bytes(b"")
    rejection_log = out / "solve-failures.jsonl"

    def record(st, tree_id, board, prior, nodes, limit, rng):
        accepted, duplicates = choose(local, st, board, prior, nodes, rng, seen, limit, counts[st])
        for row in accepted:
            row["reference"]["tree"] = tree_id
        rows[st].extend(accepted)
        if duplicates:
            append(selection_log, {"tree": tree_id, "reason": "duplicate or reserved",
                                   "candidates": duplicates})
        return len(accepted)

    pre = preflop_nodes(local, source)
    path = out / "preflop.json"
    if not path.exists():
        write(path, {**{k: source[k] for k in ("commands", "results", "metrics", "target_chips")},
                     "nodes": pre, "source_signature": source["signature"]})
    record("preflop", f"{chips}/preflop", [], [], pre, plan["per_depth_street"],
           seeded(plan["seed"], depth, "preflop"))
    if sum(counts["preflop"].values()):
        raise ValueError(f"Insufficient preflop coverage at {depth} BB.")
    print(f"{depth} BB: preflop {len(rows['preflop'])}", flush=True)

    for job in range(plan["maximum_board_families_per_depth"]):
        if all(not sum(counts[s].values()) for s in ROUNDS):
            break
        rng = seeded(plan["seed"], depth, job)
        exits = preflop_lines(source, chips, rng)
        path, ranges = exits[job % len(exits)]
        prior = [path]
        # Preselect the runout independently of solver timing and caching.
        runout = rng.sample(DECK, 5)
        board = runout[:3]
        for st in ROUNDS[1:]:
            tree_id = f"{chips}/{job:04d}-{st}"
            dest = out / f"{job:04d}-{st}.json"
            detail = digest([identity, source["signature"], board, prior, ranges])
            if dest.exists():
                tree = read(dest)
                if tree["detail"] != detail:
                    raise ValueError(f"Incompatible tree {tree_id}.")
            elif dest.with_suffix(".failed").exists():
                break
            else:
                print(f"{depth} BB: solving {st} family {job+1}", flush=True)
                try:
                    tree = solve_with_retry(local, st, board, prior, ranges,
                                            source["replies"]["show_hand_order"],
                                            (plan["seed"], depth, job, st), detail)
                except (SolverError, TimeoutError, BrokenPipeError, ValueError) as exc:
                    failure = {"tree": tree_id, "reason": str(exc)}
                    append(rejection_log, failure)
                    write(dest.with_suffix(".failed"), failure)
                    break
                write(dest, tree)
            if sum(counts[st].values()):
                n = record(st, tree_id, board, prior, tree["nodes"], plan["positions_per_postflop_tree"],
                           seeded(plan["seed"], depth, job, st, "selection"))
                print(f"{depth} BB: {st} {len(rows[st])} (+{n})", flush=True)
            if not tree["next_path"] or st == "river":
                break
            path, ranges = tree["next_path"]
            prior = [*prior, path]
            board = runout[:len(board)+1]
        write(out / "progress.json", {"remaining": counts, "latest_family": job+1})
    if any(sum(v.values()) for v in counts.values()):
        raise ValueError(f"Coverage gap at {depth} BB: {counts}")
    write(out / "selected.json", rows)


def bundle(cfg, plan, work):
    cells = {}
    for depth in sorted(cfg["positions_by_stack_bb"], key=float):
        chips = int(float(depth) * cfg["big_blind"])
        path = work / "depths" / str(chips) / "selected.json"
        if not path.exists():
            raise ValueError(f"Run {depth} BB generation before freezing.")
        for street, entries in read(path).items():
            rng = seeded(plan["seed"], depth, street, "evaluation")
            rng.shuffle(entries)
            cells[(depth, street)] = entries
    order = list(cells)
    seeded(plan["seed"], "evaluation cells").shuffle(order)
    records = [cells[key][i] for i in range(plan["per_depth_street"]) for key in order]
    ids = [row["id"] for row in records]
    if len(ids) != cfg["benchmark_positions"] or len(set(ids)) != len(ids):
        raise ValueError("Incomplete or duplicate ID list.")
    manifest = work / "manifest.json"
    if manifest.exists():
        old = read(manifest)
        if (old["ordered_ids"] != ids or old["config_sha256"] != digest(cfg)
                or old["plan"] != plan or checksum(work / "inputs.jsonl") != old["inputs_sha256"]
                or checksum(work / "references.jsonl") != old["references_sha256"]):
            raise ValueError("Frozen data has changed. Use a new output directory.")
        print("The frozen manifest and input hashes still match.", flush=True)
        return
    output_lines(work / "inputs.jsonl", ({"id": r["id"], "turn": r["turn"]} for r in records))
    output_lines(work / "references.jsonl", (r["reference"] for r in records))
    write(manifest, {"version": 1, "plan": plan, "solver": cfg["version"],
                                  "solver_sha256": cfg["windows_solver_sha256"],
                                  "flop_subset_sha256": cfg["subset_sha256"],
                                  "config_sha256": digest(cfg), "ordered_ids": ids,
                                  "inputs_sha256": checksum(work / "inputs.jsonl"),
                                  "references_sha256": checksum(work / "references.jsonl")})
    print(f"Wrote {len(ids)} frozen decisions to {work}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stack", action="append", help="Generate only the named depth in BB.")
    parser.add_argument("--freeze", action="store_true", help="Freeze completed depths.")
    parser.add_argument("--output", type=Path, default=WORK)
    args = parser.parse_args()
    cfg = settings()
    plan = read(PLAN)
    if any(n != len(ROUNDS)*plan["per_depth_street"] for n in cfg["positions_by_stack_bb"].values()):
        raise ValueError("Stack quotas and plan disagree.")
    if args.freeze:
        bundle(cfg, plan, args.output)
        return
    exclusions = excluded_inputs(ROOT, cfg)
    for depth in args.stack or sorted(cfg["positions_by_stack_bb"], key=float):
        if depth not in cfg["positions_by_stack_bb"]:
            parser.error(f"Unknown stack depth {depth}.")
        run_depth(cfg, plan, args.output, depth, exclusions)
    if not args.stack:
        bundle(cfg, plan, args.output)


if __name__ == "__main__":
    main()

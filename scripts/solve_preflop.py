"""Persist the expensive preflop solve separately from all downstream work."""

import hashlib
import json
import time

from src.all_in.solvers.opensolver_client import (
    ROOT, OpenSolverClient, checksum, executable, preflop_script, settings,
)
from src.all_in.solvers.position_adapter import node_id, sample_turn


OUTPUT = ROOT / "runs/opensolver-v2"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def signature(commands, cfg, target):
    inputs = [cfg["windows_solver_sha256"], commands, target, cfg["threads"]]
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


def checked_exe(cfg):
    exe = executable()
    if checksum(exe) != cfg["windows_solver_sha256"]:
        raise ValueError("Unexpected solver binary.")
    return exe


def run_preflop(cfg, reuse=False, output=OUTPUT, *, benchmark=False):
    start = time.perf_counter()
    exe = checked_exe(cfg)
    commands = preflop_script(exe, cfg)
    sample_nodes = [node_id(sample_turn(cfg, "preflop", hand))
                    for hand in cfg["cases"]["preflop"]["decisions"]]
    target = cfg["quality"]["preflop_bb_per_100"] * cfg["big_blind"] / 100
    key = signature(commands, cfg, target)
    dest = output / "preflop-source.json"
    if reuse and dest.exists():
        data = json.loads(dest.read_text(encoding="utf-8"))
        if (data["signature"] == key and data["commands"] == commands
                and all("show_node " + node in data["replies"] for node in sample_nodes)
                and (not benchmark or data.get("benchmark"))
                and data["target_chips"] == target
                and 0 <= data["results"]["Exploitable for"] <= target + 0.0005):
            return data
    last = start

    def progress(line):
        nonlocal last
        now = time.perf_counter()
        if now - last >= 15:
            print(f"Preflop {now-start:.1f}s {line} chips", flush=True)
            last = now

    with OpenSolverClient(exe, cfg["timeout_seconds"], progress) as client:
        client.verify(cfg)
        result = client.solve(commands, target, cfg["memory_gib"] * 1024)
        print(result, flush=True)
        replies = {}

        def read(cmd):
            if cmd not in replies:
                replies[cmd] = client.ask(cmd)
            return replies[cmd]

        read("show_hand_order")
        read("show_effective_stack")
        # Preserve all betting paths so that later street fixtures can be
        # selected without solving preflop again. The root has the SB to act.
        nodes = {"r:0", *sample_nodes}
        for cmd in commands:
            if cmd.startswith("add_schematic_tree "):
                node = cmd.split()[1].rsplit(":", 1)[0]
                while node != "r:0":
                    nodes.add(node)
                    node = node.rsplit(":", 1)[0]
        if benchmark:
            for cmd in commands:
                if cmd.startswith("add_preflop_line "):
                    amounts = list(map(int, cmd.split()[1:]))
                    if amounts[-2:] == [cfg["stack"]] * 2:
                        path = amounts[:-1]
                        nodes.add("r:0" + "".join(":c" if a == cfg["big_blind"]
                                                   else f":b{a}" for a in path))
        for node in sorted(nodes):
            read("show_strategy " + node)
            read("show_children " + node)
            for role in ("OOP", "IP"):
                read(f"show_range {role} {node}")
        for node in sorted(nodes if benchmark else sample_nodes):
            role = read("show_node " + node)[1].split("_")[0]
            read(f"calc_ev {role} {node}")
            for child in read("show_children " + node):
                if child.startswith("r:"):
                    read(f"calc_ev {role} {child}")
    data = dict(signature=key, commands=commands, results=result, target_chips=target,
                benchmark=benchmark,
                replies=replies, metrics=dict(client.metrics, total_seconds=time.perf_counter()-start))
    write(dest, data)
    return data


if __name__ == "__main__":
    print(run_preflop(settings(), reuse=True)["metrics"])

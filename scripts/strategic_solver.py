"""Solve one board at a time and carry action-conditioned reach to later streets."""

import math
import time

from scripts.benchmark_solver import Replay, check_result, conditional_ranges
from scripts.solve_preflop import checked_exe
from scripts.strategic_positions import moves_at, turn_at
from src.all_in.solvers.opensolver_client import OpenSolverClient
from src.all_in.solvers.position_adapter import postflop_script, state_key
from src.all_in.solvers.solution import extract, vector


def children(client, node):
    return [s for s in client.ask("show_children " + node) if s.startswith(node + ":")]


def preflop_nodes(cfg, source):
    replay = Replay(source)
    nodes = sorted(cmd[10:] for cmd in source["replies"] if cmd.startswith("show_node "))
    out = []
    for n in nodes:
        t = turn_at(cfg, "preflop", [], [], moves_at(n, True))
        out.append(extract(replay, t, cfg["quality"], require_sample=False))
    return out


def preflop_lines(source, stack, rng):
    options = {}
    for cmd in source["commands"]:
        if not cmd.startswith("add_schematic_tree "):
            continue
        node = cmd.split()[1]
        path = moves_at(node, True)
        if any(a == stack for a in path):
            continue
        ranges = conditional_ranges(source, path)
        weight = math.prod(sum(v) for v in ranges.values())
        if weight <= 0:
            continue
        category = min(4, sum(type(a) is int for a in path))
        options.setdefault(category, []).append((weight, path, ranges))
    for group in options.values():
        group.sort(key=lambda t: t[0], reverse=True)
    return [rng.choice([group[0], *group[1:3]])[1:] for _, group in sorted(options.items())]


def continuation(client, node, stack):
    """Take the passive closing action at this node and carry its reach."""
    path = moves_at(node + ":c")
    if node == "r:0" or path[-1] == "x" and path != ["x", "x"]:
        return None
    if any(a == stack for a in path):
        return None
    choices = children(client, node)
    if node + ":c" not in choices:
        return None
    f = vector(client.ask("show_strategy " + node)[choices.index(node + ":c")])
    role = "OOP" if len(path) % 2 else "IP"
    ranges = {s: vector(client.ask(f"show_range {s} {node}")[0]) for s in ("OOP", "IP")}
    ranges[role] = [a * b for a, b in zip(ranges[role], f, strict=True)]
    if all(any(v) for v in ranges.values()):
        return path, ranges
    return None


def candidate_nodes(client, stack, rng):
    root, checked = "r:0", "r:0:c"
    nodes = [root, checked]
    for n in [root, checked]:
        bets = [b for b in children(client, n) if b.rsplit(":", 1)[-1].startswith("b")]
        amounts = [b for b in bets if not b.endswith(f":b{stack}")]
        if amounts:
            selected = rng.choice(amounts)
            nodes.append(selected)
            raises = [b for b in children(client, selected) if b.rsplit(":", 1)[-1].startswith("b")
                      and not b.endswith(f":b{stack}")]
            if raises:
                nodes.append(rng.choice(raises))
        if bets and bets[0].endswith(f":b{stack}"):
            nodes.append(bets[0])
    return nodes


def solve_board(cfg, street, board, prior, ranges, order, rng, detail):
    root = turn_at(cfg, street, board, prior, [])
    _, _, _, pot, stack = state_key(root)
    cmds = postflop_script(cfg, root, ranges)
    target = pot * cfg["quality"]["postflop_pot_fraction"]
    exe = checked_exe(cfg)
    with OpenSolverClient(exe, cfg["timeout_seconds"]) as c:
        c.verify(cfg)
        result = c.solve(cmds, target, cfg["memory_gib"] * 1024)
        check_result(result, target, pot)
        if c.ask("show_hand_order") != order:
            raise ValueError("Preflop and postflop used different hand orders.")
        nodes = []
        next_paths = []
        for node in candidate_nodes(c, stack, rng):
            snapshot = turn_at(cfg, street, board, prior, moves_at(node))
            record = extract(c, snapshot, cfg["quality"], require_sample=False)
            if record["hands"]:
                nodes.append(record)
            if street != "river":
                path = continuation(c, node, stack)
                if path is not None:
                    next_paths.append(path)
        advanced = None
        if next_paths:
            weighted = [math.prod(sum(v) for v in r.values()) for _, r in next_paths]
            advanced = rng.choices(next_paths, weights=weighted)[0]
    return dict(detail=detail, target_chips=target, commands=cmds, nodes=nodes, results=result,
                metrics=c.metrics, next_path=advanced)

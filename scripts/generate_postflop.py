"""Build a candidate snapshot. Existing frozen files are never overwritten."""

import argparse
import json
from pathlib import Path

if __package__:
    from .generate_preflop import DEFAULT_OUTPUT, digest, write_json
    from .postflop_cases import REFERENCES, SEED, SPOTS
    from .postflop_engine import snapshot
    from .postflop_history import prior_hands
    from .validate_history import validate_turn
    from .verify_strategy_references import reference
else:
    from generate_preflop import DEFAULT_OUTPUT, digest, write_json
    from postflop_cases import REFERENCES, SEED, SPOTS
    from postflop_engine import snapshot
    from postflop_history import prior_hands
    from validate_history import validate_turn
    from verify_strategy_references import reference


def make_case(spot):
    turn = snapshot(spot, prior_hands(spot))
    validate_turn(turn)
    strategy = reference(turn) if spot.id in REFERENCES else None
    stack = min(turn[s]["starting_stack"] for s in ("player", "opponent"))
    entry = {
        "id": spot.id,
        "file": f"{spot.street}/{spot.id}.json",
        "evaluation_only": True,
        "category": spot.category,
        "skill": spot.skill,
        "method": spot.method,
        "comparison": spot.comparison,
        "effective_bb": stack // turn["game"]["big_blind"],
        "scoring": "strategy" if strategy else "legality_only",
        "strategy_reference": strategy,
        "sha256": digest(turn),
    }
    return turn, entry


def generate(output: Path):
    source = DEFAULT_OUTPUT.resolve()
    if (output / "benchmark-manifest.json").exists():
        raise FileExistsError("Choose a new output directory to preserve the frozen set.")
    if output.exists() and output.resolve() != source and any(output.iterdir()):
        raise FileExistsError("Use an empty output directory.")
    pre = json.loads((source / "preflop-manifest.json").read_text(encoding="utf-8"))
    positions = {}
    for entry in pre["cases"]:
        turn = json.loads((source / entry["file"]).read_text(encoding="utf-8"))
        if digest(turn) != entry["sha256"]:
            raise ValueError(f"Changed preflop position: {entry['id']}")
        if output.resolve() != source:
            positions[entry["file"]] = turn

    post = {"version": "v1", "seed": SEED, "source": "scripts/generate_postflop.py", "cases": []}
    for spot in SPOTS:
        turn, entry = make_case(spot)
        positions[entry["file"]] = turn
        post["cases"].append(entry)
    combined = {
        "version": "v1", "status": "frozen", "evaluation_only": True,
        "parts": {
            name: {"file": f"{name}-manifest.json", "sha256": digest(part),
                   "source": part["source"], "seed": part["seed"]}
            for name, part in (("preflop", pre), ("postflop", post))
        },
        "cases": pre["cases"] + post["cases"],
    }
    if len({e["id"] for e in combined["cases"]}) != 100 or len(
        {e["sha256"] for e in combined["cases"]}
    ) != 100:
        raise ValueError("Expected 100 distinct IDs and inputs.")
    for path, turn in positions.items():
        (output / path).parent.mkdir(exist_ok=True, parents=True)
        write_json(output / path, turn)
    if output.resolve() != source:
        write_json(output / "preflop-manifest.json", pre)
    write_json(output / "postflop-manifest.json", post)
    write_json(output / "benchmark-manifest.json", combined)
    print(f"v1 manifest digest: {digest(combined)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New directory for a full copy")
    generate(parser.parse_args().output)

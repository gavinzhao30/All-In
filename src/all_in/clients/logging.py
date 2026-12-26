"""Append-only JSONL journal for one sequential evaluation run."""

import hashlib
import json
import os
import re
from decimal import Decimal
from pathlib import Path


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,127}", value):
        raise ValueError("Use a short alphanumeric ID with optional dots, dashes or underscores.")
    return value


def _lock(file):
    # The OS releases the lock even when the process is interrupted.
    if os.name == "nt":
        import msvcrt
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


class RunLog:
    def __init__(self, root: Path, run_id: str, metadata: dict, budget):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / (identifier(run_id) + ".jsonl")
        self.budget = budget
        self.latest = {}
        self.outcomes = []
        self.file = self.path.open("a+", encoding="utf-8", newline="\n")
        try:
            _lock(self.file)
            self.file.seek(0)
            header = {"event": "run", "version": 1, "run_id": run_id, **metadata}
            first = self.file.readline()
            if not first:
                self._write(header)
            elif not first.endswith("\n") or json.loads(first) != header:
                raise ValueError("Run settings changed or header damaged. Check the original run.")
            for line in self.file:
                if not line.endswith("\n"):
                    raise ValueError("Incomplete journal line. Review before resuming.")
                self._replay(json.loads(line))
        except BaseException:
            self.close()
            raise

    def close(self):
        self.file.close()

    def _write(self, entry):
        self.file.write(json.dumps(entry, separators=(",", ":"), allow_nan=False) + "\n")
        self.file.flush()
        os.fsync(self.file.fileno())

    def _replay(self, entry):
        key = entry["decision_id"]
        last = self.latest.get(key)
        if entry["event"] == "start":
            if last and (last["event"] != "result" or entry["attempt"] != last["attempt"] + 1):
                raise ValueError("Conflicting attempt in journal.")
            if hashlib.sha256(entry["input"].encode("utf-8")).hexdigest() != entry["input_sha256"]:
                raise ValueError("Journal input differs from its recorded hash.")
            self.budget.reserved += Decimal(entry["maximum_usd"])
        elif entry["event"] == "result":
            if not last or last["event"] != "start" or last["attempt"] != entry["attempt"]:
                raise ValueError("Result without a matching request.")
            if any(last[k] != entry[k] for k in ("run_id", "input_sha256", "case_id",
                                                 "match_id", "hand_number")):
                raise ValueError("Result does not match the original input.")
            actual = entry["cost_usd"]
            self.budget.settle(Decimal(last["maximum_usd"]),
                               None if actual is None else Decimal(actual))
            self.outcomes.append(entry)
        elif entry["event"] != "blocked":
            raise ValueError("Unknown journal event.")
        else:
            self.outcomes.append(entry)
        self.latest[key] = entry

    def append(self, entry):
        try:
            self._replay(entry)
            entry["cumulative_usd"] = str(self.budget.spent)
            entry["reserved_usd"] = str(self.budget.reserved)
            self._write(entry)
        except BaseException:
            # Stop here if the in-memory state may differ from durable storage.
            self.close()
            raise

"""Sequential match execution with a durable boundary before each external action."""

import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

from jsonschema import ValidationError

from ..clients import DecisionClient
from ..clients.budget import dollars
from ..clients.logging import identifier
from .adapter import HANDS_PER_SESSION, STACK, Session, _RULES
from .client import NotSent, SlumbotError
from .journal import Journal, Paused, hand_key, now, write_json

TARGET = _RULES["target_hands"]
if TARGET != _RULES["sessions"] * HANDS_PER_SESSION:
    raise ValueError("Inconsistent Slumbot schedule.")


def _progress(client, completed, seconds):
    outcomes = client.log.outcomes
    usage = [entry["usage"] for entry in outcomes if entry.get("usage")]
    calls = [entry for entry in outcomes if entry["event"] == "result"]
    count = len(client.log.latest)
    spent = client.budget.spent
    return {
        "completed": completed, "full_sessions": completed // HANDS_PER_SESSION,
        "decisions": count, "attempts": len(calls),
        "decisions_per_hand": count / completed if completed else None,
        "tokens": {k: sum(item[k] for item in usage)
                   for k in ("input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens")},
        "mean_latency_ms": sum(c["latency_ms"] for c in calls) / len(calls) if calls else None,
        "metered_usd": str(spent), "reserved_usd": str(client.budget.reserved),
        "cost_per_hand_usd": str(spent / completed) if completed else None,
        "projected_total_usd": str(spent * TARGET / completed) if completed else None,
        "elapsed_seconds": seconds,
        "estimated_seconds_left": seconds * (TARGET - completed) / completed if completed else None,
    }


def _exchange(server, journal, index, session, token, decision_id, increment):
    request_id = journal.begin(index, decision_id, increment)
    try:
        message = server.request(token, increment)
    except NotSent:
        journal.unsent(request_id)
        raise Paused("connection_failed") from None
    except (SlumbotError, OSError):
        raise Paused("unconfirmed_slumbot_request") from None
    try:
        _, number = hand_key(index)
        view = session.receive(number, message)
        token = message.get("token", token)
        if not isinstance(token, str) or not token.strip():
            raise ValueError("Missing session token.")
    except (ValueError, ValidationError, TypeError):
        # Keep a private copy for diagnosing wire changes without repeating a wager.
        journal.save_unverified(request_id, message)
        raise Paused("inconsistent_slumbot_response") from None
    journal.confirm(request_id, message, view, token)
    return view, token


def _play(server, journal, client, stop_after, checkpoint, access_restored):
    index, session, view, token = journal.restore(client)
    while index <= stop_after:
        sid, number = hand_key(index)
        decision_id = increment = None
        if view is not None:
            decision_id = f"s{sid}-h{number}-a{len(view['action_history'])}"
            decision_id += journal.deal_suffix(index)
            for retry in range(3):
                result = client.decide(view, decision_id=decision_id, match_id=f"s{sid}",
                                       technical_retries=5, transient_only=True,
                                       access_restored=access_restored or retry > 0)
                access_restored = False
                if result["status"] != "http_403" or retry == 2:
                    break
                time.sleep(5 * (retry + 1))
                check = getattr(client.transport, "has_access", None)
                if not check or not check(client.settings.model):
                    break
            if result["status"] != "valid":
                raise Paused(result["status"])
            increment = session.encode(result["action"])
        view, token = _exchange(server, journal, index, session, token, decision_id, increment)
        if "result" in view:
            if number == HANDS_PER_SESSION:
                session = Session()
            if index % 10 == 0:
                checkpoint(index, "running")
            index += 1
            view = None
    return "complete" if index > TARGET else "checkpoint"


def run(folder, server, transport, settings, *, stop_after, pilot_sessions=1, progress=None,
        access_restored=False, retire_unconfirmed=None):
    """Stop after an absolute hand count. Reopen the same folder to continue."""
    if not 1 <= stop_after <= TARGET or not 1 <= pilot_sessions <= _RULES["sessions"]:
        raise ValueError("Invalid stop or pilot size.")
    if server.mode != transport.mode:
        raise ValueError("Match and decision modes differ.")
    folder = Path(folder)
    run_id = identifier(folder.name)
    if run_id.lower() in {"hands", "messages"}:
        raise ValueError("Choose a run ID distinct from the export names.")
    manifest = folder / "manifest.json"
    database = folder / "private.sqlite3"
    log = folder / (run_id + ".jsonl")
    if any(p.exists() for p in (manifest, database, log)) and not all(
        p.exists() for p in (manifest, database, log)
    ):
        raise ValueError("Incomplete run directory. Restore the original files before resuming.")
    with DecisionClient(transport, run_id=run_id, log_dir=folder, settings=settings,
                        reset_stack=STACK) as client:
        plan = {"run_id": run_id, "mode": server.mode, "protocol": _RULES,
                "settings": asdict(settings), "pilot_sessions": pilot_sessions,
                "prompt_sha256": hashlib.sha256(client.prompt.encode()).hexdigest()}
        previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        if previous and plan != previous["plan"]:
            raise ValueError("Attempted to change the saved run plan.")
        # Carry charges from excluded hands across restarts without adding them to the score.
        outside = previous.get("excluded_cost_and_reservation_usd", "0")
        client.budget.reserved += dollars(outside)
        started = previous.get("started", now())
        elapsed = previous.get("elapsed_seconds", 0)
        clock = time.monotonic()
        journal = Journal(folder, run_id)

        def checkpoint(count, reason):
            stats = _progress(client, count, elapsed + time.monotonic() - clock)
            record = {"plan": plan, "started": started, "updated": now(),
                      "excluded_cost_and_reservation_usd": outside,
                      "stop_reason": reason, **stats}
            write_json(manifest, record)
            if progress:
                progress(stats)
            return record

        reason = "interrupted"
        try:
            if retire_unconfirmed is not None:
                if previous.get("stop_reason") != "unconfirmed_slumbot_request":
                    raise ValueError("Expected a paused, unconfirmed Slumbot request.")
                journal.retire_unconfirmed(retire_unconfirmed)
            checkpoint(previous.get("completed", 0), "running")
            reason = _play(server, journal, client, stop_after, checkpoint, access_restored)
        except Paused as exc:
            reason = str(exc)
        finally:
            try:
                count = journal.db.execute("SELECT count(settlement) FROM requests").fetchone()[0]
                journal.export(reason)
                record = checkpoint(count, reason)
            finally:
                journal.db.close()
        return record

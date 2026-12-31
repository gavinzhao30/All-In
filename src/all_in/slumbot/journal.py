"""Durable request boundaries and sanitized match exports."""

import json
import os
import sqlite3
from datetime import datetime, timezone

from .adapter import BIG_BLIND, HANDS_PER_SESSION, STACK, Session


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def hand_key(index):
    session, hand = divmod(index - 1, HANDS_PER_SESSION)
    return session + 1, hand + 1


def public_response(message, view):
    # Export only fields validated by Session.receive. Folded cards can be in the wire response.
    clean = {k: message[k] for k in ("client_pos", "hole_cards", "board", "action", "old_action",
                                    "winnings") if k in message}
    for k in ("session_num_hands", "session_total"):
        if type(message.get(k)) is int:
            clean[k] = message[k]
    if "revealed_hole_cards" in view["opponent"]:
        clean["bot_hole_cards"] = view["opponent"]["revealed_hole_cards"]
    return clean


class Journal:
    """The private database is authoritative. JSONL files can be rebuilt after a crash."""

    def __init__(self, folder, run_id):
        self.folder = folder
        self.run_id = run_id
        path = folder / "private.sqlite3"
        self.db = sqlite3.connect(path)
        if os.name != "nt":
            path.chmod(0o600)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY, hand INTEGER, decision_id TEXT, increment TEXT,
                started TEXT, response TEXT, settlement TEXT, confirmed TEXT
            );
            CREATE INDEX IF NOT EXISTS hands ON requests(hand);
            CREATE TABLE IF NOT EXISTS server (id INTEGER PRIMARY KEY, token TEXT);
            CREATE TABLE IF NOT EXISTS counters (id INTEGER PRIMARY KEY, hands INTEGER, total INTEGER);
            CREATE TABLE IF NOT EXISTS interruptions (
                first_id INTEGER PRIMARY KEY, last_id INTEGER UNIQUE, hand INTEGER, recorded TEXT
            );
        """)

    def begin(self, hand, decision_id, increment):
        with self.db:
            cursor = self.db.execute(
                "INSERT INTO requests(hand,decision_id,increment,started) VALUES(?,?,?,?)",
                (hand, decision_id, increment, now()))
        return cursor.lastrowid

    def unsent(self, request_id):
        with self.db:
            self.db.execute("DELETE FROM requests WHERE id=? AND response IS NULL", (request_id,))

    def save_unverified(self, request_id, message):
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS unverified (id INTEGER PRIMARY KEY, data TEXT)")
            self.db.execute("INSERT INTO unverified VALUES(?,?)", (request_id, json.dumps(message)))

    def confirm(self, request_id, message, view, token):
        settlement = json.dumps(view) if "result" in view else None
        clean = public_response(message, view)
        if settlement and "session_num_hands" in clean:
            previous = self.db.execute("SELECT hands,total FROM counters WHERE id=1").fetchone()
            if previous:
                if clean["session_num_hands"] != previous["hands"] + 1:
                    raise Paused("server_hand_count_mismatch")
                if ("session_total" in clean and previous["total"] is not None
                        and clean["session_total"] - previous["total"] != clean["winnings"]):
                    raise Paused("server_total_mismatch")
        with self.db:
            if settlement:
                self.db.execute("DELETE FROM counters")
                if "session_num_hands" in clean:
                    self.db.execute("INSERT INTO counters VALUES(1,?,?)",
                                    (clean["session_num_hands"], clean.get("session_total")))
            self.db.execute("INSERT OR REPLACE INTO server VALUES(1,?)", (token,))
            self.db.execute("UPDATE requests SET response=?, settlement=?, confirmed=? WHERE id=?",
                            (json.dumps(clean), settlement, now(), request_id))

    def retire_unconfirmed(self, request_id):
        """Preserve a reviewed, unresolved deal and disconnect its token before a fresh deal."""
        with self.db:
            last = self.db.execute("SELECT * FROM requests ORDER BY id DESC LIMIT 1").fetchone()
            if not last or last["id"] != request_id or last["response"] is not None:
                raise ValueError("Only the last unconfirmed request can be retired.")
            start = self.db.execute(
                "SELECT max(id) FROM requests WHERE hand=? AND increment IS NULL", (last["hand"],)
            ).fetchone()[0]
            self.db.execute("INSERT INTO interruptions VALUES(?,?,?,?)",
                            (start, request_id, last["hand"], now()))
            self.db.execute("DELETE FROM server")
            self.db.execute("DELETE FROM counters")

    def deal_suffix(self, hand):
        row = self.db.execute("SELECT count(*) FROM interruptions WHERE hand=?", (hand,)).fetchone()
        return f"-deal{row[0] + 1}" if row[0] else ""

    def restore(self, decisions):
        last = self.db.execute("SELECT * FROM requests ORDER BY id DESC LIMIT 1").fetchone()
        token = self.db.execute("SELECT token FROM server").fetchone()
        index = 1 if last is None else last["hand"] + int(last["settlement"] is not None)
        session = Session()
        view = None
        _, number = hand_key(index)
        rows = self.db.execute("""SELECT * FROM requests WHERE hand>=? AND NOT EXISTS
                               (SELECT 1 FROM interruptions WHERE requests.id BETWEEN first_id AND last_id)
                               ORDER BY id""",
                               (index - number + 1,))
        for row in rows:
            if row["response"] is None:
                raise Paused("unconfirmed_slumbot_request")
            if row["decision_id"]:
                result = decisions.log.latest[row["decision_id"]]
                if session.encode(result["action"]) != row["increment"]:
                    raise ValueError("Saved action differs from the submitted increment.")
            _, n = hand_key(row["hand"])
            view = session.receive(n, json.loads(row["response"]))
            if "result" in view:
                view = None
        return index, session, view, token[0] if token else None

    def export(self, reason):
        hands = self.folder / "hands.jsonl"
        messages = self.folder / "messages.jsonl"
        hand_tmp = hands.with_suffix(".tmp")
        msg_tmp = messages.with_suffix(".tmp")
        with hand_tmp.open("w", encoding="utf-8") as out, msg_tmp.open("w", encoding="utf-8") as log:
            pending = None
            for row in self.db.execute("""SELECT requests.*, interruptions.last_id
                                        FROM requests LEFT JOIN interruptions
                                        ON requests.id BETWEEN first_id AND last_id ORDER BY id"""):
                session, number = hand_key(row["hand"])
                ids = {"run_id": self.run_id, "session_id": session, "hand_number": number,
                       "hand_id": row["hand"]}
                reply = json.loads(row["response"]) if row["response"] else None
                event = {**ids, "request_id": row["id"], "decision_id": row["decision_id"],
                         "increment": row["increment"], "response": reply,
                         "started": row["started"], "confirmed": row["confirmed"]}
                if row["last_id"] is not None:
                    event["excluded_attempt"] = row["last_id"]
                log.write(json.dumps(event) + "\n")
                if row["last_id"] is not None:
                    continue
                if pending is None:
                    pending = {**ids, "big_blind": BIG_BLIND, "small_blind": BIG_BLIND // 2,
                               "starting_stack": STACK, "seat": None}
                if reply:
                    pending["seat"] = "BTN" if reply["client_pos"] else "BB"
                if row["settlement"]:
                    hand = json.loads(row["settlement"])
                    net = hand["result"]["player_net"]
                    pending.update(status="settled", included=True, visible=hand, net_chips=net,
                                   net_bb=net / BIG_BLIND, exclusion_reason=None)
                    out.write(json.dumps(pending) + "\n")
                    pending = None
            if pending:
                pending.update(status="unresolved", included=False, exclusion_reason=reason)
                out.write(json.dumps(pending) + "\n")
        msg_tmp.replace(messages)
        hand_tmp.replace(hands)


class Paused(Exception):
    """Stop at the last durable boundary and report a public reason code."""

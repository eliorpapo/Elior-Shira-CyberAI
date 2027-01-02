"""Append-only review history for a single local analyst. No credentials or network calls."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from routing import transition
from workflow import digest, encode, utc_text

ACTIONS = ("accept", "reject", "request_evidence", "escalate")
FIELDS = {"batch_id", "window_id", "revision", "decision", "analyst", "reason", "checked_event_ids"}


class StaleReview(ValueError):
    """A new batch or revision superseded the page the reviewer was reading."""


def clean(value, low, high, field):
    text = value.strip() if isinstance(value, str) else ""
    if not low <= len(text) <= high or not text.replace("\n", " ").isprintable():
        raise ValueError(f"Enter {low} to {high} printable characters for {field}")
    return text


def validate(case, data):
    decision = data["decision"]
    if decision not in ACTIONS:
        raise ValueError("Choose a valid review action")
    if decision == "accept" and case["mapping"]["status"] != "proposed":
        raise ValueError("No technique was proposed. Request evidence or challenge the assessment.")
    checked = data["checked_event_ids"]
    if not isinstance(checked, list) or not all(isinstance(e, str) for e in checked):
        raise ValueError("Supply checked event IDs")
    valid = {e["event_id"] for e in case["events"]}
    cited = set(case["mapping"]["evidence_event_ids"])
    if len(set(checked)) != len(checked) or not set(checked) <= valid:
        raise ValueError("Each checked event must occur once in this window")
    if not set(checked) & cited:
        raise ValueError("Inspect and select at least one cited event")
    if decision == "accept" and not cited <= set(checked):
        raise ValueError("Inspect and select all cited events before accepting")
    return {
        "decision": decision,
        "analyst": clean(data["analyst"], 1, 48, "reviewer"),
        "reason": clean(data["reason"], 12, 1000, "rationale"),
        "checked_event_ids": sorted(checked),
    }


SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    seq INTEGER PRIMARY KEY,
    batch TEXT NOT NULL, window_id TEXT NOT NULL, rev INTEGER NOT NULL,
    payload TEXT NOT NULL, checksum TEXT NOT NULL,
    UNIQUE (batch, window_id, rev)
);
CREATE TRIGGER IF NOT EXISTS retain_reviews BEFORE DELETE ON reviews
BEGIN SELECT RAISE(ABORT, 'append only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_review BEFORE UPDATE ON reviews
BEGIN SELECT RAISE(ABORT, 'append only'); END;
"""


def current_time():
    return utc_text(datetime.now(UTC))


class Ledger:
    def __init__(self, path, packet, *, clock=current_time, scripted=False):
        self.path = Path(path)
        self.batch = packet["summary"]["batch_id"]
        self.cases = {c["window_id"]: c for c in packet["cases"]}
        self.clock = clock
        self.scripted = scripted
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)
            self._read(db)

    def connect(self):
        return sqlite3.connect(self.path, timeout=3)

    def _read(self, db, window=None):
        sql = "SELECT window_id, rev, payload, checksum FROM reviews WHERE batch=?"
        params = [self.batch]
        if window is not None:
            sql += " AND window_id=?"
            params.append(window)
        out = []
        last = {}
        states = {}
        for key, rev, raw, checksum in db.execute(sql + " ORDER BY seq", params):
            if digest(raw.encode()) != checksum:
                raise ValueError("Review record checksum mismatch")
            item = json.loads(raw)
            prior, prev_hash = last.get(key, (0, None))
            if (
                item.get("case") != self.cases.get(key)
                or key not in self.cases
                or item.get("batch_id") != self.batch
                or item.get("window_id") != key
                or item.get("revision") != rev
                or rev != prior + 1
                or item.get("previous") != prev_hash
                or item.get("scripted") != self.scripted
                or item.get("alert_ids") != self.cases[key]["alert_ids"]
            ):
                raise ValueError("Stale or inconsistent review history")
            if any(item[k] != v for k, v in validate(self.cases[key], item).items()):
                raise ValueError("Invalid review payload")
            change = transition(self.cases[key], states.get(key), item["decision"])
            if any(item.get(k) != v for k, v in change.items()):
                raise ValueError("Inconsistent route history")
            states[key] = change["to_state"]
            last[key] = (rev, checksum)
            out.append({**item, "record_sha256": checksum})
        return out

    def history(self, window=None):
        with closing(self.connect()) as db:
            return self._read(db, window)

    def record(self, data):
        if not isinstance(data, dict) or set(data) != FIELDS:
            raise ValueError("Unexpected or missing review fields")
        if data["batch_id"] != self.batch:
            raise StaleReview("Different input batch. Reload before reviewing.")
        key = data["window_id"]
        if not isinstance(key, str) or key not in self.cases:
            raise ValueError("Unknown case")
        case = self.cases[key]
        if type(data["revision"]) is not int or data["revision"] < 0:
            raise ValueError("Revision must be a nonnegative integer")
        action = validate(case, data)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            history = self._read(db, key)
            if len(history) != data["revision"]:
                raise StaleReview("A newer decision exists. Reload and check its rationale.")
            item = {
                "batch_id": self.batch,
                "window_id": key,
                "alert_ids": case["alert_ids"],
                "case": case,
                "revision": len(history) + 1,
                "decided_at_utc": self.clock(),
                "previous": history[-1]["record_sha256"] if history else None,
                "scripted": self.scripted,
                **transition(case, history[-1]["to_state"] if history else None, action["decision"]),
                **action,
            }
            raw = encode(item)
            checksum = digest(raw.encode())
            db.execute(
                "INSERT INTO reviews(batch,window_id,rev,payload,checksum) VALUES(?,?,?,?,?)",
                (self.batch, key, item["revision"], raw, checksum),
            )
            return {**item, "record_sha256": checksum}


def summary(records):
    latest = {rec["window_id"]: rec for rec in records}
    decisions = list(latest.values())
    return {
        "history_entries": len(records),
        "cases_with_actions": len(latest),
        "reviewed_cases": sum(d["decision"] != "escalate" for d in decisions),
        "escalations": sum(d["decision"] == "escalate" for d in records),
        "pending_evidence": sum(d["decision"] == "request_evidence" for d in decisions),
        "challenged": sum(d["decision"] == "reject" for d in decisions),
        "accepted": sum(d["decision"] == "accept" for d in decisions),
        "with_cited_event": sum(
            bool(set(d["case"]["mapping"]["evidence_event_ids"]) & set(d["checked_event_ids"]))
            for d in decisions
        ),
        "with_rationale": sum(bool(d["reason"].strip()) for d in decisions),
    }

"""Build one label-free evidence packet per flagged window, preserving detector IDs."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FROZEN = ROOT / "frozen"
EXAMPLES = ROOT / "examples"


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(content):
    return hashlib.sha256(content).hexdigest()


def check_files(directory, expected):
    for name, want in expected.items():
        raw = (directory / name).read_bytes().replace(b"\r\n", b"\n")
        if digest(raw) != want:
            raise ValueError(f"Reference mismatch for {name}. Restore the original file.")


PROVENANCE = json.loads((ROOT / "provenance.json").read_text(encoding="utf-8"))
check_files(FROZEN, PROVENANCE["frozen"])
sys.path.insert(0, str(FROZEN))

# Re-export the pinned modules here so callers never depend on import order.
import generate_data as generator  # noqa: F401
from evaluate import decide, explain
from evaluate import evaluate_mapping as evaluate_mapping
from evaluate import metrics as metrics
from features import FEATURES, METHODS, ML, load_windows, vector, window_id
from features import alert_id as alert_id
from features import references as references
from m3_core import EVENT_FIELDS, METHOD, WINDOW_MINUTES, utc_text
from predict import predict as predict
from predict import probability

sys.path.remove(str(FROZEN))

MODEL = json.loads((FROZEN / "model.json").read_text(encoding="utf-8"))
POLICIES = {"m4": MODEL["thresholds"], "m5": MODEL["diagnostic_4pct_thresholds"]}
if MODEL["feature_order"] != list(FEATURES) or MODEL["positive_label"] != "suspicious":
    raise ValueError("Incompatible model export")


def read_input(directory):
    """A reviewer can only load an unlabeled test batch. Reject unexpected fields."""
    for file, fields in [
        ("events.csv", EVENT_FIELDS),
        ("scenario-splits.csv", ("scenario_run_id", "partition")),
    ]:
        with (directory / file).open(encoding="utf-8-sig", newline="") as f:
            fields_in = next(csv.reader(f, strict=True), [])
            if sorted(fields_in) != sorted(fields):
                raise ValueError(f"{file} must contain exactly {', '.join(fields)}")
    parts = load_windows(directory, require_all=False)
    if parts["train"] or parts["calibration"] or not parts["test"]:
        raise ValueError("Review input must contain test runs only. Export an evaluation batch.")
    for w in parts["test"]:
        for e in w.events:
            for item in (e.run_id, e.source_id, e.event_id, e.account_id, e.failure_reason):
                if len(item) > 128 or not item.isprintable():
                    raise ValueError("Use printable identifiers and reasons up to 128 characters")
    return parts["test"]


def raw_event(e):
    return dict(
        zip(
            EVENT_FIELDS,
            [
                e.event_id,
                e.run_id,
                utc_text(e.timestamp),
                e.source_id,
                e.account_id,
                e.outcome,
                e.failure_reason,
            ],
            strict=True,
        )
    )


def explain_score(x):
    """Feature contributions to log-odds relative to the training means."""
    terms = [
        (value - mean) / sd * weight
        for value, mean, sd, weight in zip(
            x, MODEL["mean"], MODEL["scale"], MODEL["coefficients"], strict=True
        )
    ]
    return {
        "intercept": MODEL["intercept"],
        "log_odds": math.fsum([MODEL["intercept"], *terms]),
        "contributions": dict(zip(FEATURES, terms, strict=True)),
    }


def score(windows):
    vectors = [vector(w) for w in windows]
    return vectors, {
        METHOD: [w.failure_count for w in windows],
        ML: [probability(MODEL, features) for features in vectors],
    }


def assemble(windows):
    if not windows:
        raise ValueError("Missing review windows")
    vectors, values = score(windows)
    alerts = decide(windows, values, POLICIES["m5"])
    mappings = explain(windows, alerts)
    links = {}
    for alert, mapping in zip(alerts, mappings, strict=True):
        if alert["alert_id"] != mapping["alert_id"]:
            raise ValueError("Alert and evidence join failed")
        evidence = mapping["evidence_event_ids"]
        if not evidence or not set(evidence) <= set(alert["event_ids"]):
            raise ValueError("A flagged window has no traceable evidence")
        key = alert["window_id"]
        rec = links.setdefault(
            key, {"alert_ids": [], "mapping": {k: v for k, v in mapping.items() if k != "alert_id"}}
        )
        if {**rec["mapping"], "alert_id": alert["alert_id"]} != mapping:
            raise ValueError("Methods disagree on the same evidence")
        rec["alert_ids"].append(alert["alert_id"])
    rows, cases = [], []
    fingerprint = hashlib.sha256(
        encode({"schema": 1, "engine": PROVENANCE["frozen"], "cutoffs": POLICIES["m5"]}).encode()
    )
    for i, w in enumerate(windows):
        key = window_id(w)
        events = [raw_event(e) for e in w.events]
        summary = {
            "window_id": key,
            "scenario_run_id": w.run_id,
            "source_id": w.source_id,
            "start_utc": utc_text(w.start),
            "end_exclusive_utc": utc_text(w.start + timedelta(minutes=WINDOW_MINUTES)),
            "event_count": len(w.events),
            "features": dict(zip(FEATURES, vectors[i], strict=True)),
            "scores": {m: values[m][i] for m in METHODS},
            "flags": {m: values[m][i] >= POLICIES["m5"][m] for m in METHODS},
        }
        rows.append(summary)
        fingerprint.update(encode([summary, events, links.get(key)]).encode())
        if key in links:
            cases.append(
                {
                    **summary,
                    **links[key],
                    "lane": "priority" if summary["flags"][ML] else "comparison",
                    "events": events,
                    "explanation": explain_score(vectors[i]),
                }
            )
    if len(cases) != len(links) or len({r["window_id"] for r in rows}) != len(rows):
        raise ValueError("Missing or repeated window key")
    meta = {
        "schema": 1,
        "batch_id": fingerprint.hexdigest(),
        "thresholds": POLICIES["m5"],
        "priority_cases": sum(c["lane"] == "priority" for c in cases),
        "comparison_only": sum(c["lane"] == "comparison" for c in cases),
        "model_sha256": PROVENANCE["frozen"]["model.json"],
        "runs": len({w.run_id for w in windows}),
        "events": sum(len(w.events) for w in windows),
        "windows": len(windows),
        "alerts": len(alerts),
        "cases": len(cases),
        "quiet_windows": len(rows) - len(cases),
        "by_detector": {m: sum(r["flags"][m] for r in rows) for m in METHODS},
        "proposals": sum(c["mapping"]["status"] == "proposed" for c in cases),
        "withheld": sum(c["mapping"]["status"] == "insufficient_evidence" for c in cases),
    }
    return {"summary": meta, "windows": rows, "alerts": alerts, "mappings": mappings, "cases": cases}


def build(directory=EXAMPLES):
    return assemble(read_input(directory))

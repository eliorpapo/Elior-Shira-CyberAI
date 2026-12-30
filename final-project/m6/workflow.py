"""Build one label-free evidence packet per flagged window, preserving detector IDs."""

from __future__ import annotations

import csv
import hashlib
import math
from datetime import timedelta

from common import (
    EVENT_FIELDS,
    METHOD,
    METHODS,
    ML,
    MODELS,
    PROVENANCE,
    ROOT,
    WINDOW_MINUTES,
    decide,
    explain,
    load_windows,
    probability,
    read_json,
    sha,
    window_id,
)
from common import FROZEN as FROZEN
from common import alert_id as alert_id
from common import check_files as check_files
from common import digest as digest
from common import encode as encode
from common import utc_text as utc_text
from signals import FEATURES, vector

EXAMPLES = ROOT / "examples"
MODEL_HASH = sha(MODELS / "model.json")
if MODEL_HASH != PROVENANCE["m6_model"]:
    raise ValueError("M6 model changed. Restore the frozen export.")
MODEL = read_json(MODELS / "model.json")
LIMITS = MODEL["thresholds"]
if MODEL["feature_order"] != list(FEATURES) or MODEL["positive_label"] != "suspicious":
    raise ValueError("Incompatible M6 model")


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
    alerts = decide(windows, values, LIMITS)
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
        encode(
            {"schema": 2, "engine": PROVENANCE["frozen"], "cutoffs": LIMITS, "model": MODEL_HASH}
        ).encode()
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
            "flags": {m: values[m][i] >= LIMITS[m] for m in METHODS},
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
        "schema": 2,
        "batch_id": fingerprint.hexdigest(),
        "thresholds": LIMITS,
        "priority_cases": sum(c["lane"] == "priority" for c in cases),
        "comparison_only": sum(c["lane"] == "comparison" for c in cases),
        "model_sha256": MODEL_HASH,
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

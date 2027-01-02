"""Validated five-minute windows, isolated references and the numerical feature contract."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from statistics import fmean, pstdev
from urllib.parse import quote

from m3_core import (
    METHOD,
    PARTITIONS,
    Window,
    build_windows,
    csv_rows,
    load_events,
    load_partitions,
    utc_text,
    utc_timestamp,
)

ML = "logistic_regression"
METHODS = (METHOD, ML)
PILOT_FEATURES = (
    "failure_count",
    "failure_rate",
    "distinct_accounts",
    "span_seconds",
    "mean_gap_seconds",
    "gap_sd_seconds",
    "service_or_lock_fraction",
)
FEATURES = PILOT_FEATURES + ("multiple_failed_accounts", "last_attempt_success")
REFERENCE_FIELDS = (
    "scenario_run_id",
    "source_id",
    "window_start_utc",
    "detection_label",
    "reference_technique",
    "evidence_sufficiency",
)


@dataclass(frozen=True)
class Reference:
    label: str
    technique: str
    sufficiency: str
    case: str


def window_id(window: Window) -> str:
    # Escape each field separately, including any literal '%' and '|' characters.
    return "|".join(
        quote(field, safe=":-") for field in (window.run_id, window.source_id, utc_text(window.start))
    )


def alert_id(method: str, window: Window) -> str:
    return quote(method, safe="-") + "|" + window_id(window)


def load_windows(directory: Path, *, require_all=True) -> dict[str, list[Window]]:
    split = load_partitions(directory / "scenario-splits.csv")
    events = load_events(directory / "events.csv", split)
    if set(split) != {e.run_id for e in events}:
        raise ValueError("manifest contains a run without events")
    windows = {p: [] for p in PARTITIONS}
    for window in build_windows(events):
        windows[split[window.run_id]].append(window)
    if require_all and not all(windows.values()):
        raise ValueError("each partition must contain events")
    return windows


def references(directory, partition, windows, *, legacy=False):
    """Reject duplicate, foreign or missing answers before joining by run/source/UTC time."""
    path = directory / f"labels-{partition}.csv"
    fields = REFERENCE_FIELDS if legacy else REFERENCE_FIELDS + ("case",)
    expected = {w.key for w in windows}
    labels = {}
    for row, location in csv_rows(path, fields):
        key = (row["scenario_run_id"], row["source_id"], utc_timestamp(row["window_start_utc"], location))
        if key not in expected or key in labels:
            raise ValueError(f"{location}: unknown or duplicate {partition} reference")
        ref = Reference(
            row["detection_label"],
            row["reference_technique"],
            row["evidence_sufficiency"],
            row.get("case", row["source_id"]),
        )
        valid = (ref.label == "benign" and not ref.technique and ref.sufficiency == "not_applicable") or (
            ref.label == "suspicious"
            and ref.technique == "T1110"
            and ref.sufficiency in {"sufficient", "insufficient"}
        )
        if not valid or not ref.case:
            raise ValueError(f"{location}: invalid {partition} annotation")
        labels[key] = ref
    if set(labels) != expected:
        raise ValueError(f"{path}: incomplete {partition} references")
    return labels


def vector(window: Window) -> tuple[float, ...]:
    """Only observed aggregates. No raw IDs, scenario, reference or mapping results."""
    events = window.events  # Sorted by the M3 window builder.
    gaps = [(right.timestamp - left.timestamp).total_seconds() for left, right in pairwise(events)]
    failures = window.failure_count
    alternative = sum(e.failure_reason in {"service_error", "account_locked"} for e in events)
    failed_accounts = {e.account_id for e in events if e.outcome == "failure"}
    # Treat simultaneous mixed outcomes conservatively, independent of tie-breaking IDs.
    ends_in_success = all(e.outcome == "success" for e in events if e.timestamp == events[-1].timestamp)
    return (
        failures,
        failures / len(events),
        len({e.account_id for e in events}),
        (events[-1].timestamp - events[0].timestamp).total_seconds(),
        fmean(gaps) if gaps else 0.0,
        pstdev(gaps) if gaps else 0.0,
        alternative / max(failures, 1),
        int(len(failed_accounts) > 1),
        int(ends_in_success),
    )

"""Detect suspicious login windows in offline authentication logs."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Sequence

WINDOW_MINUTES = 5
# The exclusive end of the last five-minute interval would fall in year 10000.
LAST_SUPPORTED_EVENT = datetime.max.replace(tzinfo=timezone.utc) - timedelta(minutes=WINDOW_MINUTES)
TIMESTAMP = re.compile(
    r"(?P<clock>[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2})"
    r"(?:\.(?P<fraction>[0-9]{1,6}))?"
    r"(?P<offset>Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?"
)
PARTITIONS = ("train", "calibration", "test")
MIN_INVALID_CREDENTIAL_FAILURES = 3
MAX_CALIBRATION_FALSE_POSITIVE_PERCENT = 5
METHOD = "failed_login_count"
EVENT_FIELDS = (
    "event_id", "scenario_run_id", "timestamp", "source_id", "account_id",
    "outcome", "failure_reason",
)


@dataclass(frozen=True)
class Event:
    event_id: str
    run_id: str
    timestamp: datetime
    source_id: str
    account_id: str
    outcome: str
    failure_reason: str


@dataclass(frozen=True)
class Window:
    run_id: str
    source_id: str
    start: datetime
    events: tuple[Event, ...]

    @property
    def key(self) -> tuple[str, str, datetime]:
        return self.run_id, self.source_id, self.start

    @property
    def window_id(self) -> str:
        return f"{self.source_id}@{utc_text(self.start)}"

    @property
    def failure_count(self) -> int:
        return sum(event.outcome == "failure" for event in self.events)


def csv_rows(path: Path, required_fields: tuple[str, ...]) -> Iterator[tuple[dict[str, str], str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        header = reader.fieldnames or []
        if len(header) != len(set(header)):
            raise ValueError(f"{path}: duplicate CSV column names")
        missing = sorted(set(required_fields) - set(header))
        if missing:
            raise ValueError(f"{path}: missing CSV fields: {', '.join(missing)}")
        for row in reader:
            location = f"{path}:{reader.line_num}"
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{location}: row does not match the CSV header")
            yield {key: row[key].strip() for key in required_fields}, location


def required(row: dict[str, str], field: str, location: str) -> str:
    value = row[field]
    if not value:
        raise ValueError(f"{location}: {field} is empty")
    return value


def utc_timestamp(value: str, location: str) -> datetime:
    # Some Python versions silently normalize an invalid offset such as +00:60.
    match = TIMESTAMP.fullmatch(value)
    if not match:
        raise ValueError(f"{location}: invalid ISO 8601 timestamp {value!r}")
    offset = match["offset"]
    if not offset:
        raise ValueError(f"{location}: timestamp must include a UTC offset")
    fraction = (match["fraction"] or "").ljust(6, "0")
    zone = "+00:00" if offset == "Z" else offset
    try:
        parsed = datetime.fromisoformat(f"{match['clock']}.{fraction}{zone}")
        utc = parsed.astimezone(timezone.utc)
        if utc > LAST_SUPPORTED_EVENT:
            raise OverflowError
        return utc
    except OverflowError as error:
        raise ValueError(f"{location}: UTC window outside supported date range") from error
    except ValueError as error:
        raise ValueError(f"{location}: invalid ISO 8601 timestamp {value!r}") from error


def utc_text(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def window_start(value: datetime) -> datetime:
    utc = value.astimezone(timezone.utc)
    return utc.replace(minute=utc.minute - utc.minute % WINDOW_MINUTES, second=0, microsecond=0)


def load_partitions(path: Path) -> dict[str, str]:
    partitions = {}
    for row, location in csv_rows(path, ("scenario_run_id", "partition")):
        run = required(row, "scenario_run_id", location)
        partition = row["partition"]
        if partition not in PARTITIONS:
            raise ValueError(f"{location}: partition must be one of {', '.join(PARTITIONS)}")
        if run in partitions:
            raise ValueError(f"{location}: duplicate partition assignment for scenario run {run!r}")
        partitions[run] = partition
    return partitions


def load_events(path: Path, partitions: dict[str, str]) -> list[Event]:
    events = []
    event_ids = set()
    for row, location in csv_rows(path, EVENT_FIELDS):
        event_id = required(row, "event_id", location)
        run = required(row, "scenario_run_id", location)
        outcome = row["outcome"].lower()
        reason = row["failure_reason"].lower()
        if event_id in event_ids:
            raise ValueError(f"{location}: duplicate event ID {event_id!r}")
        if run not in partitions:
            raise ValueError(f"{location}: no partition assignment for scenario run {run!r}")
        if outcome not in {"success", "failure"}:
            raise ValueError(f"{location}: outcome must be success or failure")
        if outcome == "success" and reason:
            raise ValueError(f"{location}: a successful event cannot have a failure reason")
        events.append(Event(
            event_id,
            run,
            utc_timestamp(row["timestamp"], location),
            required(row, "source_id", location),
            required(row, "account_id", location),
            outcome,
            reason,
        ))
        event_ids.add(event_id)
    if not events:
        raise ValueError(f"{path}: no authentication events")
    return events


def build_windows(events: Sequence[Event]) -> list[Window]:
    groups: dict[tuple[str, datetime], list[Event]] = defaultdict(list)
    for event in events:
        key = event.source_id, window_start(event.timestamp)
        group = groups[key]
        if group and group[0].run_id != event.run_id:
            raise ValueError(
                f"source {event.source_id!r} at {utc_text(key[1])} belongs to multiple "
                f"scenario runs ({group[0].run_id!r}, {event.run_id!r})"
            )
        group.append(event)
    return [
        Window(
            group[0].run_id,
            source_id,
            start,
            tuple(sorted(group, key=lambda event: (event.timestamp, event.event_id))),
        )
        for (source_id, start), group in sorted(groups.items(), key=lambda item: (item[0][1], item[0][0]))
    ]


def load_calibration_labels(path: Path, windows: Sequence[Window]) -> dict[tuple[str, str, datetime], str]:
    expected = {window.key for window in windows}
    labels = {}
    fields = ("scenario_run_id", "source_id", "window_start_utc", "detection_label")
    for row, location in csv_rows(path, fields):
        key = row["scenario_run_id"], row["source_id"], utc_timestamp(row["window_start_utc"], location)
        label = row["detection_label"]
        if key not in expected:
            raise ValueError(f"{location}: label must correspond to an existing calibration window")
        if key in labels:
            raise ValueError(f"{location}: duplicate label for a calibration window")
        if label not in {"benign", "suspicious"}:
            raise ValueError(f"{location}: detection_label must be benign or suspicious")
        labels[key] = label
    if missing := expected - labels.keys():
        raise ValueError(f"{path}: missing labels for {len(missing)} calibration windows")
    return labels


def calibrate(windows: Sequence[Window], labels: dict[tuple[str, str, datetime], str]) -> dict:
    totals = Counter(labels.values())
    suspicious, benign = totals["suspicious"], totals["benign"]
    if not suspicious or not benign:
        raise ValueError("calibration requires both benign and suspicious windows")

    counts = Counter((window.failure_count, labels[window.key]) for window in windows)
    scores = sorted({score for score, _ in counts if score > 0}, reverse=True)
    points = [{"threshold": max(scores, default=0) + 1, "true_positives": 0, "false_positives": 0}]
    true_positives = false_positives = 0
    for index, score in enumerate(scores):
        true_positives += counts[score, "suspicious"]
        false_positives += counts[score, "benign"]
        next_lower_score = scores[index + 1] if index + 1 < len(scores) else 0
        points.append({
            "threshold": next_lower_score + 1,
            "true_positives": true_positives,
            "false_positives": false_positives,
        })

    eligible = [
        point for point in points
        if point["false_positives"] * 100 <= MAX_CALIBRATION_FALSE_POSITIVE_PERCENT * benign
    ]
    selected = max(eligible, key=lambda point: (
        point["true_positives"], -point["false_positives"], -point["threshold"],
    ))
    return {
        "selected_threshold": selected["threshold"],
        "target_false_positive_rate": MAX_CALIBRATION_FALSE_POSITIVE_PERCENT / 100,
        "benign_windows": benign,
        "suspicious_windows": suspicious,
        "selected_recall": round(selected["true_positives"] / suspicious, 6),
        "selected_false_positive_rate": round(selected["false_positives"] / benign, 6),
        "zero_alerts": selected["true_positives"] + selected["false_positives"] == 0,
        "operating_points": points,
    }


def map_t1110(window: Window) -> dict:
    failures = [event for event in window.events if event.outcome == "failure"]
    invalid = [event for event in failures if event.failure_reason == "invalid_credentials"]
    known_alternative = [
        event for event in failures if event.failure_reason in {"service_error", "account_locked"}
    ]
    unknown = [
        event for event in failures
        if event.failure_reason not in {"invalid_credentials", "service_error", "account_locked"}
    ]

    detail = None
    if known_alternative:
        rationale = "The logs include a service error or account lock with an alternative explanation."
        detail, evidence = "alternative_failure_reason", known_alternative
    elif unknown:
        rationale = "One or more failures have a missing or unrecognized reason."
        detail, evidence = "failure_reason_unavailable", unknown
    elif len(invalid) < MIN_INVALID_CREDENTIAL_FAILURES:
        rationale = "Too few failures explicitly record invalid credentials."
        detail, evidence = "too_few_invalid_credential_failures", invalid
    else:
        accounts = {event.account_id for event in invalid}
        successes_after_failures = [
            event for event in window.events
            if event.outcome == "success" and event.account_id in accounts
            and event.timestamp > invalid[-1].timestamp
        ]
        if len(accounts) == 1 and successes_after_failures:
            rationale = "A later success on the same account leaves ordinary user retry plausible."
            detail, evidence = "possible_user_retry", invalid + successes_after_failures
        else:
            rationale = "Repeated invalid-credential failures in this window support an analyst review."
            evidence = invalid

    return {
        "status": "insufficient_evidence" if detail else "proposed",
        "technique_id": None if detail else "T1110",
        "technique_name": None if detail else "Brute Force",
        "reason_code": detail or "repeated_invalid_credentials",
        "rationale": rationale,
        "evidence_event_ids": [event.event_id for event in evidence],
    }


def build_alert(window: Window, threshold: int, score: int) -> dict:
    return {
        "alert_id": f"{METHOD}:{window.window_id}",
        "window_id": window.window_id,
        "scenario_run_id": window.run_id,
        "source_id": window.source_id,
        "window_start_utc": utc_text(window.start),
        "window_end_utc_exclusive": utc_text(window.start + timedelta(minutes=WINDOW_MINUTES)),
        "detection_method": METHOD,
        "score": score,
        "threshold": threshold,
        "event_ids": [event.event_id for event in window.events],
        "mapping": map_t1110(window),
    }


def positive_int(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("threshold must be a positive integer")
    return number


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", required=True, type=Path)
    parser.add_argument("--splits", required=True, type=Path)
    parser.add_argument("--partition", choices=PARTITIONS, default="test")
    threshold_source = parser.add_mutually_exclusive_group(required=True)
    threshold_source.add_argument("--calibration-labels", type=Path)
    threshold_source.add_argument("--threshold", type=positive_int)
    args = parser.parse_args(argv)

    try:
        partitions = load_partitions(args.splits)
        windows = build_windows(load_events(args.events, partitions))
        calibration = None
        threshold = args.threshold
        if args.calibration_labels is not None:
            calibration_windows = [w for w in windows if partitions[w.run_id] == "calibration"]
            calibration = calibrate(
                calibration_windows, load_calibration_labels(args.calibration_labels, calibration_windows)
            )
            threshold = calibration["selected_threshold"]

        selected = [w for w in windows if partitions[w.run_id] == args.partition]
        if not selected:
            raise ValueError(f"partition {args.partition!r} contains no windows")
        scored = [(window, window.failure_count) for window in selected]
        alerts = [build_alert(window, threshold, score) for window, score in scored if score >= threshold]

        result = {
            "schema_version": 1,
            "partition": args.partition,
            "window_minutes": WINDOW_MINUTES,
            "threshold": threshold,
            "threshold_source": "calibration" if calibration else "manual",
            "calibration": calibration,
            "windows_evaluated": len(scored),
            "alert_count": len(alerts),
            "alerts": alerts,
        }
    except (OSError, UnicodeError, ValueError, csv.Error) as error:
        parser.exit(2, f"baseline: {error}\n")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

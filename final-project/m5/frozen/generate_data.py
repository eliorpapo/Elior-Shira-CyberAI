"""Produce fictional CSV records locally. No network, accounts or credentials are used."""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random

from m3_core import EVENT_FIELDS, PARTITIONS, utc_text

PILOT_SEED, PILOT_RUNS = 20261220, 2500
SEED, RUN_COUNT = 20270103, 5000
# Counts per 100 focal windows. Every run also contains one background window.
MIX = {"routine": 24, "retry": 16, "outage": 12, "lock": 8, "repeated": 26, "incomplete": 10, "subtle": 4}
SUSPICIOUS = {"repeated", "incomplete", "subtle"}
LABEL_FIELDS = (
    "scenario_run_id",
    "source_id",
    "window_start_utc",
    "detection_label",
    "reference_technique",
    "evidence_sufficiency",
    "case",
)
START = datetime(2026, 9, 1, tzinfo=UTC)


def schedule(seed: int, runs: int):
    """Stratify whole runs before generating records, independently of event draws."""
    if runs <= 0 or runs % 500:
        raise ValueError("runs must be a positive multiple of 500")
    plan = []
    for case, weight in MIX.items():
        unit = runs * weight // 500
        for partition, units in zip(PARTITIONS, (3, 1, 1)):
            plan.extend([(partition, case)] * (unit * units))
    Random(seed).shuffle(plan)
    return plan


def sample_window(case: str, rng: Random, *, pilot=False):
    """Choose an activity profile before sampling its noisy observations.

    A record is (seconds since UTC window start, local account number, reason).
    A None reason is a success. An empty reason is a failure with missing detail.
    """
    n = rng.randint
    invalid = "invalid_credentials"
    if case in ("routine", "background"):
        failures, successes = rng.choice([0, 0, 0, 1, 1, 2]), n(1, 9)
        accounts, span = n(1, 5), n(30, 280)
        reasons = [invalid] * failures
    elif case == "retry":
        failures, successes = n(2, 7), rng.choice([0, 1, 1, 1, 2])
        accounts, span = 1, n(25, 268)
        reasons = [invalid] * failures
    elif case == "outage":
        failures, successes = n(4, 13), n(0, 3)
        accounts, span = n(2, 8), n(55, 282)
        reasons = [rng.choice(["service_error", "service_error", invalid]) for _ in range(failures - 1)] + [
            "service_error"
        ]
    elif case == "lock":
        failures, successes = n(3, 7), n(0, 1)
        accounts, span = 1, n(30, 245)
        reasons = [invalid] * (failures - 1) + ["account_locked"]
    elif case in ("repeated", "incomplete", "subtle"):
        failures = n(2, 5) if case == "subtle" else n(5, 14)
        successes = rng.choice([0, 0, 0, 1, 2])
        accounts = n(1, 4)
        span = n(60, 270) if case == "subtle" else n(9, 115)
        reasons = [invalid] * failures
        if case == "incomplete":
            reasons[rng.randrange(failures)] = rng.choice(["", "", "service_error"])
    else:
        raise ValueError(f"unknown case {case}")
    # Wider timing and more ambiguous benign records in the final experiment.
    if not pilot:
        if case in ("repeated", "incomplete") and rng.random() < 0.30:
            span = n(116, 299)
        if case == "retry" and rng.random() < 0.15:
            accounts = 2
        if case == "outage" and rng.random() < 0.10:
            reasons = ["" if r == "service_error" else r for r in reasons]
    outcomes = reasons + [None] * successes
    if case != "retry":
        rng.shuffle(outcomes)
    offset = n(0, 299 - span)
    # Random placement preserves overlap between classes. The first and last
    # observations need not coincide with the edges of the sampled span.
    times = sorted(n(offset * 1000, (offset + span) * 1000) for _ in outcomes)
    return [(t / 1000, n(1, accounts), reason) for t, reason in zip(times, outcomes)]


def reference(case, records):
    """Ground truth uses the simulated cause. A separate annotation describes visibility."""
    if case not in SUSPICIOUS:
        return "benign", "", "not_applicable"
    failed = [(t, a, r) for t, a, r in records if r is not None]
    users = {a for _, a, _ in failed}
    complete = len(failed) >= 3 and all(r == "invalid_credentials" for _, _, r in failed)
    retry = len(users) == 1 and any(
        r is None and a in users and t > max(f[0] for f in failed) for t, a, r in records
    )
    return "suspicious", "T1110", "sufficient" if complete and not retry else "insufficient"


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def generate(directory: Path, seed=SEED, runs=RUN_COUNT, *, pilot=False):
    plan = schedule(seed, runs)
    rng = Random(seed + 1)
    events, splits = [], []
    labels = {p: [] for p in PARTITIONS}
    prefix = "" if pilot else f"{seed}-"
    for i, (partition, case) in enumerate(plan):
        run, source = f"r{prefix}{i:05d}", f"s{prefix}{i:05d}"
        splits.append((run, partition))
        cases = ["background", case]
        rng.shuffle(cases)
        for j, activity in enumerate(cases):
            start = START + timedelta(minutes=15 * i + 5 * j)
            records = sample_window(activity, rng, pilot=pilot)
            labels[partition].append(
                (run, source, utc_text(start), *reference(activity, records), activity)
            )
            for delta, user, reason in records:
                when = utc_text(start + timedelta(seconds=delta))
                events.append(
                    (
                        f"e{prefix}{len(events):07d}",
                        run,
                        when,
                        source,
                        f"{source}-u{user}",
                        "success" if reason is None else "failure",
                        reason or "",
                    )
                )
    directory.mkdir(parents=True, exist_ok=True)
    write_csv(directory / "scenario-splits.csv", ("scenario_run_id", "partition"), splits)
    write_csv(directory / "events.csv", EVENT_FIELDS, events)
    for partition in PARTITIONS:
        write_csv(directory / f"labels-{partition}.csv", LABEL_FIELDS, labels[partition])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build/data"))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--runs", type=int, default=RUN_COUNT)
    args = parser.parse_args()
    generate(args.out, args.seed, args.runs)
    print(f"Generated {args.runs} runs in {args.out} with seed {args.seed}")

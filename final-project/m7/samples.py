"""Run-level stratified design. Test event streams are materialized only by evaluation."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import timedelta
from random import Random

from common import EVENT_FIELDS, Event, build_windows, gen, utc_text

ARMS = ("standard", "retry_heavy")
RATES = {"standard": 16, "retry_heavy": 32, "interleaved": 32, "sparse": 16, "review": 32}
SEEDS = {
    "standard": 611000,
    "retry_heavy": 622000,
    "interleaved": 633000,
    "sparse": 644000,
    "review": 655000,
}
PARTS = ("train", "calibration", "test")
SIZES = {"train": 15000, "calibration": 5000, "test": 5000}


@contextmanager
def profile(rate, sparse=False):
    old = gen.MIX
    try:
        gen.MIX = dict(old, routine=40 - rate, retry=rate)
        if sparse:
            gen.MIX.update(repeated=14, subtle=16)
        yield
    finally:
        gen.MIX = old


def split_plan(arm):
    # The M5 schedule randomizes and stratifies whole runs before event generation.
    # In evaluation-only challenge arms we use only the test stratum.
    runs = 2500 if arm == "review" else 25000
    with profile(RATES[arm], arm == "sparse"):
        return gen.schedule(SEEDS[arm], runs)


def stream_seed(arm, part):
    return SEEDS[arm] + 10 + PARTS.index(part)


def sample(arm, part, *, shuffle_retries=False):
    if arm not in ARMS and part != "test":
        raise ValueError("Challenge and review cohorts are evaluation-only")
    stream = stream_seed(arm, part)
    rng = Random(stream)
    perturb = Random(stream + 100)
    n = 0
    for i, (split, case) in enumerate(split_plan(arm)):
        if split != part:
            continue
        rid, source = f"r{stream}-{i:05d}", f"s{stream}-{i:05d}"
        pair = ["background", case]
        rng.shuffle(pair)
        events, refs = [], {}
        for j, activity in enumerate(pair):
            start = gen.START + timedelta(minutes=15 * i + 5 * j)
            records = gen.sample_window(activity, rng)
            if (arm == "interleaved" or shuffle_retries) and activity == "retry":
                outcomes = [r for t, u, r in records]
                perturb.shuffle(outcomes)
                records = [(t, u, r) for (t, u, _), r in zip(records, outcomes, strict=True)]
            refs[(rid, source, start)] = (*gen.reference(activity, records), activity)
            for dt, acct, reason in records:
                events.append(
                    Event(
                        f"e{stream}-{n:07d}",
                        rid,
                        start + timedelta(seconds=dt),
                        source,
                        f"{source}-u{acct}",
                        "success" if reason is None else "failure",
                        reason or "",
                    )
                )
                n += 1
        yield events, refs


def training_pairs(arm, part, *, shuffle_retries=False):
    if part == "test":
        raise ValueError("Evaluation is a separate entry point")
    for events, refs in sample(arm, part, shuffle_retries=shuffle_retries):
        for w in build_windows(events):
            yield w, refs[w.key]


def event_row(e):
    return (
        e.event_id,
        e.run_id,
        utc_text(e.timestamp),
        e.source_id,
        e.account_id,
        e.outcome,
        e.failure_reason,
    )


def export(arm, root):
    """Create two model inputs. Store the answer key outside the input directory."""
    data = root / "unlabeled"
    data.mkdir(parents=True)
    events, runs, refs = [], [], []
    for group, answers in sample(arm, "test"):
        events.extend(event_row(e) for e in group)
        runs.append((group[0].run_id, "test"))
        refs.extend((r, s, utc_text(t), *value) for (r, s, t), value in answers.items())
    gen.write_csv(data / "events.csv", EVENT_FIELDS, events)
    gen.write_csv(data / "scenario-splits.csv", ("scenario_run_id", "partition"), runs)
    gen.write_csv(root / "labels-test.csv", gen.LABEL_FIELDS, refs)
    return data

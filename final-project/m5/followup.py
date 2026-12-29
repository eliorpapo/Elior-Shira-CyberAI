"""Reproduce the December FPR follow-up and a disclosed scenario shift, without fitting."""

from __future__ import annotations

import itertools
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from workflow import (
    METHOD,
    METHODS,
    ML,
    POLICIES,
    PROVENANCE,
    check_files,
    decide,
    evaluate_mapping,
    explain,
    generator,
    load_windows,
    metrics,
    references,
    score,
    window_id,
)

COHORTS = (
    ("m4_test", 20270103, False),
    ("december", 20261222, False),
    ("m5_new", 20270110, False),
    ("retry_shift", 20270111, True),
)


def evaluate(folder, name, seed, shifted, seen):
    # Reuse M4 generation verbatim. Change only the relative frequencies for the stress sample.
    mix = generator.MIX
    try:
        if shifted:
            generator.MIX = {**mix, "retry": 32, "routine": 8}
        generator.generate(folder, seed, 5000)
    finally:
        generator.MIX = mix
    if name == "m4_test":
        check_files(folder, PROVENANCE["m4"])
    groups = load_windows(folder)
    all_windows = list(itertools.chain.from_iterable(groups.values()))
    for field, keys in {
        "run": {w.run_id for w in all_windows},
        "source": {w.source_id for w in all_windows},
        "event": {e.event_id for w in all_windows for e in w.events},
        "account": {e.account_id for w in all_windows for e in w.events},
    }.items():
        if seen[field] & keys:
            raise ValueError(f"{field} crosses samples")
        seen[field].update(keys)
    parts = ["test"] if name == "m4_test" else list(groups)
    windows = [w for part in parts for w in groups[part]]
    _, values = score(windows)
    # Complete all detector and mapper output before reading any answers.
    output = {}
    for policy, limits in POLICIES.items():
        alerts = decide(windows, values, limits)
        output[policy] = alerts, explain(windows, alerts)
    labels = {key: ref for part in parts for key, ref in references(folder, part, groups[part]).items()}
    truth = [labels[w.key].label == "suspicious" for w in windows]
    result = {
        "seed": seed,
        "runs": len(windows) // 2,
        "windows": len(windows),
        "events": sum(len(w.events) for w in windows),
        "suspicious": sum(truth),
        "benign": len(windows) - sum(truth),
        "focal_retry_pct": 32 if shifted else 16,
        "detectors": {},
    }
    for policy, (alerts, mappings) in output.items():
        index = {m: {a["window_id"] for a in alerts if a["detection_method"] == m} for m in METHODS}
        index["union"] = index[ML] | index[METHOD]
        for method, keys in index.items():
            flags = [window_id(w) in keys for w in windows]
            counts = metrics(truth, flags)
            if method in METHODS and flags != [v >= POLICIES[policy][method] for v in values[method]]:
                raise ValueError("Alert identity or cutoff mismatch")
            counts["false_alerts_by_case"] = dict(
                Counter(
                    labels[w.key].case
                    for w, flag, t in zip(windows, flags, truth, strict=True)
                    if flag and not t
                )
            )
            result["detectors"][f"{policy}_{method}"] = counts
        result[f"{policy}_mapping"] = evaluate_mapping(windows, labels, alerts, mappings)
    return result


def run():
    seen = {key: set() for key in ("run", "source", "event", "account")}
    with TemporaryDirectory() as temp:
        return {
            name: evaluate(Path(temp) / name, name, seed, shift, seen) for name, seed, shift in COHORTS
        }


def show(result):
    for name, item in result.items():
        print(name, item["windows"], "windows")
        for key, d in item["detectors"].items():
            print(
                f"  {key:25s} TP {d['tp']:4d} FP {d['fp']:4d}  recall {d['recall']:8.4%}  FPR {d['fpr']:8.4%}"
            )


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2, allow_nan=False))

"""Clean rebuild, regression tests and independent checks of the M4 evidence bundle."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
import unittest
from bisect import bisect_left
from collections import Counter
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import sklearn

from features import METHODS
from generate_data import PILOT_RUNS, PILOT_SEED, SEED, generate
from pipeline import ROOT, run
from predict import predict, probability

REFERENCE = ROOT / "outputs"


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lines(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]


def compare(target, actual):
    """BLAS builds can differ slightly. Decisions, counts and links must agree."""
    for path in sorted(target.iterdir()):
        if path.suffix not in (".jsonl", ".json", ".csv") or path.name == "sensitivity.csv":
            continue
        other = actual / path.name
        if path.name == "model.json":
            saved, current = read(path), read(other)
            for key in ("mean", "scale", "coefficients", "intercept"):
                a, b = saved.pop(key), current.pop(key)
                if key == "intercept":
                    a, b = [a], [b]
                check(
                    all(math.isclose(x, y, abs_tol=1e-6, rel_tol=1e-6) for x, y in zip(a, b, strict=True)),
                    f"model {key} differs",
                )
            saved.pop("iterations")
            current.pop("iterations")
            check(saved == current, "settings or thresholds differ")
        elif path.suffix == ".csv":
            # Numerical strings can differ in the final digit across Python platforms.
            expected, got = rows(path), rows(other)
            for i, (a, b) in enumerate(zip(expected, got, strict=True), 2):
                check(a.keys() == b.keys(), f"schema mismatch in {path.name}")
                for key in a:
                    if a[key] != b[key]:
                        check(
                            math.isclose(float(a[key]), float(b[key]), abs_tol=1e-7, rel_tol=1e-9),
                            f"{path.name} row {i} field {key}",
                        )
        elif path.suffix == ".jsonl":
            check(lines(path) == lines(other), f"{path.name} records differ")
        else:
            check(read(path) == read(other), f"{path.name} differs")


def audit(directory, out):
    result = read(out / "results.json")
    model = read(out / "model.json")
    scores = rows(out / "test_predictions.csv")
    calibration = rows(out / "calibration_scores.csv")
    for row in scores + calibration:
        x = [float(row[n]) for n in model["feature_order"]]
        check(probability(model, x) == float(row["logistic_regression_score"]), "score mismatch")
    print("PASS  Independent sigmoid reconstruction for calibration and test scores")
    refs = {r["window_id"]: r for r in scores}
    check(len(refs) == len(scores), "duplicate prediction")
    for method in METHODS:
        # Independent enumeration validates both cutoffs, including the M3 integer convention.
        pairs = [(float(r[method + "_score"]), r["reference"] == "suspicious") for r in calibration]
        pos = sorted(x for x, y in pairs if y)
        neg = sorted(x for x, y in pairs if not y)
        candidates = (
            range(1, int(max(pos + neg)) + 2)
            if method == "failed_login_count"
            else set(pos + neg) | {1.00000001}
        )
        for budget, key in [(5, "thresholds"), (4, "diagnostic_4pct_thresholds")]:
            ranked = []
            for t in candidates:
                tp, fp = len(pos) - bisect_left(pos, t), len(neg) - bisect_left(neg, t)
                if 100 * fp <= budget * len(neg):
                    ranked.append((-tp, fp, t))
            threshold = model[key][method]
            check(min(ranked)[2] == threshold, f"{method} cutoff is not optimal")
            counts = Counter()
            for r in scores:
                predicted = float(r[method + "_score"]) >= threshold
                correct = predicted == (r["reference"] == "suspicious")
                counts[("t" if correct else "f") + ("p" if predicted else "n")] += 1
                if budget == 5:
                    check(int(r[method + "_alert"]) == predicted, "flag mismatch")
            report = next(
                r
                for r in rows(REFERENCE / "sensitivity.csv")
                if r["seed"] == str(SEED)
                and r["method"] == method
                and int(r["calibration_cap_pct"]) == budget
            )
            for name in ("tp", "fp", "fn", "tn"):
                check(counts[name] == int(report[name]), f"{method} sensitivity counts")
                if budget == 5:
                    check(counts[name] == result["test"][method][name], f"{method} matrix")
    print("PASS  Both methods, both calibration budgets and all four confusion matrices")
    alerts = lines(out / "alerts.jsonl")
    mappings = lines(out / "mappings.jsonl")
    by_id = {a["alert_id"]: a for a in alerts}
    check(len(by_id) == len(alerts) == len(mappings), "duplicate alert or missing mapping")
    check(set(by_id) == {m["alert_id"] for m in mappings}, "mapping join failed")
    events = {e["event_id"]: e for e in rows(directory / "events.csv")}
    for m in mappings:
        a = by_id[m["alert_id"]]
        check(a["window_id"] in refs, "unknown test window")
        check(
            bool(m["evidence_event_ids"]) and set(m["evidence_event_ids"]) <= set(a["event_ids"]),
            "invalid evidence references",
        )
        for eid in a["event_ids"]:
            e = events[eid]
            check(
                e["scenario_run_id"] == a["scenario_run_id"] and e["source_id"] == a["source_id"],
                "foreign record",
            )
            # The generator uses normalized UTC. Compare parsed times to allow fractions.
            check(
                datetime.fromisoformat(a["window_start_utc"])
                <= datetime.fromisoformat(e["timestamp"])
                < datetime.fromisoformat(a["window_end_utc_exclusive"]),
                "timestamp outside window",
            )
        if m["status"] == "proposed":
            check(
                m["technique_id"] == "T1110"
                and len(m["evidence_event_ids"]) >= 3
                and all(
                    events[e]["failure_reason"] == "invalid_credentials" for e in m["evidence_event_ids"]
                ),
                "unsupported T1110",
            )
        else:
            check(m["technique_id"] is None and m["rationale"], "unexplained abstention")
    print(f"PASS  {len(alerts)} unique alerts, each with one mapping and traceable source records")
    with TemporaryDirectory() as folder:
        for name in ("events.csv", "scenario-splits.csv"):
            shutil.copyfile(directory / name, Path(folder) / name)
        frozen = predict(Path(folder), out / "model.json")
    check(frozen["alerts"] == alerts and frozen["mappings"] == mappings, "label-free inference failed")
    print("PASS  Saved model reproduced every alert and mapping with all label files removed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="also replay the pilot and all sensitivity runs"
    )
    args = parser.parse_args()
    print(f"Python {sys.version.split()[0]} | scikit-learn {sklearn.__version__}")
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    with TemporaryDirectory() as temp:
        tmp = Path(temp)
        data, out = tmp / "data", tmp / "out"
        generate(data)
        for path in data.glob("*.csv"):
            check(
                path.read_text() == (ROOT / "data" / path.name).read_text(), f"input mismatch: {path.name}"
            )
        print("PASS  Generated input, manifest and labels match the packaged data")
        run(data, out)
        compare(REFERENCE, out)
        print("PASS  Clean fit and replay match the recorded primary results")
        audit(data, out)
        if args.full:
            generate(data, PILOT_SEED, PILOT_RUNS, pilot=True)
            run(data, out, pilot=True)
            compare(ROOT / "development", out)
            print("PASS  Development pilot reproduced")
            subprocess.run(
                [sys.executable, str(ROOT / "sensitivity.py"), "--out", str(out)],
                check=True,
                capture_output=True,
                text=True,
            )
            check(
                rows(out / "sensitivity.csv") == rows(REFERENCE / "sensitivity.csv"),
                "sensitivity analysis differs",
            )
            print("PASS  Six seeds, two calibration budgets and two methods reproduced (24 rows)")
    print("VERIFIED")


if __name__ == "__main__":
    main()

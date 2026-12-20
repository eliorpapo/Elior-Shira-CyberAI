"""Run the M4 offline comparison from CSV through evidence mapping and evaluation."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from evaluate import decide, evaluate_detection, evaluate_mapping, explain, metrics
from features import FEATURES, load_windows, references, vector, window_id
from generate_data import PILOT_RUNS, PILOT_SEED, generate
from m3_core import METHOD, PARTITIONS, calibrate, utc_text
from train import METHODS, ML, fit_and_calibrate, scores

ROOT = Path(__file__).resolve().parent


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def save_lines(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        for row in rows:
            f.write(json.dumps(row, allow_nan=False) + "\n")


def save_table(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def score_table(windows, values, thresholds, labels, dimension):
    rows = []
    for i, w in enumerate(windows):
        ref = labels[w.key]
        row = {
            "window_id": window_id(w),
            "scenario_run_id": w.run_id,
            "source_id": w.source_id,
            "window_start_utc": utc_text(w.start),
            **dict(zip(FEATURES[:dimension], vector(w)[:dimension], strict=True)),
        }
        for method in METHODS:
            score = values[method][i]
            row[method + "_score"] = score
            row[method + "_alert"] = int(score >= thresholds[method])
        row.update(
            {
                "case": ref.case,
                "reference": ref.label,
                "reference_technique": ref.technique,
                "evidence_sufficiency": ref.sufficiency,
            }
        )
        rows.append(row)
    return rows


def report_by_case(rows):
    result = []
    for case in sorted({r["case"] for r in rows}):
        group = [r for r in rows if r["case"] == case]
        for method in METHODS:
            stats = metrics(
                [r["reference"] == "suspicious" for r in group], [bool(r[method + "_alert"]) for r in group]
            )
            result.append(
                {
                    "case": case,
                    "method": method,
                    **{k: stats[k] for k in ("windows", "alerts", "tp", "fp", "tn", "fn")},
                }
            )
    return result


def calibration_table(calibration):
    rows = []
    for method, record in calibration.items():
        for point in record["operating_points"]:
            rows.append(
                {
                    "method": method,
                    **point,
                    "recall": point["true_positives"] / record["suspicious_windows"],
                    "fpr": point["false_positives"] / record["benign_windows"],
                    "selected": int(point["threshold"] == record["selected_threshold"]),
                }
            )
    return rows


def replay(detector):
    """Score the old M3 cases after training. Keep them outside the new benchmark."""
    folder = ROOT / "data" / "m3"
    split = load_windows(folder)
    calibration, test = split["calibration"], split["test"]
    old_labels = references(folder, "calibration", calibration, legacy=True)
    old_cutoff = calibrate(calibration, {k: r.label for k, r in old_labels.items()})["selected_threshold"]
    values = scores(detector.model, test)
    thresholds = detector.thresholds()
    old_flags = [score >= old_cutoff for score in values[METHOD]]
    alerts = decide(test, values, thresholds)
    refs = references(folder, "test", test, legacy=True)
    rows = score_table(test, values, thresholds, refs, detector.model.n_features_in_)
    for row, old in zip(rows, old_flags, strict=True):
        row["original_m3_alert"] = int(old)
    return rows, {
        "original_threshold": old_cutoff,
        "original_m3": metrics([refs[w.key].label == "suspicious" for w in test], old_flags),
        "frozen_m4_methods": evaluate_detection(test, refs, alerts),
    }


def review_examples(test, refs, alerts, mappings):
    """Representative records selected after evaluation. No selection affects scoring."""
    by_id = {window_id(w): w for w in test}
    selected = {}
    decisions = {d["alert_id"]: d for d in mappings}
    for a in alerts:
        if a["detection_method"] != ML:
            continue
        w = by_id[a["window_id"]]
        ref, decision = refs[w.key], decisions[a["alert_id"]]
        key = ref.label + "_" + decision["status"]
        if key not in selected:
            selected[key] = {
                "reference": asdict(ref),
                "alert": a,
                "mapping": decision,
                "records": [{**asdict(e), "timestamp": utc_text(e.timestamp)} for e in w.events],
            }
    return selected


def run(data: Path, out: Path, *, pilot=False):
    split = load_windows(data)
    training, calibration, test = [split[p] for p in PARTITIONS]
    train_refs = references(data, "train", training)
    cal_refs = references(data, "calibration", calibration)
    detector, cal_values = fit_and_calibrate(training, train_refs, calibration, cal_refs, pilot=pilot)
    dimension = detector.model.n_features_in_
    thresholds = detector.thresholds()

    # No test labels are opened until all decisions, including abstentions, are fixed.
    values = scores(detector.model, test)
    alerts = decide(test, values, thresholds)
    mappings = explain(test, alerts)
    test_refs = references(data, "test", test)
    replay_rows, replay_metrics = replay(detector)
    refs = dict(zip(PARTITIONS, (train_refs, cal_refs, test_refs), strict=True))
    results = {
        "partitions": {
            p: {
                "runs": len({w.run_id for w in ws}),
                "windows": len(ws),
                "events": sum(len(w.events) for w in ws),
                "classes": dict(sorted(Counter(r.label for r in refs[p].values()).items())),
            }
            for p, ws in split.items()
        },
        "calibration": {
            m: {k: v for k, v in record.items() if k != "operating_points"}
            for m, record in detector.calibration.items()
        },
        "test": evaluate_detection(test, test_refs, alerts),
        "mapping_on_test_alerts": evaluate_mapping(test, test_refs, alerts, mappings),
        "m3_replay": replay_metrics,
    }
    out.mkdir(parents=True, exist_ok=True)
    save_json(out / "model.json", detector.parameters())
    save_table(
        out / "calibration_scores.csv",
        score_table(calibration, cal_values, thresholds, cal_refs, dimension),
    )
    save_table(out / "operating_points.csv", calibration_table(detector.calibration))
    predictions = score_table(test, values, thresholds, test_refs, dimension)
    save_table(out / "test_predictions.csv", predictions)
    save_table(out / "by_case.csv", report_by_case(predictions))
    save_table(out / "m3_replay.csv", replay_rows)
    save_lines(out / "alerts.jsonl", alerts)
    save_lines(out / "mappings.jsonl", mappings)
    save_json(out / "review_examples.json", review_examples(test, test_refs, alerts, mappings))
    save_json(out / "results.json", results)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--data", type=Path, help="M4 input folder")
    source.add_argument(
        "--pilot", action="store_true", help="reconstruct the original development experiment"
    )
    parser.add_argument("--out", type=Path, default=ROOT / "build", help="output folder")
    args = parser.parse_args()
    try:
        if args.pilot:
            with tempfile.TemporaryDirectory() as tmp:
                generate(Path(tmp), PILOT_SEED, PILOT_RUNS, pilot=True)
                result = run(Path(tmp), args.out, pilot=True)
        else:
            result = run(args.data or ROOT / "data", args.out)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    for name, stats in result["test"].items():
        values = [
            "n/a" if stats[k] is None else f"{stats[k]:.2%}" for k in ("precision", "recall", "f1", "fpr")
        ]
        print(name, " | ".join(f"{k} {v}" for k, v in zip(("precision", "recall", "F1", "FPR"), values)))
    print(f"Recorded the comparison in {args.out}")


if __name__ == "__main__":
    main()

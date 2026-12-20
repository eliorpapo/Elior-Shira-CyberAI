"""Focused M4 regression tests. Run from final-project/m4 with unittest discover."""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from evaluate import decide, evaluate_mapping, explain, metrics
from features import (
    FEATURES,
    ML,
    alert_id,
    load_windows,
    references,
    vector,
    window_id,
)
from generate_data import schedule
from m3_core import (
    METHOD,
    Event,
    build_windows,
    load_partitions,
    map_t1110,
    utc_text,
    utc_timestamp,
)
from pipeline import run
from predict import predict
from train import (
    choose_probability_cutoff,
    fit,
    fit_and_calibrate,
    stricter_cut,
)

DATA = ROOT / "data"
START = utc_timestamp("2026-12-01T23:55:00Z", "test")


def failed(i, **changes):
    return replace(
        Event(
            f"e{i}",
            "run",
            START + timedelta(seconds=i),
            "source",
            "account",
            "failure",
            "invalid_credentials",
        ),
        **changes,
    )


def group(*events):
    result = build_windows(events)
    assert len(result) == 1
    return result[0]


def small():
    return group(failed(1), failed(2), failed(3))


def write_rows(path, rows):
    with path.open("w", newline="") as f:
        csv.writer(f).writerows(rows)


def read_rows(path):
    with path.open(newline="") as f:
        return list(csv.reader(f))


class WindowTests(unittest.TestCase):
    def test_exact_utc_midnight_boundary_and_offsets(self):
        a = failed(1, timestamp=utc_timestamp("2026-12-02T01:59:59.999999+02:00", "a"))
        b = failed(2, timestamp=utc_timestamp("2026-12-02T00:00:00Z", "b"))
        windows = build_windows([b, a])
        self.assertEqual(
            [utc_text(w.start) for w in windows], ["2026-12-01T23:55:00Z", "2026-12-02T00:00:00Z"]
        )

    def test_invalid_offsets_and_local_times(self):
        for suffix in ["", "+00:60", "ZZ", "+24:00"]:
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                utc_timestamp("2026-12-01T10:02:00" + suffix, "row")

    def test_distinct_sources_remain_separate(self):
        self.assertEqual(len(build_windows([failed(1), failed(2, source_id="other")])), 2)

    def test_mixed_runs_in_same_physical_window_rejected(self):
        with self.assertRaisesRegex(ValueError, "multiple scenario runs"):
            build_windows([failed(0), failed(1, run_id="other")])

    def test_input_order_does_not_change_window_or_score_inputs(self):
        events = [failed(i) for i in (4, 1, 8)]
        self.assertEqual(group(*events), group(*reversed(events)))

    def test_id_includes_scenario_and_detector_for_independent_runs(self):
        left = small()
        right = group(*[failed(i, run_id="different") for i in (1, 2, 3)])
        self.assertNotEqual(window_id(left), window_id(right))
        alerts = decide([left, right], {METHOD: [3, 3], ML: [0.5, 0.5]}, {METHOD: 3, ML: 0.5})
        self.assertEqual(len({a["alert_id"] for a in alerts}), 4)

    def test_delimiter_and_percent_escape_do_not_collide(self):
        w = small()
        cases = [("a|b", "c"), ("a", "b|c"), ("a%7Cb", "c"), ("א", "a|b")]
        ids = {alert_id(ML, replace(w, run_id=r, source_id=s)) for r, s in cases}
        self.assertEqual(len(ids), len(cases))

    def test_duplicate_alert_keys_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate alert"):
            decide([small(), small()], {METHOD: [3, 3], ML: [0, 0]}, {METHOD: 3, ML: 0.5})


class FeatureTests(unittest.TestCase):
    def test_known_numerical_features(self):
        w = group(
            failed(1),
            failed(3, account_id="second", failure_reason="service_error"),
            failed(9, outcome="success", failure_reason=""),
        )
        self.assertEqual(vector(w), (2, 2 / 3, 2, 8.0, 4.0, 2.0, 0.5, 1, 1))

    def test_success_only_singleton_and_zero_denominators(self):
        w = group(failed(0, outcome="success", failure_reason=""))
        self.assertEqual(vector(w), (0, 0, 1, 0, 0, 0, 0, 0, 1))

    def test_raw_ids_do_not_enter_model_even_with_time_ties(self):
        a = failed(1, event_id="a")
        b = failed(1, event_id="b", outcome="success", failure_reason="")
        renamed = [
            replace(e, event_id=new_id, source_id="alt", account_id="other", run_id="new")
            for e, new_id in [(a, "z"), (b, "y")]
        ]
        self.assertEqual(vector(group(a, b)), vector(group(*renamed)))
        self.assertEqual(vector(group(a, b))[-1], 0)
        self.assertEqual(len(vector(group(a, b))), len(FEATURES))

    def test_failure_reason_can_change_without_importing_mapping_result(self):
        w = group(failed(1), failed(2), failed(3, failure_reason=""))
        self.assertEqual(vector(w), vector(small()))
        self.assertNotEqual(map_t1110(w)["status"], map_t1110(small())["status"])


class EvidenceTests(unittest.TestCase):
    def test_weak_evidence_preserves_high_score_alert(self):
        w = group(failed(1), failed(2), failed(3, failure_reason=""))
        alerts = decide([w], {METHOD: [3], ML: [1.0]}, {METHOD: 4, ML: 0.8})
        before = json.dumps(alerts)
        result = explain([w], alerts)[0]
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIsNone(result["technique_id"])
        self.assertEqual(result["evidence_event_ids"], ["e3"])
        self.assertEqual(json.dumps(alerts), before)
        self.assertNotIn("mapping", alerts[0])

    def test_shared_alerts_use_identical_evidence_despite_different_scores(self):
        w = small()
        alerts = decide([w], {METHOD: [3], ML: [0.3]}, {METHOD: 3, ML: 0.3})
        left, right = explain([w], alerts)
        self.assertNotEqual(left.pop("alert_id"), right.pop("alert_id"))
        self.assertEqual(left, right)
        self.assertEqual(left["technique_id"], "T1110")
        self.assertEqual(left["evidence_event_ids"], ["e1", "e2", "e3"])

    def test_known_alternatives_and_unknown_reason_abstain(self):
        for reason in ["account_locked", "service_error", "", "unrecognized"]:
            w = group(failed(1), failed(2), failed(3), failed(4, failure_reason=reason))
            self.assertIsNone(map_t1110(w)["technique_id"])

    def test_last_success_on_same_account(self):
        w = group(failed(1), failed(2), failed(3), failed(4, outcome="success", failure_reason=""))
        self.assertEqual(map_t1110(w)["reason_code"], "possible_user_retry")

    def test_two_records_do_not_support_mapping(self):
        self.assertEqual(
            map_t1110(group(failed(1), failed(2)))["reason_code"], "too_few_invalid_credential_failures"
        )

    def test_orphan_mapping_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "one mapping"):
            evaluate_mapping([], {}, [], [{"alert_id": "unknown"}])


class CalibrationTests(unittest.TestCase):
    def test_score_equal_to_cutoff_is_positive(self):
        alerts = decide([small()], {METHOD: [3], ML: [0.125]}, {METHOD: 3, ML: 0.125})
        self.assertEqual(len(alerts), 2)

    def test_exact_five_percent_and_tighter_budget(self):
        result = choose_probability_cutoff(
            [0.95, 0.9] + [0.1] * 19, ["benign", "suspicious"] + ["benign"] * 19
        )
        self.assertEqual(result["selected_threshold"], 0.9)
        self.assertEqual(result["selected_false_positive_rate"], 0.05)
        self.assertGreater(stricter_cut(result), 1.0)

    def test_all_scores_tied_at_one_can_still_emit_zero_alerts(self):
        result = choose_probability_cutoff([1, 1], ["suspicious", "benign"])
        self.assertTrue(result["zero_alerts"])
        self.assertGreater(result["selected_threshold"], 1.0)

    def test_reject_missing_classes_nonfinite_and_wrong_length(self):
        for values, labels in [
            ([0.5], ["benign"]),
            ([0, float("nan")], ["benign", "suspicious"]),
            ([0.3], ["benign", "suspicious"]),
        ]:
            with self.assertRaises(ValueError):
                choose_probability_cutoff(values, labels)

    def test_sweep_matches_independent_exhaustive_search(self):
        rng = Random(73)
        labels = ["benign"] * 60 + ["suspicious"] * 40
        for _ in range(100):
            values = [rng.randint(0, 15) / 15 for _ in labels]
            ranked = [
                (sum(v >= t for v in values[60:]), -sum(v >= t for v in values[:60]), t)
                for t in set(values) | {1.00000001}
                if sum(v >= t for v in values[:60]) <= 3
            ]
            self.assertEqual(
                choose_probability_cutoff(values, labels)["selected_threshold"], max(ranked)[2]
            )

    def test_confusion_matrix_and_undefined_precision(self):
        r = metrics([True, True, True, False, False], [True, True, False, False, True])
        self.assertEqual([r[k] for k in ("tp", "fp", "tn", "fn")], [2, 1, 1, 1])
        self.assertAlmostEqual(r["f1"], 2 / 3)
        self.assertEqual(r["fpr"], 0.5)
        self.assertIsNone(metrics([True, False], [False, False])["precision"])


class DataTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name) / "input"
        self.out = Path(tmp.name) / "output"
        shutil.copytree(DATA / "m3", self.data)
        for part in ("train", "test", "calibration"):
            path = self.data / f"labels-{part}.csv"
            rows = read_rows(path)
            write_rows(path, [rows[0] + ["case"]] + [r + ["example"] for r in rows[1:]])

    def test_duplicate_event_claiming_another_run(self):
        path = self.data / "events.csv"
        rows = read_rows(path)
        rows[-1][0] = rows[1][0]
        write_rows(path, rows)
        with self.assertRaisesRegex(ValueError, "duplicate event ID"):
            load_windows(self.data)

    def test_reject_duplicate_partition_assignment(self):
        path = self.data / "scenario-splits.csv"
        with path.open("a") as f:
            f.write("train-01,test\n")
        with self.assertRaisesRegex(ValueError, "duplicate partition"):
            load_partitions(path)

    def test_reject_foreign_and_missing_references(self):
        split = load_windows(self.data)
        with self.assertRaisesRegex(ValueError, "unknown"):
            references(self.data, "test", split["calibration"])
        path = self.data / "labels-test.csv"
        write_rows(path, read_rows(path)[:-1])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            references(self.data, "test", split["test"])

    def test_split_counts_and_scenario_balance(self):
        plan = schedule(22, 500)
        for part, expected in [("train", 300), ("calibration", 100), ("test", 100)]:
            cases = [c for p, c in plan if p == part]
            self.assertEqual(len(cases), expected)
            self.assertEqual(len(set(cases)), 7)
        self.assertNotEqual(plan, schedule(23, 500))

    def test_scaler_fits_training_only(self):
        split = load_windows(self.data)
        ws = split["train"]
        labels = references(self.data, "train", ws)
        model = fit(ws, labels)
        np.testing.assert_allclose(
            model.named_steps["scale"].mean_, np.mean([vector(w) for w in ws], axis=0)
        )
        with self.assertRaisesRegex(ValueError, "overlap"):
            fit_and_calibrate(ws, labels, ws, labels)

    def test_test_labels_cannot_change_model_alerts_or_mappings(self):
        run(self.data, self.out)
        files = ["model.json", "operating_points.csv", "alerts.jsonl", "mappings.jsonl"]
        before = [(self.out / f).read_bytes() for f in files]
        path = self.data / "labels-test.csv"
        rows = read_rows(path)
        for row in rows[1:]:
            row[3:6] = (
                ["benign", "", "not_applicable"]
                if row[3] == "suspicious"
                else ["suspicious", "T1110", "insufficient"]
            )
        write_rows(path, rows)
        run(self.data, self.out)
        self.assertEqual(before, [(self.out / f).read_bytes() for f in files])

    def test_test_outcomes_cannot_change_fit_or_cutoffs(self):
        run(self.data, self.out)
        before = (self.out / "model.json").read_bytes()
        path = self.data / "events.csv"
        rows = read_rows(path)
        for row in rows[1:]:
            if row[1].startswith("test-"):
                row[5:] = ["success", ""]
        write_rows(path, rows)
        run(self.data, self.out)
        self.assertEqual(before, (self.out / "model.json").read_bytes())

    def test_reference_model_matches_sklearn_without_label_files(self):
        run(self.data, self.out)
        for path in self.data.glob("labels-*.csv"):
            path.unlink()
        result = predict(self.data, self.out / "model.json")
        for field in ("alerts", "mappings"):
            expected = (self.out / f"{field}.jsonl").read_text().splitlines()
            self.assertEqual(result[field], [json.loads(line) for line in expected])

    def test_invalid_cli_input_reports_error_without_results(self):
        bad = self.data / "events.csv"
        bad.write_text("bad\n")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "pipeline.py"), "--data", str(self.data), "--out", str(self.out)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("missing CSV fields", proc.stderr)
        self.assertFalse((self.out / "results.json").exists())


class StandaloneTests(unittest.TestCase):
    def test_saved_model_without_site_packages_or_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "scored.json"
            subprocess.run(
                [
                    sys.executable,
                    "-S",
                    str(ROOT / "predict.py"),
                    "--data",
                    str(ROOT / "examples"),
                    "--out",
                    str(out),
                ],
                cwd=folder,
                capture_output=True,
                check=True,
            )
            self.assertEqual(
                json.loads(out.read_text()), json.loads((ROOT / "examples/expected.json").read_text())
            )

    def test_inference_only_input_cannot_train(self):
        with self.assertRaisesRegex(ValueError, "each partition"):
            load_windows(ROOT / "examples")

    def test_missing_partition_cannot_be_silently_scored(self):
        with self.assertRaisesRegex(ValueError, "no windows"):
            predict(ROOT / "examples", ROOT / "outputs/model.json", "train")

    def test_stricter_cutoffs_only_remove_alerts(self):
        folder = ROOT / "examples"
        model = ROOT / "outputs/model.json"
        primary = predict(folder, model)
        strict = predict(folder, model, stricter=True)
        self.assertTrue(all(strict["thresholds"][k] >= t for k, t in primary["thresholds"].items()))
        self.assertLessEqual(
            {a["alert_id"] for a in strict["alerts"]}, {a["alert_id"] for a in primary["alerts"]}
        )

    def test_model_rejects_incompatible_feature_order(self):
        with tempfile.TemporaryDirectory() as folder:
            model = json.loads((ROOT / "outputs/model.json").read_text())
            model["feature_order"].reverse()
            wrong = Path(folder) / "wrong.json"
            wrong.write_text(json.dumps(model))
            with self.assertRaisesRegex(ValueError, "feature order"):
                predict(ROOT / "examples", wrong)

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from baseline import (
    Event,
    build_windows,
    calibrate,
    load_calibration_labels,
    load_events,
    load_partitions,
    map_t1110,
    utc_timestamp,
    utc_text,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def event(event_id, timestamp, *, run="run-a", source="source-a", account="account-a",
          outcome="failure", reason="invalid_credentials"):
    return Event(event_id, run, utc_timestamp(timestamp, "test"), source, account, outcome, reason)


def failures(count, *, source="source-a"):
    return [event(f"event-{i}", f"2026-12-09T10:00:{i:02d}Z", source=source) for i in range(count)]


def command(events=None, labels=None):
    return [
        sys.executable, str(ROOT / "baseline.py"),
        "--events", str(events or EXAMPLES / "events.csv"),
        "--splits", str(EXAMPLES / "scenario-splits.csv"),
        "--calibration-labels", str(labels or EXAMPLES / "labels-calibration.csv"),
    ]


class WindowTests(unittest.TestCase):
    def test_exact_inclusive_start_and_exclusive_end(self):
        windows = build_windows([
            event("e4", "2026-12-09T10:05:00Z"),
            event("e1", "2026-12-09T09:59:59.999999Z"),
            event("e3", "2026-12-09T10:04:59.999999Z"),
            event("e2", "2026-12-09T10:00:00Z"),
        ])
        self.assertEqual([utc_text(w.start) for w in windows], [
            "2026-12-09T09:55:00Z", "2026-12-09T10:00:00Z", "2026-12-09T10:05:00Z",
        ])
        self.assertEqual([[e.event_id for e in w.events] for w in windows], [
            ["e1"], ["e2", "e3"], ["e4"],
        ])

    def test_normalizes_offsets_before_bucketing_across_midnight(self):
        windows = build_windows([
            event("last", "2026-12-09T23:59:59Z"),
            event("next", "2026-12-10T02:00:00+02:00"),
        ])
        self.assertEqual([utc_text(w.start) for w in windows], [
            "2026-12-09T23:55:00Z", "2026-12-10T00:00:00Z",
        ])

    def test_sources_never_share_a_window(self):
        left = event("left", "2026-12-09T10:00:01Z", source="source-a")
        right = replace(left, event_id="right", source_id="source-b")
        self.assertEqual([w.failure_count for w in build_windows([left, right])], [1, 1])

    def test_rejects_naive_and_invalid_timestamps(self):
        with self.assertRaisesRegex(ValueError, "must include a UTC offset"):
            event("local", "2026-12-09T10:00:00")
        with self.assertRaisesRegex(ValueError, "invalid ISO 8601"):
            event("invalid", "not-a-timestamp")

    def test_rejects_malformed_offsets_before_normalization(self):
        for offset in ("+00:60", "-01:99", "+24:00", "+00:00:60", "ZZ"):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, "invalid ISO 8601"):
                event("bad-offset", "2026-12-09T10:04:59" + offset)

    def test_utc_conversion_and_exclusive_end_must_fit_date_range(self):
        for value in ("0001-01-01T00:00:00+02:00", "9999-12-31T23:55:00Z"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "outside supported"):
                event("out-of-range", value)
        event("in-range", "9999-12-31T23:54:59.999999Z")

    def test_fractional_seconds_and_non_hour_offset_at_year_boundary(self):
        windows = build_windows([
            event("after", "2027-01-01T05:45:00.0+05:45"),
            event("before", "2027-01-01T05:44:59.99999+05:45"),
        ])
        self.assertEqual([utc_text(w.start) for w in windows], [
            "2026-12-31T23:55:00Z", "2027-01-01T00:00:00Z",
        ])

    def test_cannot_build_one_physical_window_from_two_scenario_runs(self):
        first = event("first", "2026-12-09T10:00:00Z", run="train-run")
        other = replace(first, event_id="other", run_id="test-run")
        with self.assertRaisesRegex(ValueError, "belongs to multiple scenario runs"):
            build_windows([first, other])


class SplitAndCalibrationTests(unittest.TestCase):
    def test_rejects_a_scenario_run_assigned_to_two_partitions(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "splits.csv"
            manifest.write_text("scenario_run_id,partition\nreused,train\nreused,test\n")
            with self.assertRaisesRegex(ValueError, "duplicate partition assignment"):
                load_partitions(manifest)

    def test_rejects_event_from_an_unassigned_run(self):
        partitions = load_partitions(EXAMPLES / "scenario-splits.csv")
        partitions.pop("test-02")
        with self.assertRaisesRegex(ValueError, "no partition assignment"):
            load_events(EXAMPLES / "events.csv", partitions)

    def test_rejects_event_id_reused_across_train_and_test(self):
        partitions = load_partitions(EXAMPLES / "scenario-splits.csv")
        with (EXAMPLES / "events.csv").open(newline="") as file:
            rows = list(csv.reader(file))
        event_id = rows[1][0]
        test_row = next(row for row in rows[1:] if row[1] == "test-01")
        test_row[0] = event_id
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.csv"
            with path.open("w", newline="") as file:
                csv.writer(file).writerows(rows)
            with self.assertRaisesRegex(ValueError, "duplicate event ID"):
                load_events(path, partitions)

    def test_rejects_test_labels_passed_to_calibration(self):
        partitions = load_partitions(EXAMPLES / "scenario-splits.csv")
        windows = build_windows(load_events(EXAMPLES / "events.csv", partitions))
        calibration_windows = [w for w in windows if partitions[w.run_id] == "calibration"]
        with self.assertRaisesRegex(ValueError, "an existing calibration window"):
            load_calibration_labels(EXAMPLES / "labels-test.csv", calibration_windows)

    def test_rejects_missing_calibration_labels(self):
        partitions = load_partitions(EXAMPLES / "scenario-splits.csv")
        windows = build_windows(load_events(EXAMPLES / "events.csv", partitions))
        calibration_windows = [w for w in windows if partitions[w.run_id] == "calibration"]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "labels.csv"
            lines = (EXAMPLES / "labels-calibration.csv").read_text().splitlines()
            path.write_text("\n".join(lines[:-1]) + "\n")
            with self.assertRaisesRegex(ValueError, "missing labels"):
                load_calibration_labels(path, calibration_windows)

    def test_calibrates_at_the_lowest_equivalent_threshold(self):
        benign = build_windows(failures(2, source="benign"))[0]
        suspicious = build_windows(failures(5, source="suspicious"))[0]
        outcome = calibrate([benign, suspicious], {benign.key: "benign", suspicious.key: "suspicious"})
        self.assertEqual(outcome["selected_threshold"], 3)
        self.assertEqual(outcome["selected_recall"], 1.0)
        self.assertEqual(outcome["selected_false_positive_rate"], 0.0)

    def test_zero_alert_operating_point_is_valid_when_scores_overlap(self):
        benign = build_windows(failures(4, source="benign"))[0]
        suspicious = build_windows(failures(4, source="suspicious"))[0]
        outcome = calibrate([benign, suspicious], {benign.key: "benign", suspicious.key: "suspicious"})
        self.assertTrue(outcome["zero_alerts"])
        self.assertEqual(outcome["selected_threshold"], 5)
        self.assertEqual(outcome["selected_recall"], 0.0)

    def test_calibration_rejects_a_single_class(self):
        only_benign = build_windows(failures(1))[0]
        with self.assertRaisesRegex(ValueError, "requires both benign and suspicious"):
            calibrate([only_benign], {only_benign.key: "benign"})

    def test_exactly_five_percent_false_positives_is_eligible(self):
        all_windows = [
            build_windows(failures(4 if i == 0 else 1, source=f"benign-{i}"))[0]
            for i in range(20)
        ]
        labels = {window.key: "benign" for window in all_windows}
        suspicious = build_windows(failures(4, source="suspicious"))[0]
        labels[suspicious.key] = "suspicious"
        outcome = calibrate([*all_windows, suspicious], labels)
        self.assertEqual(outcome["selected_false_positive_rate"], 0.05)
        self.assertEqual(outcome["selected_recall"], 1.0)


class MappingTests(unittest.TestCase):
    def test_proposal_points_to_logged_invalid_credential_events(self):
        result = map_t1110(build_windows(failures(3))[0])
        self.assertEqual(result["status"], "proposed")
        self.assertEqual(result["technique_id"], "T1110")
        self.assertEqual(result["evidence_event_ids"], ["event-0", "event-1", "event-2"])

    def test_two_explicit_failures_are_insufficient_for_the_mapping_rule(self):
        result = map_t1110(build_windows(failures(2))[0])
        self.assertEqual(result["reason_code"], "too_few_invalid_credential_failures")
        self.assertIsNone(result["technique_id"])

    def test_missing_or_unknown_reason_withholds_the_mapping(self):
        for reason in ("", "unknown"):
            with self.subTest(reason=reason):
                inputs = failures(4)
                inputs[-1] = replace(inputs[-1], failure_reason=reason)
                result = map_t1110(build_windows(inputs)[0])
                self.assertEqual(result["status"], "insufficient_evidence")
                self.assertEqual(result["reason_code"], "failure_reason_unavailable")
                self.assertEqual(result["evidence_event_ids"], ["event-3"])

    def test_service_errors_and_account_locks_are_competing_evidence(self):
        for reason in ("service_error", "account_locked"):
            with self.subTest(reason=reason):
                inputs = failures(4)
                inputs[-1] = replace(inputs[-1], failure_reason=reason)
                result = map_t1110(build_windows(inputs)[0])
                self.assertIsNone(result["technique_id"])
                self.assertEqual(result["reason_code"], "alternative_failure_reason")
                self.assertEqual(result["evidence_event_ids"], ["event-3"])

    def test_later_success_on_the_same_single_account_flags_possible_retry(self):
        inputs = failures(4)
        inputs.append(event("success", "2026-12-09T10:01:00Z", outcome="success", reason=""))
        result = map_t1110(build_windows(inputs)[0])
        self.assertEqual(result["reason_code"], "possible_user_retry")
        self.assertIn("success", result["evidence_event_ids"])

    def test_success_on_an_unrelated_account_does_not_erase_other_evidence(self):
        inputs = failures(4)
        inputs.append(event("success", "2026-12-09T10:01:00Z", account="other",
                            outcome="success", reason=""))
        result = map_t1110(build_windows(inputs)[0])
        self.assertEqual(result["technique_id"], "T1110")
        self.assertNotIn("success", result["evidence_event_ids"])


class CliTests(unittest.TestCase):
    def test_reference_labels_cover_each_partition_exactly_once(self):
        splits = load_partitions(EXAMPLES / "scenario-splits.csv")
        windows = build_windows(load_events(EXAMPLES / "events.csv", splits))
        for partition in ("train", "calibration", "test"):
            expected = [w.key for w in windows if splits[w.run_id] == partition]
            with (EXAMPLES / f"labels-{partition}.csv").open(newline="") as file:
                labels = list(csv.DictReader(file))
            actual = [(r["scenario_run_id"], r["source_id"], utc_timestamp(r["window_start_utc"], partition))
                      for r in labels]
            self.assertCountEqual(actual, expected)
            self.assertEqual({r["detection_label"] for r in labels}, {"benign", "suspicious"})

    def test_documented_test_confusion_matrix(self):
        result = json.loads(subprocess.check_output(command(), text=True))
        flagged = {(a["scenario_run_id"], a["source_id"], a["window_start_utc"]) for a in result["alerts"]}
        with (EXAMPLES / "labels-test.csv").open(newline="") as file:
            labels = list(csv.DictReader(file))
        positives = {(r["scenario_run_id"], r["source_id"], r["window_start_utc"])
                     for r in labels if r["detection_label"] == "suspicious"}
        tp, fp = len(flagged & positives), len(flagged - positives)
        tn, fn = len(labels) - len(flagged | positives), len(positives - flagged)
        self.assertEqual((tp, fp, tn, fn), (2, 3, 3, 0))

    def test_readme_command_reproduces_expected_output_and_evidence(self):
        run = subprocess.run(command(), check=True, capture_output=True, text=True)
        self.assertEqual(run.stdout, (EXAMPLES / "expected-test-alerts.json").read_text())
        self.assertEqual(run.stderr, "")
        result = json.loads(run.stdout)
        self.assertEqual((result["threshold"], result["windows_evaluated"], result["alert_count"]), (4, 8, 5))
        alerts = {alert["source_id"]: alert for alert in result["alerts"]}
        self.assertEqual(alerts["demo-incomplete"]["score"], result["threshold"])
        self.assertEqual(alerts["demo-evidence"]["mapping"]["technique_id"], "T1110")
        self.assertEqual(sum(a["mapping"]["status"] == "insufficient_evidence" for a in alerts.values()), 4)
        self.assertNotIn("demo-boundary", alerts)
        self.assertNotIn("demo-normal", alerts)
        for alert in alerts.values():
            self.assertTrue(set(alert["mapping"]["evidence_event_ids"]).issubset(alert["event_ids"]))

    def test_threshold_is_unchanged_when_held_out_events_change(self):
        original = json.loads(subprocess.check_output(command(), text=True))
        with (EXAMPLES / "events.csv").open(newline="") as file:
            rows = list(csv.DictReader(file))
        for row in rows:
            if row["scenario_run_id"].startswith("test-"):
                row.update(outcome="success", failure_reason="")
        with tempfile.TemporaryDirectory() as folder:
            events = Path(folder) / "events.csv"
            with events.open("w", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(reversed(rows))
            changed = json.loads(subprocess.check_output(command(events=events), text=True))
        self.assertEqual(original["calibration"], changed["calibration"])
        self.assertEqual(changed["alerts"], [])

    def test_bad_input_exits_with_a_clear_error_and_no_partial_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.csv"
            path.write_text("event_id\nmissing-columns\n")
            run = subprocess.run(command(events=path), capture_output=True, text=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn("missing CSV fields", run.stderr)
        self.assertEqual(run.stdout, "")


if __name__ == "__main__":
    unittest.main()

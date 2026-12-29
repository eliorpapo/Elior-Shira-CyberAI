"""Black-box ingestion and traceability tests. Start with unlabeled inputs only."""

import json
import math
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from subprocess import run

from dashboard import render
from workflow import (
    EXAMPLES,
    FROZEN,
    METHOD,
    ML,
    PROVENANCE,
    ROOT,
    alert_id,
    build,
    check_files,
    encode,
    predict,
    read_input,
)


class InputTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "batch"
        self.data.mkdir()
        self.events = self.data / "events.csv"
        self.split = self.data / "scenario-splits.csv"
        self.split.write_text("scenario_run_id,partition\nr1,test\n")

    def rows(self, *lines):
        self.events.write_text(
            "event_id,scenario_run_id,timestamp,source_id,account_id,outcome,failure_reason\n"
            + "\n".join(lines)
            + "\n",
            encoding="utf-8",
        )

    def basic(self):
        self.rows("e,r1,2026-10-10T10:00:00Z,s,a,success,")

    def test_start_inclusive_next_boundary_and_offsets(self):
        self.rows(
            "e1,r1,2026-10-10T10:04:59.999999Z,s,a,success,",
            "e2,r1,2026-10-10T12:05:00+02:00,s,a,success,",
            "e3,r1,2026-10-10T10:00:00Z,s,a,success,",
        )
        windows = build(self.data)["windows"]
        self.assertEqual([x["event_count"] for x in windows], [2, 1])
        self.assertEqual(windows[0]["end_exclusive_utc"], windows[1]["start_utc"])

    def test_no_offset(self):
        self.rows("e,r1,2026-10-10T10:04:59,s,a,success,")
        with self.assertRaisesRegex(ValueError, "UTC offset"):
            build(self.data)

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            build(self.data)

    def test_wrong_header_or_label_injection(self):
        self.basic()
        self.events.write_text(self.events.read_text().replace("outcome,", "outcome,detection_label,"))
        with self.assertRaisesRegex(ValueError, "exactly"):
            build(self.data)

    def test_wrong_field_count(self):
        self.rows("e,r1,2026-10-10T10:00:00Z,s,a,success")
        with self.assertRaisesRegex(ValueError, "header"):
            build(self.data)

    def test_bad_status_or_misleading_success(self):
        for value in ("unknown,", "success,service_error"):
            self.rows("e,r1,2026-10-10T10:00:00Z,s,a," + value)
            with self.assertRaises(ValueError):
                build(self.data)

    def test_empty_input(self):
        self.rows()
        with self.assertRaisesRegex(ValueError, "no authentication events"):
            build(self.data)

    def test_undeclared_run(self):
        self.rows("e,r2,2026-10-10T10:00:00Z,s,a,success,")
        with self.assertRaisesRegex(ValueError, "no partition"):
            build(self.data)

    def test_split_conflict(self):
        self.basic()
        with self.split.open("a") as f:
            f.write("r1,train\n")
        with self.assertRaisesRegex(ValueError, "duplicate partition"):
            build(self.data)

    def test_review_cannot_include_training_or_calibration(self):
        self.basic()
        for part in ("train", "calibration"):
            self.split.write_text("scenario_run_id,partition\nr1," + part + "\n")
            with self.assertRaisesRegex(ValueError, "test runs only"):
                build(self.data)

    def test_two_runs_cannot_share_source_and_time(self):
        with self.split.open("a") as f:
            f.write("r2,test\n")
        self.rows("e,r1,2026-10-10T10:00:00Z,s,a,success,", "x,r2,2026-10-10T10:02:00Z,s,a,success,")
        with self.assertRaisesRegex(ValueError, "multiple scenario"):
            build(self.data)

    def test_no_alert_is_valid(self):
        self.basic()
        result = build(self.data)
        self.assertEqual(result["summary"]["quiet_windows"], 1)
        self.assertEqual(result["cases"], [])
        self.assertEqual(result["alerts"], [])

    def test_outage_routes_only_to_count_lane(self):
        self.rows(*(f"e{i},r1,2026-10-10T10:00:{i:02d}Z,s,a,failure,service_error" for i in range(9)))
        (c,) = build(self.data)["cases"]
        self.assertEqual(c["lane"], "comparison")
        self.assertEqual(c["scores"][METHOD], 9)
        self.assertFalse(c["flags"][ML])
        self.assertEqual(c["mapping"]["reason_code"], "alternative_failure_reason")

    def test_extra_label_file_ignored_and_input_order_stable(self):
        for file in [self.events, self.split]:
            lines = (EXAMPLES / file.name).read_text().splitlines()
            file.write_text("\n".join([lines[0], *reversed(lines[1:])]) + "\n")
        (self.data / "labels-test.csv").write_bytes(bytes([255, 252]))
        self.assertEqual(build(self.data), build())

    def test_batch_id_changes_even_if_only_a_quiet_event_changes(self):
        self.basic()
        old = build(self.data)["summary"]
        self.rows("e,r1,2026-10-10T10:00:00Z,s,different,success,")
        self.assertNotEqual(old["batch_id"], build(self.data)["summary"]["batch_id"])

    def test_model_edit_detected(self):
        shutil.copytree(FROZEN, self.data, dirs_exist_ok=True)
        (self.data / "model.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "model.json"):
            check_files(self.data, PROVENANCE["frozen"])

    def test_rendered_csv_cannot_close_script_element(self):
        payload = "</script><i>example</i>"
        self.rows(
            *(
                f"e{i},r1,2026-10-10T10:00:{i:02d}Z,s,{payload},failure,invalid_credentials"
                for i in range(9)
            )
        )
        page = render(build(self.data), [])
        self.assertNotIn(payload, page)
        self.assertIn("\\u003c/script", page)


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = build()

    def test_expected_delivery_counts(self):
        self.assertEqual(
            [
                self.packet["summary"][k]
                for k in [
                    "runs",
                    "events",
                    "windows",
                    "alerts",
                    "cases",
                    "quiet_windows",
                    "proposals",
                    "withheld",
                ]
            ],
            [4, 56, 8, 4, 3, 5, 2, 1],
        )

    def test_agrees_with_frozen_m4_stricter_entrypoint(self):
        expected = predict(EXAMPLES, FROZEN / "model.json", stricter=True)
        for k in ("alerts", "mappings"):
            self.assertEqual(self.packet[k], expected[k])

    def test_no_reference_data_or_decisions_in_detection(self):
        for token in (
            "detection_label",
            "reference_technique",
            "evidence_sufficiency",
            '"decision"',
            '"reference"',
        ):
            self.assertNotIn(token, encode(self.packet))

    def test_dual_alerts_link_to_one_case(self):
        a = self.packet["alerts"]
        ids = {row["alert_id"] for row in a}
        self.assertEqual(len(ids), len(a))
        self.assertEqual(ids, {m["alert_id"] for m in self.packet["mappings"]})
        self.assertEqual(ids, {i for c in self.packet["cases"] for i in c["alert_ids"]})
        self.assertEqual(len(self.packet["cases"][0]["alert_ids"]), 2)

    def test_event_citations_are_local_and_time_ordered(self):
        for c in self.packet["cases"]:
            self.assertTrue(
                set(c["mapping"]["evidence_event_ids"]) <= {e["event_id"] for e in c["events"]}
            )
            self.assertTrue(all(e["source_id"] == c["source_id"] for e in c["events"]))
            self.assertEqual(
                c["events"], sorted(c["events"], key=lambda e: (e["timestamp"], e["event_id"]))
            )

    def test_high_score_does_not_force_a_mapping(self):
        c = self.packet["cases"][0]
        self.assertGreater(c["scores"][ML], 0.99)
        self.assertIsNone(c["mapping"]["technique_id"])
        self.assertEqual(c["mapping"]["evidence_event_ids"], ["e20270103-0000121"])

    def test_score_explanation_reconstructs_probability(self):
        for c in self.packet["cases"]:
            x = c["explanation"]
            self.assertEqual(len(x["contributions"]), 9)
            z = x["intercept"] + sum(x["contributions"].values())
            self.assertEqual(round(1 / (1 + math.exp(-z)), 8), c["scores"][ML])

    def test_alert_ids_distinguish_methods_runs_and_escaped_fields(self):
        w = read_input(EXAMPLES)[0]
        options = ["a|b", "a", "b|c", "c", "a%7Cb", "קבוצה"]
        self.assertEqual(
            len(
                {
                    alert_id(method, replace(w, run_id=r, source_id=s))
                    for method in [ML, METHOD]
                    for r in options
                    for s in options
                }
            ),
            72,
        )

    def test_error_exit_no_partial_output_then_recover(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output"
            cmd = [sys.executable, "-B", "-S", str(ROOT / "run.py"), "scan", "--out", str(path)]
            res = run(
                cmd + ["--data", str(EXAMPLES / "invalid")], capture_output=True, text=True, check=False
            )
            self.assertEqual(res.returncode, 2)
            self.assertIn("duplicate event ID", res.stderr)
            self.assertNotIn("Traceback", res.stderr)
            self.assertFalse(path.exists())
            run(cmd, check=True, capture_output=True)
            self.assertTrue((path / "summary.json").exists())

    def test_different_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "keep"
            p.write_text("preserve")
            res = run(
                [sys.executable, "-B", "-S", str(ROOT / "run.py"), "demo", "--out", tmp],
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 2)
            self.assertEqual(p.read_text(), "preserve")

    def test_m4_comparison_retained_alongside_m5(self):
        rows = json.loads((ROOT / "evidence" / "followup.json").read_text())["m4_test"]["detectors"]
        for name, fp, tp in [
            ("m4_logistic_regression", 83, 382),
            ("m5_logistic_regression", 66, 376),
            ("m5_failed_login_count", 58, 199),
            ("m5_union", 117, 376),
        ]:
            self.assertEqual((rows[name]["fp"], rows[name]["tp"]), (fp, tp))

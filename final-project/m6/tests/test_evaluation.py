"""M6 additions. Use known synthetic observations and tiny counterexamples."""

import csv
from collections import Counter
from dataclasses import replace
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from common import (
    EVIDENCE,
    M5,
    ML,
    OLD,
    build_windows,
    check_files,
    gen,
    map_t1110,
    probability,
    read_json,
    vector9,
)
from experiment import validate_lock
from fit import choose, deployment
from replicate import EXTRA
from samples import ARMS, PARTS, SEEDS, SIZES, profile, sample, split_plan, stream_seed, training_pairs
from signals import FEATURES, vector
from stats import attribution, paired, reliability, summary
from verify import check_metrics, recount
from workflow import EXAMPLES, LIMITS, MODEL, assemble, read_input


class PartitionTests(TestCase):
    def test_whole_run_schedule(self):
        for arm in ARMS:
            self.assertEqual(Counter(p for p, _ in split_plan(arm)), SIZES)

    def test_mixes_preserve_suspicious_fraction(self):
        for arm in SEEDS:
            for part in PARTS:
                plan = [c for p, c in split_plan(arm) if p == part]
                self.assertEqual(5 * sum(c in gen.SUSPICIOUS for c in plan), 2 * len(plan))

    def test_retry_weights(self):
        for arm, expect in zip(ARMS, [800, 1600], strict=True):
            self.assertEqual(sum((p, c) == ("test", "retry") for p, c in split_plan(arm)), expect)

    def test_model_fit_refuses_test(self):
        with self.assertRaises(ValueError):
            next(training_pairs("standard", "test"))

    def test_no_challenge_training(self):
        for arm in ["interleaved", "sparse", "review"]:
            for part in ["train", "calibration"]:
                with self.assertRaises(ValueError):
                    next(sample(arm, part))

    def test_namespace_disjointness(self):
        streams = [stream_seed(a, p) for a in SEEDS for p in PARTS]
        seeds = streams + [v + 100 for v in streams] + list(SEEDS.values())
        for _, numbers in EXTRA.items():
            for s in numbers:
                seeds += [s, s + 1]
        self.assertEqual(len(seeds), len(set(seeds)))
        self.assertFalse(set(seeds) & {20270103, 20261222, 20270110, 20270111, 20270112})

    def test_mixture_restored_on_exception(self):
        original = gen.MIX.copy()
        with self.assertRaises(RuntimeError), profile(32):
            self.assertEqual(gen.MIX["retry"], 32)
            raise RuntimeError
        self.assertEqual(original, gen.MIX)

    def test_augmentation_preserves_ids_timing_and_margins(self):
        a = sample("standard", "train")
        b = sample("standard", "train", shuffle_retries=True)
        changed = 0
        for (x, refs), (y, other) in islice(zip(a, b, strict=True), 100):
            self.assertEqual(refs, other)
            self.assertEqual(
                [(e.event_id, e.timestamp, e.account_id) for e in x],
                [(e.event_id, e.timestamp, e.account_id) for e in y],
            )
            self.assertEqual(Counter(e.outcome for e in x), Counter(e.outcome for e in y))
            if x != y:
                self.assertIn("retry", {v[-1] for v in refs.values()})
                changed += 1
        self.assertGreater(changed, 0)

    def test_manifest_is_split_by_source(self):
        dev = validate_lock()
        for x in dev["manifest"].values():
            self.assertEqual(x["unique"]["source"], x["unique"]["run"])
            self.assertEqual(x["windows"], x["unique"]["run"] * 2)
            self.assertEqual(x["windows"], sum(x["cases"].values()))
        self.assertEqual(
            sum(x["cases"]["retry"] for name, x in dev["manifest"].items() if name.endswith("train")),
            dev["augmented_rows"],
        )


class SignalTests(TestCase):
    def setUp(self):
        self.w = next(w for w in read_input(EXAMPLES) if w.failure_count == 6 and len(w.events) == 6)

    def test_renaming_entities_has_no_effect(self):
        w = self.w
        other = [
            replace(e, event_id=f"z{i}", run_id="rr", source_id="ss", account_id="p" + e.account_id)
            for i, e in enumerate(w.events)
        ]
        self.assertEqual(vector(w), vector(build_windows(other)[0]))

    def test_m5_prefix(self):
        self.assertEqual(vector(self.w)[:9], vector9(self.w))
        self.assertEqual(len(vector(self.w)), 30)

    def test_ties_do_not_encode_order(self):
        w = self.w
        evs = [replace(e, timestamp=w.start) for e in w.events]
        evs[0] = replace(evs[0], outcome="success", failure_reason="")
        x = build_windows(evs)[0]
        y = build_windows([replace(e, event_id=f"z{10 - i}") for i, e in enumerate(evs)])[0]
        self.assertEqual(vector(x), vector(y))
        self.assertEqual(vector(y)[10:12], (0, 0))

    def test_same_account_followup(self):
        e = self.w.events[-1]
        w = replace(
            self.w,
            events=self.w.events[:-1]
            + (
                replace(e, outcome="success", failure_reason="", account_id=self.w.events[0].account_id),
            ),
        )
        self.assertEqual(vector(w)[11], 1)
        self.assertEqual(
            vector(replace(w, events=w.events[:-1] + (replace(w.events[-1], account_id="other"),)))[11],
            0,
        )

    def test_distinguish_service_reason(self):
        w = self.w
        a = replace(w, events=(replace(w.events[0], failure_reason="service_error"), *w.events[1:]))
        self.assertEqual(vector(a)[FEATURES.index("other_reason_count")], 1)
        self.assertEqual(map_t1110(a)["status"], "insufficient_evidence")

    def test_quiet_window(self):
        w = replace(self.w, events=(replace(self.w.events[0], outcome="success", failure_reason=""),))
        self.assertEqual(vector(w)[0], 0)
        self.assertEqual(vector(w)[FEATURES.index("invalid_share")], 0)
        self.assertFalse(assemble([w])["cases"])

    def test_mapper_receives_only_window(self):
        a = assemble([self.w])
        self.assertEqual(a["cases"][0]["mapping"], map_t1110(self.w))
        self.assertNotIn("score", map_t1110(self.w))

    def test_m5_frozen_model_retained(self):
        self.assertEqual(OLD[ML], 0.28734624)
        self.assertEqual(LIMITS[ML], 0.11258893)
        self.assertNotEqual(probability(M5, vector9(self.w)), probability(MODEL, vector(self.w)))

    def test_export_and_lock(self):
        self.assertEqual(deployment(validate_lock()), MODEL)
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "data").write_text("bad", encoding="utf-8")
            with self.assertRaises(ValueError):
                check_files(d, {"data": "wrong"})

    def test_reference_is_absent_at_inference(self):
        for k in FEATURES:
            self.assertFalse(
                k
                in [
                    "source_id",
                    "event_id",
                    "scenario_run_id",
                    "account_id",
                    "case",
                    "detection_label",
                    "sufficiency",
                    "reference_technique",
                ]
            )


class CalibrationTests(TestCase):
    def test_inclusive_ties_do_not_split(self):
        g = {"x": [(0.8, "suspicious", "x"), (0.7, "benign", "retry"), (0.7, "benign", "retry")]}
        self.assertEqual(choose(g, 50, 100), 0.8)

    def test_only_no_alert_solution(self):
        self.assertGreater(choose({"one": [(1, "benign", "retry"), (0, "suspicious", "x")]}), 1)

    def test_cap_met_exactly(self):
        g = {"x": [(1, "suspicious", "x"), (0.9, "benign", "retry")] + [(0.2, "benign", "retry")] * 19}
        self.assertEqual(choose(g, 5, 5), 0.9)

    def test_empty_class_rejected(self):
        with self.assertRaises(ValueError):
            choose({"x": [(1, "benign", "retry")]})

    def test_retry_cap_distinct_from_all_benign(self):
        g = {"x": [(0.9, "suspicious", "x"), (0.8, "benign", "retry")] + [(0.2, "benign", "other")] * 99}
        self.assertEqual(choose(g, 4, 100), 0.8)
        self.assertEqual(choose(g, 4, 15), 0.9)

    def test_constraints_apply_to_each_arm(self):
        g = {
            "one": [(0.8, "suspicious", "x"), (0.6, "benign", "retry")],
            "two": [(0.9, "suspicious", "x"), (0.85, "benign", "retry")],
        }
        self.assertEqual(choose(g), 0.9)

    def test_calibration_evidence(self):
        d = validate_lock()
        for k in d["limits"]:
            for arm in ARMS:
                r = d["calibration"][k + "_middle"][arm]
                self.assertLessEqual(r["fpr"], 0.04)
                self.assertLessEqual(r["retry_fp"] / r["retry_n"], 0.175)
                self.assertEqual(r["cutoff"], d["limits"][k])
        self.assertEqual(max(d["eligible"], key=d["eligible"].get), d["selected"])
        self.assertLessEqual(d["perturbed_calibration"]["double_middle"]["fpr"], 0.045)


class MetricTests(TestCase):
    def test_undefined_is_empty(self):
        a = summary([dict(truth=0, m6=0, case="routine")], "m6")
        self.assertIsNone(a["recall"])
        self.assertIsNone(a["precision"])
        self.assertIsNone(a["retry_fpr"])

    def test_calibration_bins_include_one(self):
        self.assertEqual(reliability([dict(truth=1, s=1), dict(truth=0, s=0)], "s")["brier"], 0)
        self.assertEqual(reliability([dict(truth=1, s=1)], "s")["bins"][0]["lower"], 0.9)

    def test_incomplete_pair_rejected(self):
        with self.assertRaises(ValueError):
            paired([{"run": "r"}])

    def test_paired_estimator_uses_runs(self):
        rows = []
        for run, case in enumerate(["retry", "retry", "repeated", "repeated"]):
            for group in ["background", case]:
                rows.append(
                    dict(run=run, case=group, truth=int(group == "repeated"), m5=int(run == 0), m6=0)
                )
        p = paired(rows)
        self.assertAlmostEqual(p["fpr"]["delta"]["se"], 100 * 2 / 6)
        self.assertAlmostEqual(p["retry"]["delta"]["pct"], -50)
        self.assertEqual(p["recall"]["delta"]["pct"], 0)

    def test_benign_proposal_is_not_labeled_agreement(self):
        x = attribution(
            [dict(m6=1, truth=0, reference="", technique="T1110", suff="not_applicable", reason="r")],
            "m6",
        )
        self.assertEqual(x["proposals_benign"], 1)
        self.assertIsNone(x["agreement"])

    def test_metric_audit_rejects_edited_count(self):
        row = recount([{"truth": "1", "m6": "1", "case": "repeat"}], "m6")
        with self.assertRaises(ValueError):
            check_metrics(dict(row, tp=8), row)

    def test_replicates_individually_reconcile(self):
        with (EVIDENCE / "replication.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 16)
        for r in rows:
            self.assertEqual(int(r["fp"]) + int(r["tn"]), 8000)
            self.assertEqual(int(r["tp"]) + int(r["fn"]), 2000)
            self.assertEqual(int(r["fp"]) / 8000, float(r["fpr"]))

    def test_historical_reason_totals(self):
        h = read_json(EVIDENCE / "measures" / "historical.json")
        self.assertEqual(sum(h["false_positives"].values()), 509)
        self.assertEqual(sum(v["fp"] for v in h["retry"].values()), 400)

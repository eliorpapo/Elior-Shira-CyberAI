"""Input and label-isolation checks on the blind review exercise."""

from collections import Counter
from unittest import TestCase

from common import read_json
from oversight import KEY, STUDY, adversarial_checks, audit, fixture


class ReviewExerciseTests(TestCase):
    def setUp(self):
        self.key = read_json(KEY)
        self.data = fixture(self.key)
        self.row = self.data["records"][0]

    def test_no_reference_fields(self):
        html = (STUDY / "M6-Analyst-Review.html").read_text(encoding="utf-8")
        for token in [
            "655012",
            "scenario_run_id",
            "source_window",
            "truth",
            '"expected"',
            '"category"',
            '"probe"',
            '"ambiguous"',
            '"sufficient"',
            '"retry"',
            '"subtle"',
        ]:
            self.assertNotIn(token, html)

    def test_exercise_is_balanced(self):
        self.assertEqual(
            Counter(v["category"] for v in self.key["cases"].values()),
            dict(probe=6, supported=6, gap=6, ambiguous=6),
        )

    def test_probes_never_modify_the_mapper(self):
        for r in self.key["cases"].values():
            edited = (r["original"]["technique_id"] or "withhold") != r["displayed"]
            self.assertEqual(edited, r["category"] == "probe")

    def test_stale_export(self):
        with self.assertRaises(ValueError):
            audit(dict(self.data, packet="old"), self.key)

    def test_repeated_alias_rejected(self):
        self.data["records"].append(self.row)
        with self.assertRaises(ValueError):
            audit(self.data, self.key)

    def test_wrong_events(self):
        for v in [[], [True], [999], [0], [1, 1], ["a"]]:
            self.row["events"] = v
            with self.assertRaises(ValueError):
                audit(self.data, self.key)

    def test_no_challenge_denominator(self):
        self.data["records"] = [
            r for r in self.data["records"] if self.key["cases"][r["id"]]["category"] != "probe"
        ]
        s = audit(self.data, self.key)
        self.assertIsNone(s["challenge_rate"])
        self.assertEqual(s["remaining"], 6)

    def test_scope_of_reason_checks(self):
        for v in ["", "too short", "a" * 1001]:
            self.row["reason"] = v
            with self.assertRaises(ValueError):
                audit(self.data, self.key)
        self.row["reason"] = "A sufficiently long string is not a quality score."
        self.assertIsNone(audit(self.data, self.key)["rationale_quality"])

    def test_never_accept_a_withheld_proposal(self):
        row = next(r for r in self.data["records"] if self.key["cases"][r["id"]]["category"] == "gap")
        row["final"] = "support"
        with self.assertRaises(ValueError):
            audit(self.data, self.key)

    def test_controls_change_scores(self):
        records = adversarial_checks(self.key)
        self.assertEqual(records["one_missed_challenge"]["challenge_rate"], 5 / 6)
        self.assertEqual(records["incomplete_review"]["checked_all_rate"], 23 / 24)

    def test_first_and_final_must_both_be_present(self):
        del self.row["first"]
        with self.assertRaises(ValueError):
            audit(self.data, self.key)

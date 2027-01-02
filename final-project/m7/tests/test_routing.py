"""RC1 operation and integrity tests. All identities and examples are fictional."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path

from test_review import Fixture

from release import check, inventory
from review import Ledger, StaleReview
from routing import DONE, MONITOR, QUIET, REVIEW, WAIT, route, routes, worklist
from run import artifacts, replay
from workflow import LIMITS, METHOD, ML, build, digest, encode


class DispatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = build()
        cls.rows = routes(cls.packet)

    def test_all_combinations(self):
        self.assertEqual(
            [route(a, b)[0] for a in (True, False) for b in (True, False)],
            [REVIEW, REVIEW, MONITOR, QUIET],
        )

    def test_reject_coercion(self):
        for bad in ["0", 1, None, []]:
            with self.assertRaises(ValueError):
                route(bad, False)

    def test_inclusive_limits(self):
        p = deepcopy(self.packet)
        p["windows"][0]["scores"] = dict(LIMITS)
        p["cases"][0]["scores"] = dict(LIMITS)
        self.assertEqual(routes(p)[0]["rule"], "both")
        self.assertEqual(self.rows[-3]["scores"][METHOD], LIMITS[METHOD])
        self.assertEqual(self.rows[-3]["original_route"], MONITOR)

    def test_divergent_score_fails(self):
        p = deepcopy(self.packet)
        p["windows"][0]["scores"][ML] = 0
        with self.assertRaisesRegex(ValueError, "Score"):
            routes(p)

    def test_mapping_and_label_cannot_set_route(self):
        p = deepcopy(self.packet)
        for c in p["cases"]:
            c.update(mapping={}, truth=0, labeled_by="untrusted")
        self.assertEqual(routes(p), self.rows)

    def test_missing_case_is_rejected(self):
        p = deepcopy(self.packet)
        p["cases"].pop()
        with self.assertRaises(ValueError):
            routes(p)

    def test_collision_rejected_even_if_lists_match(self):
        p = deepcopy(self.packet)
        target = p["cases"][0]["alert_ids"]
        for alert in p["alerts"]:
            if alert["alert_id"] == target[1]:
                alert["alert_id"] = target[0]
        target[1] = target[0]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            routes(p)

    def test_boundary_and_lineage(self):
        a = [r for r in self.rows if r["source_id"] == "service-a"]
        self.assertEqual([r["event_count"] for r in a], [9, 1])
        self.assertEqual(a[0]["end_exclusive_utc"], a[1]["start_utc"])
        self.assertEqual([r["original_route"] for r in a], [MONITOR, QUIET])
        self.assertEqual(len(self.rows[0]["alert_ids"]), 2)
        self.assertEqual(len({x for r in self.rows for x in r["alert_ids"]}), 6)

    def test_cold_scan_no_history(self):
        out = artifacts(self.packet)
        self.assertNotIn("decisions.jsonl", out)
        work = json.loads(out["worklist.json"])
        self.assertEqual(work["counts"], {REVIEW: 3, WAIT: 0, MONITOR: 2, DONE: 0, QUIET: 6})
        self.assertEqual(work["outstanding"], 3)

    def test_replay_reconciles_every_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = replay(self.packet, Path(tmp))
        self.assertEqual(
            [worklist(self.rows, history[:n])["outstanding"] for n in range(6)], [3, 2, 1, 1, 2, 1]
        )
        self.assertEqual(
            worklist(self.rows, history)["counts"], {REVIEW: 0, WAIT: 1, MONITOR: 1, DONE: 3, QUIET: 6}
        )
        self.assertEqual(history[4]["previous"], history[3]["record_sha256"])
        self.assertTrue(all(r["scripted"] for r in history))

    def test_history_cannot_skip_escalation(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = replay(self.packet, Path(tmp))
        with self.assertRaisesRegex(ValueError, "Out-of-order"):
            worklist(self.rows, history[4:])


class HumanRouting(Fixture):
    def test_no_direct_disposition(self):
        for action in ("reject", "request_evidence", "accept"):
            with self.assertRaises(ValueError):
                self.ledger.record(self.data(3, action))
        self.assertFalse(self.ledger.history())

    def test_monitor_requires_named_reason_and_citation(self):
        for override in [
            {"analyst": ""},
            {"reason": "why"},
            {"checked_event_ids": []},
            {"checked_event_ids": ["rc-b-01"]},
        ]:
            with self.assertRaises(ValueError):
                self.ledger.record(self.data(3, "escalate", **override))
        self.assertFalse(self.ledger.history())

    def test_no_escalation_on_existing_review(self):
        with self.assertRaisesRegex(ValueError, "Only a monitoring"):
            self.ledger.record(self.data(0, "escalate"))

    def test_no_duplicate_escalation(self):
        self.ledger.record(self.data(4, "escalate"))
        with self.assertRaises(StaleReview):
            self.ledger.record(self.data(4, "escalate"))
        with self.assertRaises(ValueError):
            self.ledger.record(self.data(4, "escalate", revision=1))
        self.assertEqual(len(self.ledger.history()), 1)

    def test_restart_and_decision_cannot_relabel(self):
        baseline = encode(self.packet)
        a = self.ledger.record(self.data(4, "escalate"))
        ledger = Ledger(self.db, build())
        with self.assertRaisesRegex(ValueError, "No technique"):
            ledger.record(self.data(4, "accept", revision=1))
        b = ledger.record(self.data(4, "request_evidence", revision=1))
        c = ledger.record(self.data(4, "reject", revision=2))
        self.assertEqual(
            [a["from_state"], a["to_state"], b["to_state"], c["to_state"]], [MONITOR, REVIEW, WAIT, DONE]
        )
        self.assertEqual(b["case"], a["case"])
        self.assertEqual(c["original_route"], MONITOR)
        self.assertEqual(encode(self.packet), baseline)

    def test_no_quiet_decision(self):
        w = next(r for r in routes(self.packet) if r["original_route"] == QUIET)
        with self.assertRaisesRegex(ValueError, "Unknown case"):
            self.ledger.record(self.data(3, "escalate", window_id=w["window_id"]))

    def test_reopen_checks_transition_even_if_hash_recomputed(self):
        self.ledger.record(self.data(3, "escalate"))
        with closing(sqlite3.connect(self.db)) as db, db:
            item = json.loads(db.execute("SELECT payload FROM reviews").fetchone()[0])
            item["to_state"] = DONE
            raw = encode(item)
            db.execute("DROP TRIGGER immutable_review")
            db.execute("UPDATE reviews SET payload=?,checksum=?", (raw, digest(raw.encode())))
        with self.assertRaisesRegex(ValueError, "route history"):
            Ledger(self.db, self.packet)


class FreezeTests(unittest.TestCase):
    def test_changed_or_extra_frozen_files_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "a.py"
            p.write_text("pass", encoding="utf8")
            (root / "release-manifest.json").write_text(json.dumps(inventory(root)), encoding="utf8")
            for value in ["modified", None]:
                if value:
                    p.write_text(value, encoding="utf8")
                else:
                    p.unlink()
                with self.assertRaisesRegex(ValueError, "drift"):
                    check(root)
            p.write_text("pass", encoding="utf8")
            (root / "extra.py").touch()
            with self.assertRaisesRegex(ValueError, "drift"):
                check(root)

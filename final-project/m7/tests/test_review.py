"""Exercise the human decision boundary, including two concurrent reviewers."""

import json
import sqlite3
import tempfile
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

from dashboard import LocalServer
from review import Ledger, StaleReview, summary
from workflow import build, encode


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.sqlite"
        self.packet = build()
        self.ledger = Ledger(self.db, self.packet)

    def data(self, index=1, action="accept", **values):
        c = self.packet["cases"][index]
        return {
            "batch_id": self.ledger.batch,
            "window_id": c["window_id"],
            "revision": 0,
            "decision": action,
            "analyst": "Test reviewer",
            "reason": "I inspected the records cited in this window.",
            "checked_event_ids": c["mapping"]["evidence_event_ids"],
            **values,
        }


class ReviewTests(Fixture):
    def test_review_is_persistent_even_after_rebuilding(self):
        r = self.ledger.record(self.data())
        self.assertTrue(r["decided_at_utc"].endswith("Z"))
        self.assertFalse(r["scripted"])
        self.assertEqual(Ledger(self.db, build()).history(), [r])

    def test_revision_keeps_recommendation_and_original_reason(self):
        old = encode(self.packet)
        first = self.ledger.record(self.data())
        second = self.ledger.record(
            self.data(action="reject", revision=1, reason="Contradictory context needs follow-up.")
        )
        self.assertEqual(second["previous"], first["record_sha256"])
        self.assertEqual(first["case"]["mapping"], second["case"]["mapping"])
        self.assertEqual(self.ledger.history(), [first, second])
        self.assertEqual(encode(self.packet), old)
        self.assertEqual(summary(self.ledger.history())["challenged"], 1)

    def test_open_evidence_request_tracks_both_alerts(self):
        r = self.ledger.record(self.data(0, "request_evidence"))
        self.assertEqual(len(r["alert_ids"]), 2)
        self.assertEqual(summary([r])["pending_evidence"], 1)
        self.assertIsNone(r["case"]["mapping"]["technique_id"])

    def test_cannot_accept_an_abstention(self):
        with self.assertRaisesRegex(ValueError, "No technique"):
            self.ledger.record(self.data(0))

    def test_reject_foreign_or_repeated_event_ids(self):
        ids = self.data()["checked_event_ids"]
        for bad in ([], [ids[0], ids[0]], ids + ["absent"], "text", None):
            with self.assertRaises(ValueError):
                self.ledger.record(self.data(checked_event_ids=bad))
        self.assertFalse(self.ledger.history())

    def test_requires_a_cited_event_even_for_a_challenge(self):
        c = self.packet["cases"][0]
        with self.assertRaisesRegex(ValueError, "at least one cited"):
            self.ledger.record(self.data(0, "reject", checked_event_ids=[c["events"][0]["event_id"]]))

    def test_accept_requires_all_citations(self):
        with self.assertRaisesRegex(ValueError, "all cited"):
            self.ledger.record(self.data(checked_event_ids=self.data()["checked_event_ids"][:1]))

    def test_blank_or_invalid_reason_reviewer_and_action(self):
        for k, values in [
            ("reason", ["  ", "ok", None, "x" * 1001]),
            ("analyst", [" ", True]),
            ("decision", ["auto_approve", True]),
            ("revision", [True, -1]),
        ]:
            for val in values:
                with self.assertRaises(ValueError):
                    self.ledger.record({**self.data(), k: val})
        self.assertFalse(self.ledger.history())

    def test_unknown_case_and_recommendation_override(self):
        for extra in [
            {"window_id": "missing"},
            {"technique_id": "T1110"},
            {"decided_at_utc": "user time"},
        ]:
            with self.assertRaises(ValueError):
                self.ledger.record(self.data(**extra))

    def test_stale_batch_and_stale_revision(self):
        self.ledger.record(self.data())
        for d in [self.data(), self.data(batch_id="old")]:
            with self.assertRaises(StaleReview):
                self.ledger.record(d)
        self.assertEqual(len(self.ledger.history()), 1)

    def test_separate_batches_cannot_reuse_history(self):
        self.ledger.record(self.data())
        p = build()
        p["summary"]["batch_id"] = "changed"
        self.assertEqual(Ledger(self.db, p).history(), [])

    def test_concurrent_writers_commit_one_revision(self):
        def attempt(_):
            try:
                self.ledger.record(self.data())
                return "saved"
            except StaleReview:
                return "stale"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt, [1, 2])), ["saved", "stale"])
        self.assertEqual(len(self.ledger.history()), 1)

    def test_database_rejects_edits_and_deletion(self):
        self.ledger.record(self.data())
        with closing(sqlite3.connect(self.db)) as conn:
            for statement in ["UPDATE reviews SET payload='edit'", "DELETE FROM reviews"]:
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(statement)

    def test_damaged_snapshot_is_detected_on_reopen(self):
        self.ledger.record(self.data())
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("DROP TRIGGER immutable_review")
            conn.execute("UPDATE reviews SET payload='damaged'")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            Ledger(self.db, self.packet)


class ServerTests(Fixture):
    def setUp(self):
        super().setUp()
        self.server = LocalServer(self.packet, self.ledger, 0)
        self.thread = Thread(target=lambda: self.server.serve_forever(poll_interval=0.02), daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(2)
        self.server.server_close()

    def request(self, body=None, path="/decision", headers=None):
        h = {
            "Origin": self.server.url,
            "X-Review-Token": self.server.token,
            "Content-Type": "application/json",
        }
        h.update(headers or {})
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=4)) as conn:
            conn.request("GET" if body is None else "POST", path, body, h)
            res = conn.getresponse()
            return res.status, res.read().decode()

    def test_api_rejects_skipped_escalation_and_allows_two_steps(self):
        for action, revision, status in [
            ("reject", 0, 400),
            ("escalate", 0, 201),
            ("escalate", 0, 409),
            ("escalate", 1, 400),
            ("request_evidence", 1, 201),
        ]:
            self.assertEqual(self.request(encode(self.data(4, action, revision=revision)))[0], status)
        self.assertEqual(
            [v["to_state"] for v in self.ledger.history()], ["review_required", "awaiting_evidence"]
        )

    def test_server_local_and_no_arbitrary_file_access(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.request(path="/reviews.sqlite")[0], 404)
        self.assertEqual(self.request(path="/", headers={"Host": "other"})[0], 403)
        status, page = self.request(path="/")
        self.assertEqual(status, 200)
        self.assertIn("Login review", page)
        self.assertNotIn("detection_label", page)

    def test_wrong_origin_and_token(self):
        for h in [{"Origin": "https://example.invalid"}, {"X-Review-Token": "unknown"}]:
            self.assertEqual(self.request(encode(self.data()), headers=h)[0], 403)
        self.assertFalse(self.ledger.history())

    def test_invalid_requests_are_not_saved(self):
        for body, status in [
            (b"xx", 400),
            (b"", 413),
            (b"[" * 5000, 400),
            (b"a" * 132000, 413),
            (b"{}", 400),
        ]:
            self.assertEqual(self.request(body)[0], status)
        self.assertEqual(self.request(b"{}", headers={"Content-Type": "text/plain"})[0], 415)
        self.assertFalse(self.ledger.history())

    def test_http_create_reload_and_stale_replay(self):
        body = encode(self.data()).encode()
        status, record = self.request(body)
        self.assertEqual(status, 201)
        self.assertEqual(self.request(body)[0], 409)
        self.assertIn(json.loads(record)["record_sha256"], self.request(path="/")[1])

    def test_no_false_acknowledgement_on_disk_error(self):
        with unittest.mock.patch.object(
            self.ledger, "record", side_effect=sqlite3.OperationalError("storage")
        ):
            self.assertEqual(self.request(encode(self.data()))[0], 500)
        self.assertFalse(self.ledger.history())

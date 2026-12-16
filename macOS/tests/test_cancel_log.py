import tempfile
import unittest
from pathlib import Path

from harness2.mesh import cancel_log as cl
from harness2.mesh import reply_state as rs


def ignore(attempt):
    pass


def refuse(attempt):
    raise OSError("unreachable")


class CancelLogTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "cancel.db"
        self.log = cl.CancelLog(self.path)
        self.log.begin("task", "a1")

    def end(self, attempt, state):
        self.log.record(rs.Report(attempt, "codex", state))

    def test_the_request_is_stored_before_the_attempt_is_told(self):
        seen = []

        def notify(attempt):
            seen.append((attempt, cl.CancelLog(self.path).stale(attempt)))

        self.assertEqual(self.log.request("a1", rs.BY_USER, notify), cl.NOTIFIED)
        self.assertEqual(seen, [("a1", True)])

    def test_a_failed_notice_keeps_the_request_and_stops_nothing(self):
        self.assertEqual(self.log.request("a1", rs.BY_USER, refuse), cl.NOT_NOTIFIED)
        self.assertTrue(self.log.stale("a1"))
        self.assertIsNone(self.log.state("a1"))

    def test_the_file_survives_a_restart_and_is_private(self):
        self.log.request("a1", rs.BY_USER, ignore)
        self.assertTrue(cl.CancelLog(self.path).stale("a1"))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_an_old_cancel_does_not_touch_the_successor(self):
        self.log.request("a1", rs.BY_USER, ignore)
        self.end("a1", rs.CANCELLED)
        self.log.begin("task", "a2")
        told = []
        self.log.request("a1", rs.BY_USER, told.append)
        self.end("a2", rs.SUCCEEDED)
        self.assertEqual(told, ["a1"])
        self.assertEqual(self.log.stops_asked("a2"), set())
        self.assertTrue(self.log.eligible("a2"))

    def test_a_late_result_of_a_cancelled_attempt_is_not_eligible(self):
        self.log.request("a1", rs.BY_USER, ignore)
        self.end("a1", rs.SUCCEEDED)
        self.assertEqual(self.log.state("a1"), rs.SUCCEEDED)
        self.assertTrue(self.log.stale("a1"))
        self.assertFalse(self.log.eligible("a1"))

    def test_a_taken_over_attempt_is_not_eligible(self):
        self.end("a1", rs.SUCCEEDED)
        self.assertTrue(self.log.eligible("a1"))
        self.log.begin("task", "a2")
        self.assertFalse(self.log.eligible("a1"))

    def test_only_success_is_eligible(self):
        self.assertFalse(self.log.eligible("a1"))
        self.end("a1", rs.FAILED)
        self.assertFalse(self.log.eligible("a1"))

    def test_no_redo_without_a_confirmed_ending(self):
        with self.assertRaises(cl.StillOpen):
            self.log.begin("task", "a2")
        self.end("a1", rs.UNKNOWN)
        with self.assertRaises(cl.StillOpen):
            self.log.begin("task", "a2")
        self.end("a1", rs.FAILED)
        self.log.begin("task", "a2")

    def test_contradicting_reports_stay_unknown(self):
        for state in (rs.SUCCEEDED, rs.SUCCEEDED, rs.UNKNOWN):
            self.end("a1", state)
        self.assertEqual(self.log.state("a1"), rs.SUCCEEDED)
        self.end("a1", rs.FAILED)
        self.end("a1", rs.SUCCEEDED)
        self.assertEqual(self.log.state("a1"), rs.UNKNOWN)
        self.assertFalse(self.log.eligible("a1"))

    def test_an_undelivered_deadline_never_becomes_a_timeout(self):
        self.log.request("a1", rs.BY_DEADLINE, refuse)
        self.assertEqual(rs.from_codex("interrupted", self.log.stops_asked("a1")), rs.CANCELLED)
        self.log.request("a1", rs.BY_DEADLINE, ignore)
        self.assertEqual(rs.from_codex("interrupted", self.log.stops_asked("a1")), rs.TIMED_OUT)
        self.log.request("a1", rs.BY_USER, refuse)
        self.assertEqual(rs.from_codex("interrupted", self.log.stops_asked("a1")), rs.CANCELLED)

    def test_rejects_unknown_attempts_reused_ids_and_blank_names(self):
        for call in (
            lambda: self.log.request("nope", rs.BY_USER, ignore),
            lambda: self.log.request("a1", "other", ignore),
            lambda: self.end("nope", rs.FAILED),
            lambda: self.log.state("nope"),
            lambda: self.log.stale("nope"),
            lambda: self.log.begin("other task", "a1"),
            lambda: self.log.begin(" ", "a9"),
            lambda: self.log.begin("t", ""),
        ):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()

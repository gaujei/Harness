import tempfile
import threading
import time
import unittest
from pathlib import Path

from harness2.mesh import lmstudio_queue as queue
from harness2.mesh import reply_state as rs


class CodexTest(unittest.TestCase):
    def test_native_states(self):
        self.assertEqual(rs.from_codex("completed"), rs.SUCCEEDED)
        self.assertEqual(rs.from_codex("failed"), rs.FAILED)
        self.assertEqual(rs.from_codex("interrupted"), rs.CANCELLED)

    def test_interrupted_by_our_deadline_is_a_timeout(self):
        self.assertEqual(rs.from_codex("interrupted", [rs.BY_DEADLINE]), rs.TIMED_OUT)
        self.assertEqual(rs.from_codex("interrupted", [rs.BY_USER]), rs.CANCELLED)

    def test_a_timeout_is_not_claimed_when_the_user_also_asked(self):
        both = [rs.BY_DEADLINE, rs.BY_USER]
        self.assertEqual(rs.from_codex("interrupted", both), rs.CANCELLED)
        self.assertEqual(rs.from_codex("interrupted", ["other"]), rs.CANCELLED)

    def test_asking_to_stop_does_not_change_a_finished_turn(self):
        for asked in ([rs.BY_USER], [rs.BY_DEADLINE]):
            self.assertEqual(rs.from_codex("completed", asked), rs.SUCCEEDED)
            self.assertEqual(rs.from_codex("failed", asked), rs.FAILED)

    def test_anything_else_is_unknown_even_after_a_stop_request(self):
        for status in (None, "", "inProgress", "Completed", 0, {}):
            self.assertEqual(rs.from_codex(status, [rs.BY_USER]), rs.UNKNOWN)


ANSWER = {"finish_reason": "stop", "message": {"content": "hi"}}
DONE = {"choices": [ANSWER], "error": None}


class QueueTest(unittest.TestCase):
    def test_sent_results(self):
        pairs = {
            queue.SUCCEEDED: rs.SUCCEEDED,
            queue.FAILED: rs.FAILED,
            queue.UNKNOWN: rs.UNKNOWN,
            "something new": rs.UNKNOWN,
        }
        for state, expected in pairs.items():
            self.assertEqual(rs.from_queue(queue.Result(state, body=DONE)), expected)

    def test_an_empty_tool_call_list_is_still_an_answer(self):
        message = {"content": "hi", "tool_calls": [], "function_call": None}
        body = {"choices": [{**ANSWER, "message": message}]}
        result = queue.Result(queue.SUCCEEDED, body=body)
        self.assertEqual(rs.from_queue(result), rs.SUCCEEDED)

    def test_a_2xx_without_a_complete_answer_is_unknown(self):
        for body in (
            None,
            "<html>",
            {},
            {"choices": []},
            {"choices": [None]},
            {"choices": [{}]},
            {"choices": [{"finish_reason": "length"}]},
            {"choices": [{"finish_reason": "tool_calls"}]},  # the tool has not run
            {"choices": [ANSWER, {**ANSWER, "finish_reason": None}]},
            {"choices": [{"finish_reason": "stop"}]},
            {"choices": [{**ANSWER, "message": {}}]},
            {"choices": [{**ANSWER, "message": {"content": None}}]},
            {"choices": [{**ANSWER, "message": {"content": " "}}]},
            {"choices": [{**ANSWER, "message": {"content": "hi", "tool_calls": [{}]}}]},
            *(
                {"choices": [{**ANSWER, "message": {"content": "hi", key: value}}]}
                for key, value in (
                    ("tool_calls", {}),
                    ("tool_calls", ""),
                    ("tool_calls", 0),
                    ("tool_calls", False),
                    ("function_call", {}),
                )
            ),
            {**DONE, "error": "boom"},
            {**DONE, "error": ""},
            {**DONE, "error": {}},
        ):
            result = queue.Result(queue.SUCCEEDED, body=body)
            self.assertEqual(rs.from_queue(result), rs.UNKNOWN, body)

    def test_not_sent_has_no_terminal_state(self):
        for reason in (queue.BUSY, queue.QUEUE_FULL_TIME, queue.CALLER_GONE):
            self.assertIsNone(rs.from_queue(queue.Result(queue.NOT_SENT, reason)))


class RealQueueTest(unittest.TestCase):
    """The mapping against results the queue itself produces, with no server."""

    def run_queue(self, reply, loaded="idle", closed=False, probe_fails=False):
        def probe():
            if probe_fails:
                raise OSError("no lms")
            entry = {"identifier": "m", "status": loaded, "queued": 0}
            return [entry] if loaded else []

        def send(model, request):
            if isinstance(reply, Exception):
                raise reply
            return reply

        with tempfile.TemporaryDirectory() as folder:
            subject = queue.LMStudioQueue(
                Path(folder) / "lock", probe, send, poll_seconds=0.01
            )
            if closed:
                subject.close()
            result = subject.submit("m", {}, wait_seconds=0.05)
            subject.close()
        return rs.from_queue(result)

    def test_sent(self):
        self.assertEqual(self.run_queue((200, DONE)), rs.SUCCEEDED)
        self.assertEqual(self.run_queue((200, "not json")), rs.UNKNOWN)
        self.assertEqual(self.run_queue((400, {})), rs.FAILED)
        self.assertEqual(self.run_queue((500, {})), rs.FAILED)
        self.assertEqual(self.run_queue(("not a status", {})), rs.UNKNOWN)
        self.assertEqual(self.run_queue(ConnectionResetError()), rs.UNKNOWN)

    def test_error_while_the_model_is_left_busy_is_unknown(self):
        sent = []

        def probe():
            status = "generating" if sent else "idle"
            return [{"identifier": "m", "status": status, "queued": 0}]

        def send(model, request):
            sent.append(model)
            return 500, {}

        with tempfile.TemporaryDirectory() as folder:
            subject = queue.LMStudioQueue(Path(folder) / "lock", probe, send)
            result = subject.submit("m", {}, wait_seconds=1)
            subject.close()
        self.assertEqual(rs.from_queue(result), rs.UNKNOWN)

    def test_never_sent(self):
        for options in (
            {"loaded": ""},
            {"loaded": "generating"},
            {"closed": True},
            {"probe_fails": True},
        ):
            self.assertIsNone(self.run_queue((200, {}), **options), options)

    def test_caller_gone_or_queued_too_long_has_no_terminal_state(self):
        def probe():
            return [{"identifier": "m", "status": "idle", "queued": 0}]

        def send(model, request):
            raise AssertionError("nothing should be sent")

        with tempfile.TemporaryDirectory() as folder:
            subject = queue.LMStudioQueue(Path(folder) / "lock", probe, send)
            for options in ({"wait_seconds": 0}, {"wait_seconds": 1, "gone": lambda: True}):
                self.assertIsNone(rs.from_queue(subject.submit("m", {}, **options)))
            subject.close()

    def test_no_reply_in_time_is_unknown_not_timed_out(self):
        release = threading.Event()

        def send(model, request):
            release.wait(5)
            return 200, {}

        def probe():
            return [{"identifier": "m", "status": "idle", "queued": 0}]

        with tempfile.TemporaryDirectory() as folder:
            subject = queue.LMStudioQueue(
                Path(folder) / "lock", probe, send, request_seconds=0.05
            )
            result = subject.submit("m", {}, wait_seconds=1)
            release.set()
            while subject.stuck:
                time.sleep(0.01)
            subject.close()
        self.assertEqual(rs.from_queue(result), rs.UNKNOWN)


class ReportTest(unittest.TestCase):
    def test_unreported_stays_unknown(self):
        report = rs.Report("turn-1", "codex", rs.SUCCEEDED)
        self.assertEqual(report.read_label, rs.UNKNOWN)
        self.assertEqual(report.model_label, rs.UNCONFIRMED_MODEL)

    def test_only_what_the_other_side_sent_counts(self):
        report = rs.Report("t", "codex", rs.FAILED, reported_model="m", read_receipt="r1")
        self.assertEqual((report.model_label, report.read_label), ("m", "read"))

    def test_blank_or_non_text_values_prove_nothing(self):
        for value in ("", " ", "\n", None, True, 1, ["r1"]):
            report = rs.Report(
                "t", "codex", rs.SUCCEEDED, reported_model=value, read_receipt=value
            )
            self.assertEqual(
                (report.model_label, report.read_label),
                (rs.UNCONFIRMED_MODEL, rs.UNKNOWN),
                value,
            )
        for attempt, backend in ((" ", "codex"), ("t", 1)):
            with self.assertRaises(ValueError):
                rs.Report(attempt, backend, rs.SUCCEEDED)

    def test_rejects_what_is_not_a_report(self):
        for attempt, backend, state in (
            ("", "codex", rs.SUCCEEDED),
            ("t", "", rs.SUCCEEDED),
            ("t", "codex", "accepted"),
            ("t", "codex", queue.NOT_SENT),
        ):
            with self.assertRaises(ValueError):
                rs.Report(attempt, backend, state)


if __name__ == "__main__":
    unittest.main()

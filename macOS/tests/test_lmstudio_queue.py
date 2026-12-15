"""R07 expected cases, against a stand-in server: no port, model or LM Studio."""

import http.client
import io
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import urllib.response
from pathlib import Path

import pytest

from harness2.mesh import lmstudio_queue as q


def entry(name, status="idle", queued=0):
    return {"identifier": name, "status": status, "queued": queued}


class Server:
    def __init__(self, *loaded, reply=(200, "ok")):
        self.loaded = list(loaded)
        self.reply = reply
        self.sent = []
        self.probes = 0

    def probe(self):
        self.probes += 1
        return list(self.loaded)

    def send(self, model, request):
        self.sent.append((model, request))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class Clock:
    now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def make(tmp_path, server, clock=None):
    clock = clock or Clock()
    return q.LMStudioQueue(
        tmp_path / "lock", server.probe, server.send, clock=clock, sleep=clock.sleep
    )


@pytest.mark.parametrize(
    "loaded", [[entry("other", "generating")], [entry("other")], []], ids=["busy", "idle", "none"]
)
def test_unloaded_target_is_never_sent(tmp_path, loaded):
    server = Server(*loaded)
    result = make(tmp_path, server).submit("target", {}, wait_seconds=10)
    assert (result.state, result.reason, server.sent) == (q.NOT_SENT, q.NOT_LOADED, [])


@pytest.mark.parametrize(
    "loaded",
    [
        [entry("target", "generating")],
        [entry("target", queued=1)],
        [entry("target"), entry("other", "processingPrompt")],
        [entry("target", "somethingNew")],
        [{"identifier": "target"}],
        [entry("target", queued=False)],
        [entry("target", "generating"), entry("target")],
        [entry("target"), entry("target", "generating")],
    ],
)
def test_anything_not_idle_waits_until_the_deadline(tmp_path, loaded):
    server, clock = Server(*loaded), Clock()
    result = make(tmp_path, server, clock).submit("target", {}, wait_seconds=10)
    assert (result.state, result.reason, server.sent) == (q.NOT_SENT, q.BUSY, [])
    assert clock.now == 10


def test_unreadable_state_sends_nothing(tmp_path):
    server = Server()
    server.probe = lambda: (_ for _ in ()).throw(OSError("no lms"))
    result = make(tmp_path, server).submit("target", {}, wait_seconds=4)
    assert (result.state, result.reason, server.sent) == (q.NOT_SENT, q.NO_STATE, [])


def test_sends_once_when_the_model_becomes_idle(tmp_path):
    server, clock = Server(entry("target", "generating")), Clock()

    def sleep(seconds):
        clock.sleep(seconds)
        server.loaded = [entry("target")]

    queue = q.LMStudioQueue(tmp_path / "lock", server.probe, server.send, clock=clock, sleep=sleep)
    result = queue.submit("target", {"n": 1}, wait_seconds=10)
    assert (result.state, result.body, server.sent) == (q.SUCCEEDED, "ok", [("target", {"n": 1})])


@pytest.mark.parametrize("status", [400, 500])
def test_http_error_checks_state_once_and_never_resends(tmp_path, status):
    server = Server(entry("target"), reply=(status, "boom"))
    result = make(tmp_path, server).submit("target", {}, wait_seconds=10)
    assert (result.state, result.status, len(server.sent), server.probes) == (q.FAILED, status, 1, 2)


@pytest.mark.parametrize(
    "after", [[entry("target", "generating")], [entry("other")], []], ids=["busy", "swapped", "gone"]
)
def test_http_error_with_doubtful_state_is_unknown(tmp_path, after):
    server = Server(entry("target"))

    def send(model, request):
        server.sent.append(model)
        server.loaded = after
        return 500, None

    server.send = send
    result = make(tmp_path, server).submit("target", {}, wait_seconds=10)
    assert (result.state, len(server.sent)) == (q.UNKNOWN, 1)


def test_success_while_the_loaded_models_changed_is_unknown(tmp_path):
    server = Server(entry("target"))

    def send(model, request):
        server.loaded = [entry("target"), entry("intruder")]
        return 200, "text"

    server.send = send
    result = make(tmp_path, server).submit("target", {}, wait_seconds=10)
    assert (result.state, result.body) == (q.UNKNOWN, "text")


@pytest.mark.parametrize("failure", [TimeoutError(), ConnectionResetError()])
def test_timeout_after_sending_is_unknown_not_unsent(tmp_path, failure):
    server = Server(entry("target"), reply=failure)
    result = make(tmp_path, server).submit("target", {}, wait_seconds=10)
    assert (result.state, len(server.sent)) == (q.UNKNOWN, 1)


def test_two_callers_never_overlap(tmp_path):
    server = Server(entry("target"))
    active, peak = [], []

    def send(model, request):
        active.append(request)
        peak.append(len(active))
        time.sleep(0.02)
        active.remove(request)
        return 200, request

    queue = q.LMStudioQueue(tmp_path / "lock", server.probe, send, poll_seconds=0.001)
    results = []
    threads = [
        threading.Thread(target=lambda n=n: results.append(queue.submit("target", n, wait_seconds=5)))
        for n in range(6)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert max(peak) == 1
    assert sorted(r.body for r in results) == list(range(6))


def test_second_queue_on_the_same_lock_is_refused(tmp_path):
    first = make(tmp_path, Server())
    with pytest.raises(q.AlreadyRunning):
        make(tmp_path, Server())
    first.close()
    make(tmp_path, Server()).close()


def test_lms_probe_reads_the_command_output(tmp_path):
    fake = tmp_path / "lms"
    fake.write_text(
        f"#!{sys.executable}\nimport json, sys\n"
        "assert sys.argv[1:] == ['ps', '--json']\n"
        "print(json.dumps([{'identifier': 'm', 'status': 'idle', 'queued': 0}]))\n"
    )
    fake.chmod(0o700)
    assert q.lms_probe(fake)() == [entry("m")]


def test_a_state_check_that_outlasts_the_deadline_sends_nothing(tmp_path):
    server, clock = Server(entry("target")), Clock()

    def probe():
        clock.sleep(10)
        return [entry("target")]

    server.probe = probe
    result = make(tmp_path, server, clock).submit("target", {}, wait_seconds=1)
    assert (result.state, server.sent) == (q.NOT_SENT, [])


def held(tmp_path, **options):
    """A queue whose send blocks until `release` is set."""
    server, started, release = Server(entry("target")), threading.Event(), threading.Event()

    def send(model, request):
        server.sent.append(request)
        started.set()
        release.wait(5)
        return 200, request

    queue = q.LMStudioQueue(
        tmp_path / "lock", server.probe, send, poll_seconds=0.001, **options
    )
    return server, queue, started, release


def test_a_send_that_does_not_return_is_unknown_and_blocks_further_sends(tmp_path):
    server, queue, _, release = held(tmp_path, request_seconds=0.02)
    server.probes = 0
    first = queue.submit("target", 1, wait_seconds=5)
    assert first.state == q.UNKNOWN and "a model is busy" not in first.reason
    assert server.probes == 2  # one before sending, one after the timeout
    assert "all loaded models idle" in first.reason
    second = queue.submit("target", 2, wait_seconds=0.05)
    assert (second.state, second.reason, server.sent) == (q.NOT_SENT, q.STILL_OPEN, [1])
    with pytest.raises(RuntimeError):
        queue.close()
    with pytest.raises(q.AlreadyRunning):
        make(tmp_path, server)
    release.set()
    queue._open.join(5)
    assert queue.submit("target", 3, wait_seconds=5).state == q.SUCCEEDED
    queue.close()


def test_close_waits_for_the_send_in_progress(tmp_path):
    server, queue, started, release = held(tmp_path)
    worker = threading.Thread(target=lambda: queue.submit("target", 1, wait_seconds=5))
    worker.start()
    started.wait(5)
    closer = threading.Thread(target=queue.close)
    closer.start()
    closer.join(0.05)
    assert closer.is_alive()
    with pytest.raises(q.AlreadyRunning):
        make(tmp_path, server)
    release.set()
    closer.join(5)
    worker.join(5)
    assert queue.submit("target", 2, wait_seconds=1).reason == q.CLOSED
    assert server.sent == [1]


@pytest.mark.parametrize("reply", [("500", None), (True, None), (None, None), None, (200,)])
def test_a_reply_without_an_integer_status_is_unknown(tmp_path, reply):
    server = Server(entry("target"), reply=reply)
    result = make(tmp_path, server).submit("target", {}, wait_seconds=10)
    assert (result.state, len(server.sent)) == (q.UNKNOWN, 1)


def test_ending_the_process_frees_the_lock_held_by_a_stuck_send(tmp_path):
    script = f"""
import sys, threading
from harness2.mesh import lmstudio_queue as q
queue = q.LMStudioQueue(
    {str(tmp_path / "lock")!r},
    lambda: [{{"identifier": "m", "status": "idle", "queued": 0}}],
    lambda model, request: threading.Event().wait(),
    request_seconds=0.05,
)
result = queue.submit("m", 1, wait_seconds=5)
print(result.state, queue.stuck, flush=True)
"""
    done = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(q.__file__).parents[2],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert done.stdout.split() == [q.UNKNOWN, "True"], done.stderr
    make(tmp_path, Server()).close()


def test_a_state_check_that_never_returns_sends_nothing(tmp_path):
    server, release, calls = Server(entry("target")), threading.Event(), []

    def probe():
        calls.append(1)
        release.wait(5)
        return [entry("target")]

    queue = q.LMStudioQueue(
        tmp_path / "lock", probe, server.send, probe_seconds=0.02, poll_seconds=0.005
    )
    result = queue.submit("target", {}, wait_seconds=0.1)
    assert (result.state, result.reason, server.sent) == (q.NOT_SENT, q.NO_STATE, [])
    assert len(calls) == 1
    queue.close()
    release.set()


class FakeReply:
    def __init__(self, status, raw):
        self.status, self._raw = status, raw

    def read(self, limit=-1):
        return self._raw if limit < 0 else self._raw[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, outcome):
        self.outcome, self.posted = outcome, []

    def open(self, request, timeout=None):
        self.posted.append((request, timeout))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def test_http_send_posts_once_with_the_model_filled_in():
    opener = FakeOpener(FakeReply(200, b'{"ok": true}'))
    send = q.http_send(opener=opener, timeout=7)
    assert send("target", {"messages": [], "model": "ignored"}) == (200, {"ok": True})
    request, timeout = opener.posted[0]
    assert (request.full_url, request.get_method(), timeout) == (
        "http://127.0.0.1:1234/v1/chat/completions", "POST", 7
    )
    assert json.loads(request.data) == {"messages": [], "model": "target"}
    assert len(opener.posted) == 1


@pytest.mark.parametrize(
    "base",
    ["https://127.0.0.1:1234", "http://example.com", "http://192.168.1.5:1234",
     "http://user:pw@127.0.0.1:1234", "file:///etc/passwd", "http://127.0.0.1.evil.com"],
)
def test_http_send_refuses_anything_but_plain_http_to_loopback(base):
    with pytest.raises(ValueError):
        q.http_send(base)


@pytest.mark.parametrize("base", ["http://[::1]:1234", "http://127.0.0.1"])
def test_http_send_accepts_loopback_ip_literals(base):
    q.http_send(base, opener=FakeOpener(FakeReply(200, b"{}")))


def test_http_send_refuses_localhost_because_a_name_can_resolve_elsewhere():
    with pytest.raises(ValueError):
        q.http_send("http://localhost:1234")


def test_http_error_status_is_returned_not_raised():
    error = urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO(b"boom"))
    assert q.http_send(opener=FakeOpener(error))("m", {}) == (500, "boom")


@pytest.mark.parametrize("failure", [TimeoutError(), urllib.error.URLError("refused")])
def test_connection_failures_are_raised_for_the_queue_to_record(failure):
    with pytest.raises(type(failure)):
        q.http_send(opener=FakeOpener(failure))("m", {})


def test_oversized_reply_and_non_object_request_are_refused():
    big = FakeReply(200, b"x" * (q.MAX_REPLY_BYTES + 5))
    with pytest.raises(ValueError):
        q.http_send(opener=FakeOpener(big))("m", {})
    with pytest.raises(TypeError):
        q.http_send(opener=FakeOpener(big))("m", [1])


@pytest.fixture
def wire(monkeypatch):
    """Replace the socket layer under the real default opener; returns what it saw."""
    seen = []
    state = {"status": 200, "location": None}

    def http_open(self, request):
        seen.append((request.host, request.full_url))
        headers = {"Location": state["location"]} if state["location"] else {}
        message = http.client.HTTPMessage()
        for key, value in headers.items():
            message[key] = value
        reply = urllib.response.addinfourl(
            io.BytesIO(b'{"n": 1}'), message, request.full_url, state["status"]
        )
        reply.msg = "x"
        return reply

    monkeypatch.setattr(urllib.request.HTTPHandler, "http_open", http_open)
    return seen, state


def test_default_opener_ignores_the_proxy_environment(monkeypatch, wire):
    seen, _ = wire
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("http_proxy", "http://proxy.invalid:3128")
    assert q.http_send()("m", {}) == (200, {"n": 1})
    assert seen == [("127.0.0.1:1234", "http://127.0.0.1:1234/v1/chat/completions")]


def test_default_opener_does_not_follow_a_redirect(wire):
    seen, state = wire
    state.update(status=302, location="http://example.com/elsewhere")
    status, _ = q.http_send()("m", {})
    assert status == 302
    assert len(seen) == 1 and seen[0][0] == "127.0.0.1:1234"


def test_http_send_works_through_the_queue(tmp_path):
    server = Server(entry("target"))
    opener = FakeOpener(FakeReply(200, b'{"choices": []}'))
    queue = q.LMStudioQueue(tmp_path / "lock", server.probe, q.http_send(opener=opener))
    result = queue.submit("target", {"messages": []}, wait_seconds=5)
    assert (result.state, result.body) == (q.SUCCEEDED, {"choices": []})


@pytest.mark.parametrize(
    ("after", "note"),
    [
        ([entry("target", "generating")], "a model is busy"),
        ([entry("other")], "loaded models changed"),
    ],
)
def test_a_timed_out_send_records_what_the_server_shows(tmp_path, after, note):
    server, release = Server(entry("target")), threading.Event()

    def send(model, request):
        server.loaded = after
        release.wait(5)
        return 200, None

    queue = q.LMStudioQueue(tmp_path / "lock", server.probe, send, request_seconds=0.02)
    result = queue.submit("target", {}, wait_seconds=5)
    release.set()
    assert result.state == q.UNKNOWN and note in result.reason

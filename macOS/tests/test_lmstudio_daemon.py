"""R07 resident part: Unix socket in a temp dir, stand-in server, no port or model."""

import json
import os
import socket
import stat
import tempfile
import threading
import time
from pathlib import Path

import pytest

from harness2.mesh import lmstudio_daemon as d
from harness2.mesh import lmstudio_queue as q


def wait_until(cond, limit=10.0, step=0.01):
    end = time.monotonic() + limit
    while not cond():
        if time.monotonic() >= end:
            return False
        time.sleep(step)
    return True


def watch_submits(queue):
    """Record requests that enter and leave queue.submit."""
    entered, left = [], []
    real = queue.submit

    def submit(model, request, *args, **kwargs):
        entered.append(request)
        try:
            return real(model, request, *args, **kwargs)
        finally:
            left.append(request)

    queue.submit = submit
    return entered, left


def entry(name, status="idle", queued=0):
    return {"identifier": name, "status": status, "queued": queued}


class Server:
    def __init__(self, *loaded, reply=(200, {"ok": 1}), hold=None):
        self.loaded, self.reply, self.hold = list(loaded), reply, hold
        self.sent, self.active, self.max_active = [], 0, 0
        self.lock = threading.Lock()

    def probe(self):
        return list(self.loaded)

    def send(self, model, request):
        with self.lock:
            self.sent.append(request)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.hold:
                self.hold.wait(30)
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply
        finally:
            with self.lock:
                self.active -= 1


@pytest.fixture
def work():
    # Unix socket paths are short-limited, so not pytest's long tmp_path.
    root = Path(tempfile.mkdtemp(prefix="r7"))
    yield root
    for f in root.rglob("*"):
        if not f.is_dir():
            f.unlink()
    for sub in sorted(root.rglob("*"), reverse=True):
        sub.rmdir()
    root.rmdir()


@pytest.fixture
def boot(work):
    made = []

    def make(server, **kw):
        queue = q.LMStudioQueue(work / "lock", server.probe, server.send, poll_seconds=0.01)
        daemon = d.Daemon(queue, work / "s" / "sock", **kw)
        daemon.start()
        made.append((daemon, queue))
        return daemon, queue, work / "s" / "sock"

    yield make
    for daemon, queue in made:
        daemon.stop()
        try:
            queue.close()
        except RuntimeError:
            pass


def raw(path, data: bytes, read=True):
    c = socket.socket(socket.AF_UNIX)
    c.settimeout(5)
    c.connect(str(path))
    try:
        c.sendall(data)
    except (BrokenPipeError, ConnectionResetError):
        pass  # a daemon that refuses at once may close before we finish sending
    out = b""
    if read:
        while not out.endswith(b"\n"):
            chunk = c.recv(4096)
            if not chunk:
                break
            out += chunk
    c.close()
    return json.loads(out) if out else None


def test_sends_and_returns_result(boot):
    server = Server(entry("m"))
    _, _, path = boot(server)
    r = d.submit_via(path, "m", {"p": 1}, wait_seconds=5)
    assert (r.state, r.status, r.body) == (q.SUCCEEDED, 200, {"ok": 1})
    assert server.sent == [{"p": 1}]


def test_socket_is_private(boot):
    _, _, path = boot(Server(entry("m")))
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(path.parent).st_mode) == 0o700


def test_two_windows_at_once_never_overlap(boot):
    hold = threading.Event()
    server = Server(entry("m"), hold=hold)
    _, queue, path = boot(server)
    entered, _ = watch_submits(queue)
    out = []
    ts = [
        threading.Thread(
            target=lambda i=i: out.append(d.submit_via(path, "m", {"i": i}, wait_seconds=40))
        )
        for i in range(2)
    ]
    for t in ts:
        t.start()
    assert wait_until(lambda: len(entered) == 2 and len(server.sent) >= 1)
    time.sleep(0.1)  # grace: "blocked inside submit" is not observable
    assert len(server.sent) == 1  # the second waits
    hold.set()
    for t in ts:
        t.join(10)
    assert [r.state for r in out] == [q.SUCCEEDED] * 2
    assert server.max_active == 1


def test_unloaded_model_not_sent(boot):
    server = Server(entry("other"))
    _, _, path = boot(server)
    r = d.submit_via(path, "m", {}, wait_seconds=0.2)
    assert (r.state, server.sent) == (q.NOT_SENT, [])


def test_server_error_is_reported_not_resent(boot):
    server = Server(entry("m"), reply=(500, "boom"))
    _, _, path = boot(server)
    r = d.submit_via(path, "m", {}, wait_seconds=5)
    assert r.state in (q.FAILED, q.UNKNOWN) and len(server.sent) == 1


@pytest.mark.parametrize(
    "msg",
    [
        b"not json\n",
        b"[1]\n",
        b'{"request": 1, "wait_seconds": 1}\n',
        b'{"model": "", "request": 1, "wait_seconds": 1}\n',
        b'{"model": "m", "wait_seconds": 1}\n',
        b'{"model": "m", "request": 1, "wait_seconds": true}\n',
        b'{"model": "m", "request": 1, "wait_seconds": "5"}\n',
        b'{"model": "m", "request": 1, "wait_seconds": -1}\n',
        b'{"model": "m", "request": 1, "wait_seconds": 99999}\n',
    ],
)
def test_bad_requests_are_refused_without_sending(boot, msg):
    server = Server(entry("m"))
    _, _, path = boot(server)
    reply = raw(path, msg)
    assert reply["state"] == q.NOT_SENT and reply["reason"].startswith(d.BAD_REQUEST)
    assert server.sent == []


def test_silent_client_is_dropped(boot):
    server = Server(entry("m"))
    _, _, path = boot(server, read_seconds=0.2)
    c = socket.socket(socket.AF_UNIX)
    c.connect(str(path))
    c.settimeout(3)
    assert json.loads(c.recv(4096))["state"] == q.NOT_SENT
    c.close()


def test_caller_that_leaves_while_queued_is_not_sent(boot):
    hold = threading.Event()
    server = Server(entry("m"), hold=hold)
    _, queue, path = boot(server)
    entered, left = watch_submits(queue)
    first = threading.Thread(target=lambda: d.submit_via(path, "m", {"a": 1}, wait_seconds=40))
    first.start()
    assert wait_until(lambda: len(server.sent) == 1)
    c = socket.socket(socket.AF_UNIX)
    c.connect(str(path))
    c.sendall(b'{"model": "m", "request": {"b": 2}, "wait_seconds": 40}\n')
    assert wait_until(lambda: {"b": 2} in entered)
    c.close()  # leaves while queued behind the first
    hold.set()
    first.join(10)
    assert wait_until(lambda: {"b": 2} in left)  # daemon has decided about the second
    assert server.sent == [{"a": 1}]


def test_caller_that_sends_extra_bytes_is_refused(boot):
    server = Server(entry("m"))
    _, _, path = boot(server)
    reply = raw(path, b'{"model": "m", "request": 1, "wait_seconds": 1}\nextra\n')
    assert reply["state"] == q.NOT_SENT and server.sent == []


def test_leaving_caller_with_a_second_line_still_not_sent(boot):
    hold = threading.Event()
    server = Server(entry("m"), hold=hold)
    _, queue, path = boot(server)
    entered, left = watch_submits(queue)
    first = threading.Thread(target=lambda: d.submit_via(path, "m", {"a": 1}, wait_seconds=40))
    first.start()
    assert wait_until(lambda: len(server.sent) == 1)
    c = socket.socket(socket.AF_UNIX)
    c.connect(str(path))
    c.sendall(b'{"model": "m", "request": {"b": 2}, "wait_seconds": 40}\n')
    assert wait_until(lambda: {"b": 2} in entered)
    c.sendall(b"late bytes\n")  # arrives after the request was read
    time.sleep(0.1)  # grace: the daemon seeing late bytes is not observable
    c.close()
    hold.set()
    first.join(10)
    assert wait_until(lambda: {"b": 2} in left)  # daemon has decided about the second
    assert server.sent == [{"a": 1}]


def test_reply_to_a_caller_that_never_reads_times_out(boot, monkeypatch):
    monkeypatch.setattr(d, "SEND_SECONDS", 0.3)
    big = "x" * (8 * 1024 * 1024)
    server = Server(entry("m"), reply=(200, big))
    _, _, path = boot(server, max_connections=1)
    c = socket.socket(socket.AF_UNIX)
    c.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    c.connect(str(path))
    c.sendall(b'{"model": "m", "request": 1, "wait_seconds": 5}\n')
    out = []

    def slot_freed():  # c never reads; the slot must come free
        out.append(d.submit_via(path, "m", {"n": 2}, wait_seconds=1))
        return out[-1].state == q.SUCCEEDED

    freed = wait_until(slot_freed, step=0.05)
    c.close()
    assert freed


def test_connection_limit(boot):
    hold = threading.Event()
    server = Server(entry("m"), hold=hold)
    _, _, path = boot(server, max_connections=1)
    t = threading.Thread(target=lambda: d.submit_via(path, "m", {}, wait_seconds=10))
    t.start()
    assert wait_until(lambda: len(server.sent) == 1)
    reply = raw(path, b'{"model": "m", "request": 1, "wait_seconds": 1}\n')
    assert (reply["state"], reply["reason"]) == (q.NOT_SENT, d.TOO_MANY)
    hold.set()
    t.join(10)


def test_oversize_line_is_refused(boot, monkeypatch):
    monkeypatch.setattr(d, "MAX_REQUEST", 64)
    server = Server(entry("m"))
    _, _, path = boot(server)
    reply = raw(path, b'{"model": "m", "request": "' + b"x" * 200 + b'", "wait_seconds": 1}\n')
    assert reply["state"] == q.NOT_SENT and server.sent == []


def test_client_without_daemon_is_not_sent(work):
    r = d.submit_via(work / "nothing", "m", {}, wait_seconds=1)
    assert r.state == q.NOT_SENT and "unreachable" in r.reason


def test_broken_reply_is_unknown_and_not_retried(work):
    path = work / "sock"
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(str(path))
    srv.listen(1)
    seen = []

    def serve():
        for _ in range(2):
            srv.settimeout(1.5)
            try:
                c, _ = srv.accept()
            except TimeoutError:
                return
            seen.append(c.recv(4096))
            c.close()  # drops without replying

    t = threading.Thread(target=serve)
    t.start()
    r = d.submit_via(path, "m", {}, wait_seconds=1, reply_seconds=2)
    t.join(5)
    srv.close()
    assert r.state == q.UNKNOWN and len(seen) == 1


def test_reply_with_wrong_types_is_unknown(work):
    path = work / "sock"
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(str(path))
    srv.listen(1)

    def serve():
        c, _ = srv.accept()
        c.recv(4096)
        c.sendall(b'{"state": 5}\n')
        c.close()

    t = threading.Thread(target=serve)
    t.start()
    r = d.submit_via(path, "m", {}, wait_seconds=1, reply_seconds=2)
    t.join(5)
    srv.close()
    assert r.state == q.UNKNOWN


def test_second_daemon_cannot_start(boot, work):
    boot(Server(entry("m")))
    with pytest.raises(q.AlreadyRunning):
        q.LMStudioQueue(work / "lock", lambda: [], lambda m, r: (200, 1))


def test_refuses_foreign_file_at_socket_path(work):
    (work / "s").mkdir(mode=0o700)
    (work / "s" / "sock").write_text("x")
    queue = q.LMStudioQueue(work / "lock", lambda: [], lambda m, r: (200, 1))
    with pytest.raises(q.AlreadyRunning):
        d.Daemon(queue, work / "s" / "sock").start()
    assert (work / "s" / "sock").read_text() == "x"
    queue.close()


def test_stale_socket_is_replaced(work):
    (work / "s").mkdir(mode=0o700)
    old = socket.socket(socket.AF_UNIX)
    old.bind(str(work / "s" / "sock"))
    old.close()
    queue = q.LMStudioQueue(work / "lock", lambda: [entry("m")], lambda m, r: (200, 1))
    daemon = d.Daemon(queue, work / "s" / "sock")
    daemon.start()
    assert d.submit_via(work / "s" / "sock", "m", {}, wait_seconds=2).state == q.SUCCEEDED
    daemon.stop()
    queue.close()


def test_open_directory_is_refused(work):
    (work / "s").mkdir(mode=0o755)
    os.chmod(work / "s", 0o755)
    queue = q.LMStudioQueue(work / "lock", lambda: [], lambda m, r: (200, 1))
    with pytest.raises(PermissionError):
        d.Daemon(queue, work / "s" / "sock").start()
    queue.close()


def test_stop_removes_socket(boot):
    daemon, _, path = boot(Server(entry("m")))
    daemon.stop()
    assert not path.exists()


def test_queue_gone_hook_blocks_send(work):
    server = Server(entry("m"))
    queue = q.LMStudioQueue(work / "lock", server.probe, server.send, poll_seconds=0.01)
    r = queue.submit("m", {}, wait_seconds=1, gone=lambda: True)
    assert (r.state, r.reason, server.sent) == (q.NOT_SENT, q.CALLER_GONE, [])
    queue.close()

"""R07: one request at a time to a local LM Studio, without ever switching models.

The queue only reaches as far as its callers: any program can connect to LM
Studio's port directly, and may do so between the state check and the send.
Standard library only; macOS and Linux (`fcntl`).
"""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..unavailable import Unavailable

SUCCEEDED = "succeeded"
FAILED = "failed"
UNKNOWN = "unknown"
NOT_SENT = "not_sent"

BUSY = "model busy"
NOT_LOADED = "model not loaded"
NO_STATE = "model state unavailable"
QUEUE_FULL_TIME = "queue busy"
STILL_OPEN = "an earlier request is still open"
CLOSED = "queue closed"
CALLER_GONE = "caller gone"

# Returns the loaded models as `lms ps --json` lists them; raises if it cannot tell.
Probe = Callable[[], list[dict[str, Any]]]
# Sends one request and returns (HTTP status, body). Must not retry, and should
# have its own timeout: the queue cannot cancel it.
Send = Callable[[str, Any], tuple[int, Any]]


@dataclass(frozen=True)
class Result:
    state: str
    reason: str = ""
    status: int | None = None
    body: Any = None


class AlreadyRunning(RuntimeError):
    pass


class LMStudioQueue:
    """The single queue of one machine; `lock_path` keeps a second one from starting."""

    def __init__(
        self,
        lock_path: Path,
        probe: Probe,
        send: Send,
        *,
        poll_seconds: float = 2.0,
        request_seconds: float = 600.0,
        probe_seconds: float = 15.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._probe, self._send = probe, send
        self._poll, self._clock, self._sleep = poll_seconds, clock, sleep
        self._request_seconds = request_seconds
        self._probe_seconds = probe_seconds
        self._probing: threading.Thread | None = None  # a check that never came back
        self._turn = threading.Lock()
        self._open: threading.Thread | None = None  # a send that outlived its limit
        self._closed = False
        self._file = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            os.close(self._file)
            raise AlreadyRunning(f"another queue holds {lock_path}") from error

    @property
    def stuck(self) -> bool:
        """A send outlived `request_seconds` and is still running.

        A thread cannot be killed, so if this stays true the only way out is to
        end the process that owns the queue: that releases the machine lock and
        drops the connection. A new queue still checks the server is idle first.
        """
        return self._open is not None and self._open.is_alive()

    def close(self) -> None:
        """Release the machine lock, after any send in progress has ended.

        Raises while `stuck`: letting a second queue start in this state could put
        two requests on the server.
        """
        with self._turn:
            if self._closed:
                return
            if self.stuck:
                raise RuntimeError(STILL_OPEN)
            self._closed = True
            os.close(self._file)

    def submit(
        self,
        model: str,
        request: Any,
        *,
        wait_seconds: float,
        gone: Callable[[], bool] | None = None,
    ) -> Result:
        """Send `request` when `model` is loaded and everything loaded is idle.

        `wait_seconds` bounds the time spent queued; `request_seconds` bounds how
        long the caller waits for a sent request before it is recorded unknown.
        A state check may overrun `wait_seconds` by up to `probe_seconds`.
        `gone`, when given, is asked before every send: a caller that has left
        gets NOT_SENT instead of a request nobody is waiting for.
        """
        deadline = self._clock() + wait_seconds
        reason = QUEUE_FULL_TIME
        while True:
            remaining = deadline - self._clock()
            if remaining <= 0:
                return Result(NOT_SENT, reason)
            # Held only around one check and send, so a job waiting for an
            # unloaded model does not block jobs for the loaded one.
            if self._turn.acquire(timeout=remaining):
                try:
                    if self._closed:
                        return Result(NOT_SENT, CLOSED)
                    if self._clock() >= deadline:
                        return Result(NOT_SENT, reason)
                    if gone is not None and gone():
                        return Result(NOT_SENT, CALLER_GONE)
                    if self.stuck:
                        reason = STILL_OPEN
                    else:
                        loaded, reason = self._ready(model)
                        # The state check takes time of its own.
                        if loaded is not None:
                            if self._clock() >= deadline:
                                return Result(NOT_SENT, QUEUE_FULL_TIME)
                            if gone is not None and gone():
                                return Result(NOT_SENT, CALLER_GONE)
                            return self._dispatch(model, request, loaded)
                finally:
                    self._turn.release()
            self._sleep(min(self._poll, max(0.0, deadline - self._clock())))

    def _loaded(self) -> dict[str, bool] | None:
        """Loaded model identifier -> idle; None when the state cannot be read."""
        # A check only reads, so one that hangs can be left behind; no second one
        # is started while it is still running.
        if self._probing is not None and self._probing.is_alive():
            return None
        answer: list[Any] = []

        def look() -> None:
            try:
                answer.append(list(self._probe()))
            except BaseException:
                pass

        checker = threading.Thread(target=look, daemon=True)
        checker.start()
        checker.join(self._probe_seconds)
        if checker.is_alive():
            self._probing = checker
            return None
        if not answer:
            return None
        try:
            loaded: dict[str, bool] = {}
            for entry in answer[0]:
                queued = entry.get("queued")
                idle = entry.get("status") == "idle" and type(queued) is int and queued == 0
                name = entry["identifier"]
                loaded[name] = idle and loaded.get(name, True)
            return loaded
        except Exception:
            return None

    def _ready(self, model: str) -> tuple[set[str] | None, str]:
        loaded = self._loaded()
        if loaded is None:
            return None, NO_STATE
        if model not in loaded:
            # Sending would make LM Studio load it, which switches models.
            return None, NOT_LOADED
        if not all(loaded.values()):
            return None, BUSY
        return set(loaded), ""

    def _dispatch(self, model: str, request: Any, before: set[str]) -> Result:
        status: int | None = None
        body: Any = None
        error = ""
        outcome: list[Any] = []

        def call() -> None:
            try:
                outcome.append((None, self._send(model, request)))
            except BaseException as exc:  # the request may have reached the server
                outcome.append((type(exc).__name__, (None, None)))

        sender = threading.Thread(target=call, daemon=True)
        sender.start()
        sender.join(self._request_seconds)
        if sender.is_alive():
            self._open = sender
            after = self._loaded()  # one look, so the record says what the server shows
            if after is None:
                seen = "model state unavailable afterwards"
            elif set(after) != before:
                seen = "loaded models changed: used outside this queue"
            else:
                seen = "all loaded models idle" if all(after.values()) else "a model is busy"
            return Result(UNKNOWN, f"no reply in time; {STILL_OPEN}; {seen}")
        try:
            failure, (status, body) = outcome[0]
            error = failure or ""
            if not error and type(status) is not int:
                error, status = "unreadable reply", None
        except (IndexError, TypeError, ValueError):
            error = "unreadable reply"
        after = self._loaded()  # exactly one look, never a resend
        if after is None:
            seen = "model state unavailable afterwards"
        elif set(after) != before:
            seen = "loaded models changed: used outside this queue"
        elif not all(after.values()):
            seen = "a model is still busy"
        else:
            seen = ""
        if error:
            return Result(UNKNOWN, "; ".join(filter(None, (error, seen))), status, body)
        if after is not None and set(after) != before:
            return Result(UNKNOWN, seen, status, body)
        if status is not None and 200 <= status < 300:
            # The reply is in hand; `seen` is kept as a note.
            return Result(SUCCEEDED, seen, status, body)
        if seen:
            return Result(UNKNOWN, f"HTTP {status}; {seen}", status, body)
        return Result(FAILED, f"HTTP {status}", status, body)


def lms_probe(binary: Path | None = None, *, timeout: float = 10.0) -> Probe:
    """Read the loaded models with `lms ps --json`; it loads and unloads nothing."""
    if binary is not None:
        path = binary
    else:
        env_bin = os.environ.get("HARNESS2_LMS_BIN")
        if env_bin:
            path = Path(env_bin)
        else:
            path = Path.home() / ".lmstudio" / "bin" / "lms"

    def probe() -> list[dict[str, Any]]:
        try:
            done = subprocess.run(
                [str(path), "ps", "--json"], capture_output=True, timeout=timeout, check=True
            )
        except FileNotFoundError as exc:
            raise Unavailable(f"lms not found at {path}: {exc}") from exc
        entries = json.loads(done.stdout)
        if not isinstance(entries, list):
            raise ValueError("unexpected `lms ps` output")
        return entries

    return probe


MAX_REPLY_BYTES = 16 * 1024 * 1024
# IP literals only: a name such as "localhost" can be made to resolve elsewhere.
_LOOPBACK = {"127.0.0.1", "[::1]"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a 3xx comes back as an HTTP error, never followed


def http_send(
    base_url: str = "http://127.0.0.1:1234",
    path: str = "/v1/chat/completions",
    *,
    timeout: float = 600.0,
    opener: urllib.request.OpenerDirector | None = None,
) -> Send:
    """A `Send` that posts one JSON request to a local LM Studio, once.

    Only the loopback IP literals are accepted, system proxies are ignored and
    redirects are not followed. An HTTP error status comes back as a normal
    `(status, body)`; a connection error or timeout is raised, and the queue
    then records the result as unknown. It never retries.
    """
    parts = urllib.parse.urlsplit(base_url)
    host = f"[{parts.hostname}]" if parts.hostname and ":" in parts.hostname else parts.hostname
    if parts.scheme != "http" or host not in _LOOPBACK or parts.username or parts.password:
        raise ValueError(f"only plain http to the local machine is allowed: {base_url!r}")
    url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))
    director = opener or urllib.request.build_opener(
        urllib.request.ProxyHandler({}), _NoRedirect
    )

    def send(model: str, request: Any) -> tuple[int, Any]:
        if not isinstance(request, dict):
            raise TypeError("request must be a JSON object")
        payload = json.dumps({**request, "model": model}).encode()
        post = urllib.request.Request(
            url, payload, {"Content-Type": "application/json"}, method="POST"
        )
        try:
            with director.open(post, timeout=timeout) as reply:
                status, raw = reply.status, reply.read(MAX_REPLY_BYTES + 1)
        except urllib.error.HTTPError as error:
            with error:
                status, raw = error.code, error.read(MAX_REPLY_BYTES + 1)
        if len(raw) > MAX_REPLY_BYTES:
            raise ValueError("reply too large")
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw.decode("utf-8", "replace")

    return send

"""R07 resident part: lets several windows on one machine share the LM Studio queue.

Windows talk to it over a Unix domain socket in a private directory (no TCP port
is opened). One request per connection, one JSON line each way:

    -> {"model": str, "request": <any JSON>, "wait_seconds": number}
    <- {"state": str, "reason": str, "status": int|null, "body": <JSON>}

The socket only reaches programs of the same user; it does not stop other
programs from using LM Studio's own port directly. Standard library only.
"""

from __future__ import annotations

import json
import os
import select
import socket
import stat
import threading
from pathlib import Path
from typing import Any

from .lmstudio_queue import (
    CALLER_GONE,
    NOT_SENT,
    UNKNOWN,
    AlreadyRunning,
    LMStudioQueue,
    Result,
)

MAX_LINE = 16 * 1024 * 1024  # a reply line
MAX_REQUEST = 2 * 1024 * 1024  # a request line; 32 connections hold at most 64 MiB
SEND_SECONDS = 30.0  # a caller that stops reading its reply is dropped
MAX_WAIT = 3600.0
BAD_REQUEST = "bad request"
TOO_MANY = "too many connections"
SERVER_ERROR = "daemon error"


def _result_dict(result: Result) -> dict[str, Any]:
    return {
        "state": result.state,
        "reason": result.reason,
        "status": result.status,
        "body": result.body,
    }


def _read_line(conn: socket.socket, limit: int, *, exact: bool = False) -> bytes | None:
    """One line, without the newline; None if it is too long or never ends.

    With `exact`, anything after the newline also gives None: a caller that
    sends more than one line is not following the protocol.
    """
    data = bytearray()
    while len(data) <= limit:
        chunk = conn.recv(65536)
        if not chunk:
            return None
        data += chunk
        if b"\n" in chunk:
            line, _, rest = bytes(data).partition(b"\n")
            if len(line) > limit or (exact and rest):
                return None
            return line
    return None


def _check_private_dir(directory: Path) -> None:
    info = os.lstat(directory)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise PermissionError(f"{directory} is not a directory owned by this user")
    if info.st_mode & 0o077:
        raise PermissionError(f"{directory} must not be accessible to others (0700)")


class Daemon:
    def __init__(
        self,
        queue: LMStudioQueue,
        socket_path: Path,
        *,
        max_connections: int = 32,
        read_seconds: float = 10.0,
        max_wait: float = MAX_WAIT,
    ) -> None:
        self._queue = queue
        self._path = Path(socket_path)
        self._max_wait = max_wait
        self._read_seconds = read_seconds
        self._slots = threading.BoundedSemaphore(max_connections)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._server: socket.socket | None = None

    def start(self) -> None:
        """Bind the socket and serve in a background thread."""
        self._path.parent.mkdir(mode=0o700, exist_ok=True)
        _check_private_dir(self._path.parent)
        # The queue's machine lock is already held, so any socket left here is stale.
        try:
            info = os.lstat(self._path)
        except FileNotFoundError:
            pass
        else:
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                raise AlreadyRunning(f"{self._path} exists and is not our socket")
            os.unlink(self._path)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(str(self._path))
            os.chmod(self._path, 0o600)
            server.listen(16)
        except BaseException:
            server.close()
            raise
        server.settimeout(0.2)
        self._server = server
        self._thread = threading.Thread(target=self._serve, name="r07-daemon", daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        assert self._server is not None
        while not self._stop.is_set():
            try:
                conn, _ = self._server.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            if not self._slots.acquire(blocking=False):
                self._reply(conn, Result(NOT_SENT, TOO_MANY))
                conn.close()
                continue
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        try:
            with conn:
                conn.settimeout(self._read_seconds)
                try:
                    line = _read_line(conn, MAX_REQUEST, exact=True)
                    message = json.loads(line) if line is not None else None
                except (OSError, ValueError):
                    message = None
                parsed = self._parse(message)
                if isinstance(parsed, str):
                    self._reply(conn, Result(NOT_SENT, f"{BAD_REQUEST}: {parsed}"))
                    return
                model, request, wait = parsed
                conn.settimeout(None)
                try:
                    result = self._queue.submit(
                        model, request, wait_seconds=wait, gone=lambda: self._left(conn)
                    )
                except Exception as error:  # the request may or may not have been sent
                    result = Result(UNKNOWN, f"{SERVER_ERROR}: {type(error).__name__}")
                self._reply(conn, result)
        finally:
            self._slots.release()

    def _parse(self, message: Any) -> tuple[str, Any, float] | str:
        if not isinstance(message, dict):
            return "not an object"
        model, wait = message.get("model"), message.get("wait_seconds")
        if not isinstance(model, str) or not model:
            return "model"
        if "request" not in message:
            return "request"
        if isinstance(wait, bool) or not isinstance(wait, int | float):
            return "wait_seconds"
        if not 0 <= wait <= self._max_wait:
            return "wait_seconds out of range"
        return model, message["request"], float(wait)

    @staticmethod
    def _left(conn: socket.socket) -> bool:
        """True once the caller has closed its end or sent more than it should.

        After its one request line a caller sends nothing, so anything readable
        (end of stream or stray bytes) means it is no longer a caller we serve.
        """
        try:
            readable, _, _ = select.select([conn], [], [], 0)
            return bool(readable)
        except (OSError, ValueError):
            return True

    @staticmethod
    def _reply(conn: socket.socket, result: Result) -> None:
        try:
            conn.settimeout(SEND_SECONDS)
            conn.sendall(json.dumps(_result_dict(result)).encode() + b"\n")
        except (OSError, TypeError, ValueError):
            pass  # the caller left; the outcome is in the queue's record, not here

    def stop(self) -> None:
        """Stop accepting and remove the socket. Requests in progress finish on their own."""
        self._stop.set()
        if self._server is not None:
            self._server.close()
        if self._thread is not None:
            self._thread.join(timeout=2)
        try:
            os.unlink(self._path)
        except FileNotFoundError:
            pass


def submit_via(
    socket_path: Path,
    model: str,
    request: Any,
    *,
    wait_seconds: float,
    reply_seconds: float = 900.0,
) -> Result:
    """Ask the daemon to send `request`. Never retries.

    If the connection breaks after the request went out, the outcome is UNKNOWN,
    not a failure: the daemon may have sent it.
    """
    payload = json.dumps(
        {"model": model, "request": request, "wait_seconds": wait_seconds}
    ).encode() + b"\n"
    conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        conn.settimeout(10)
        try:
            conn.connect(str(socket_path))
        except OSError as error:
            return Result(NOT_SENT, f"daemon unreachable: {type(error).__name__}")
        try:
            conn.sendall(payload)
            conn.settimeout(wait_seconds + reply_seconds)
            line = _read_line(conn, MAX_LINE)
            data = json.loads(line) if line is not None else None
        except (OSError, ValueError):
            data = None
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("state"), str)
            or not isinstance(data.get("reason", ""), str)
        ):
            return Result(UNKNOWN, "no usable reply from the daemon")
        status = data.get("status")
        return Result(
            data["state"],
            data.get("reason", ""),
            status if isinstance(status, int) and not isinstance(status, bool) else None,
            data.get("body"),
        )
    finally:
        conn.close()


__all__ = ["Daemon", "submit_via", "CALLER_GONE"]

"""R11: stop requests, and which late results may still be chosen.

A request names one attempt, never a task, so it cannot reach whoever takes the
task over. Everything is appended, and every answer is worked out when asked.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

from . import reply_state as rs

NOTIFIED = "notified"
NOT_NOTIFIED = "not notified"

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS attempts (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
    " task TEXT NOT NULL, attempt TEXT NOT NULL UNIQUE)",
    "CREATE TABLE IF NOT EXISTS cancels (seq INTEGER PRIMARY KEY AUTOINCREMENT,"
    " attempt TEXT NOT NULL, reason TEXT NOT NULL, sent INTEGER NOT NULL)",
    "CREATE TABLE IF NOT EXISTS endings (attempt TEXT NOT NULL, state TEXT NOT NULL)",
)


class StillOpen(RuntimeError):
    """The task's last attempt has no confirmed ending, so it is not redone."""


class CancelLog:
    def __init__(self, path: Path) -> None:
        self._path = path
        os.close(os.open(path, os.O_RDWR | os.O_CREAT, 0o600))
        with self._db() as db:
            for statement in _SCHEMA:
                db.execute(statement)

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        """One locked transaction; leaving by an exception keeps nothing."""
        db = sqlite3.connect(self._path, isolation_level=None, timeout=10)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        finally:
            db.close()

    def begin(self, task: str, attempt: str) -> None:
        """Make `attempt` the current one of `task`.

        Refused while the previous one has no confirmed ending. Checking its
        side effects and cost, and asking the user, remain the caller's job.
        """
        if not task.strip() or not attempt.strip():
            raise ValueError("an attempt needs a task and an ID")
        with self._db() as db:
            last = db.execute(
                "SELECT attempt FROM attempts WHERE task=? ORDER BY seq DESC LIMIT 1", (task,)
            ).fetchone()
            if last and _state(db, last[0]) in (None, rs.UNKNOWN):
                raise StillOpen(f"attempt {last[0]!r} of {task!r} has not ended for sure")
            if _task_of(db, attempt) is not None:
                raise ValueError(f"attempt ID already used: {attempt!r}")
            db.execute("INSERT INTO attempts (task, attempt) VALUES (?, ?)", (task, attempt))

    def request(self, attempt: str, reason: str, notify: Callable[[str], object]) -> str:
        """Store a stop request, then tell that attempt, once.

        `notify` raises when it could not deliver. Neither result means the
        attempt stopped; only a reported ending does.
        """
        if reason not in (rs.BY_USER, rs.BY_DEADLINE):
            raise ValueError(f"unknown stop reason: {reason!r}")
        with self._db() as db:
            _require(db, attempt)
            row = db.execute(
                "INSERT INTO cancels (attempt, reason, sent) VALUES (?, ?, 0)", (attempt, reason)
            ).lastrowid
        try:
            notify(attempt)
        except Exception:
            return NOT_NOTIFIED
        with self._db() as db:
            db.execute("UPDATE cancels SET sent=1 WHERE seq=?", (row,))
        return NOTIFIED

    def stops_asked(self, attempt: str) -> set[str]:
        """The reasons to hand to `reply_state.from_codex`.

        A deadline counts only once it was delivered, so a timeout is never
        claimed for a request that may not have left. A user's request always
        counts, since it can only turn a timeout into a plain cancel.
        """
        with self._db() as db:
            rows = db.execute(
                "SELECT reason FROM cancels WHERE attempt=? AND (sent=1 OR reason=?)",
                (attempt, rs.BY_USER),
            )
            return {reason for (reason,) in rows}

    def record(self, report: rs.Report) -> None:
        """Keep what an attempt reported, late or not."""
        with self._db() as db:
            _require(db, report.attempt)
            db.execute("INSERT INTO endings VALUES (?, ?)", (report.attempt, report.state))

    def state(self, attempt: str) -> str | None:
        """None until something is reported; UNKNOWN if reports contradict."""
        with self._db() as db:
            _require(db, attempt)
            return _state(db, attempt)

    def stale(self, attempt: str) -> bool:
        """Taken over, or asked to stop: whatever it returns is out of date."""
        with self._db() as db:
            return _stale(db, attempt)

    def eligible(self, attempt: str) -> bool:
        """May be considered for selection. This is not acceptance."""
        with self._db() as db:
            return not _stale(db, attempt) and _state(db, attempt) == rs.SUCCEEDED


def _task_of(db: sqlite3.Connection, attempt: str) -> str | None:
    row = db.execute("SELECT task FROM attempts WHERE attempt=?", (attempt,)).fetchone()
    return row[0] if row else None


def _require(db: sqlite3.Connection, attempt: str) -> str:
    task = _task_of(db, attempt)
    if task is None:
        raise ValueError(f"no such attempt: {attempt!r}")
    return task


def _state(db: sqlite3.Connection, attempt: str) -> str | None:
    states = {s for (s,) in db.execute("SELECT state FROM endings WHERE attempt=?", (attempt,))}
    if not states:
        return None
    confirmed = states - {rs.UNKNOWN}
    return confirmed.pop() if len(confirmed) == 1 else rs.UNKNOWN


def _stale(db: sqlite3.Connection, attempt: str) -> bool:
    task = _require(db, attempt)
    current = db.execute(
        "SELECT attempt FROM attempts WHERE task=? ORDER BY seq DESC LIMIT 1", (task,)
    ).fetchone()[0]
    asked = db.execute("SELECT 1 FROM cancels WHERE attempt=?", (attempt,)).fetchone()
    return current != attempt or asked is not None

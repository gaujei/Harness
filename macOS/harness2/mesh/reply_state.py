"""R10: the terminal states of one attempt, and what a report may claim.

A terminal state belongs to a report only. It is never an acceptance, and
accepting work is not something this module can express.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from . import lmstudio_queue as queue

SUCCEEDED = "succeeded"
FAILED = "failed"
CANCELLED = "cancelled"
TIMED_OUT = "timed_out"
UNKNOWN = "unknown"
TERMINAL = (SUCCEEDED, FAILED, CANCELLED, TIMED_OUT, UNKNOWN)

# Why this side asked an attempt to stop.
BY_USER = "user"
BY_DEADLINE = "deadline"

UNCONFIRMED_MODEL = "model unconfirmed"


def from_codex(status: object, stops_asked: Collection[str] = ()) -> str:
    """Map the status of a Codex `turn/completed`.

    `stops_asked` is every reason (`BY_USER`, `BY_DEADLINE`) this side had sent a
    stop for before the status arrived. Asking proves nothing: only
    `interrupted` confirms a stop, and a turn that finished anyway keeps the
    state it finished with. The backend does not say why it stopped, so
    TIMED_OUT is inferred, and only when the deadline was the sole reason asked.
    """
    if status == "completed":
        return SUCCEEDED
    if status == "failed":
        return FAILED
    if status == "interrupted":
        return TIMED_OUT if set(stops_asked) == {BY_DEADLINE} else CANCELLED
    return UNKNOWN


def _answered(choice: object) -> bool:
    """A choice that ended by itself and carries a text answer."""
    if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
        return False
    message = choice.get("message")
    if not isinstance(message, dict):
        return False
    # Anything but "none asked for" may mean a tool still has to run.
    if message.get("tool_calls") not in (None, []) or message.get("function_call") is not None:
        return False
    content = message.get("content")
    return isinstance(content, str) and bool(content.strip())


def _completed(body: object) -> bool:
    """Whether a chat completion reply itself shows every answer is complete."""
    if not isinstance(body, dict) or body.get("error") is not None:
        return False
    choices = body.get("choices")
    return (
        isinstance(choices, list)
        and bool(choices)
        and all(map(_answered, choices))
    )


def from_queue(result: queue.Result) -> str | None:
    """Map an LM Studio queue result; None means nothing was sent, so no attempt.

    A reply that did not arrive in time is UNKNOWN, not TIMED_OUT: the server
    may still be working on it. A 2xx alone is not success: the body must say the
    answer is complete, so anything cut off, streamed, unreadable or waiting for
    a tool to be run is UNKNOWN.
    """
    if result.state == queue.NOT_SENT:
        return None
    if result.state == queue.SUCCEEDED and _completed(result.body):
        return SUCCEEDED
    if result.state == queue.FAILED:
        return FAILED
    return UNKNOWN


def _text(value: object) -> str:
    """The value if it is non-blank text, else empty: nothing else was "sent"."""
    return value if isinstance(value, str) and value.strip() else ""


@dataclass(frozen=True)
class Report:
    """One attempt's ending.

    The two optional fields hold only what the other side itself sent. This
    module cannot check where a caller got them, so an adapter that has nothing
    from the other side leaves them empty.
    """

    attempt: str
    backend: str
    state: str
    reported_model: str = ""  # from the backend's reply, never the one asked for
    read_receipt: str = ""  # ID of the recipient's read notice; a reply ID is not one

    def __post_init__(self) -> None:
        if not _text(self.attempt) or not _text(self.backend):
            raise ValueError("a report names its attempt and backend")
        if self.state not in TERMINAL:
            raise ValueError(f"not a terminal state: {self.state!r}")

    @property
    def model_label(self) -> str:
        return _text(self.reported_model) or UNCONFIRMED_MODEL

    @property
    def read_label(self) -> str:
        return "read" if _text(self.read_receipt) else UNKNOWN

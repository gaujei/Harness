"""A relay on this machine between a sandboxed solver and the OpenAI API.

The solver runs model-written code, so it gets neither the API key nor a route off this
machine. It talks to this relay on localhost with a token of its own; the relay adds the key
and passes on only what a text-and-client-tools conversation with one model needs:

- one path (`POST /v1/responses`), one model, and a fixed list of request fields;
- no tool that runs on OpenAI's side (web search, code interpreter, MCP, ...) and nothing
  that would make OpenAI fetch a URL or open a stored file;
- a token budget kept in a ledger file, so it covers every run until the operator deletes it;
- no retrying: after one failure upstream (including an answer that stops before it says it
  is complete), or a spent budget, everything is refused.

Before a request is sent the most it could cost is written to the ledger (a token is at
least one byte of the request; the output is capped), and only what OpenAI then reports
replaces it. A request that was cut off stays charged in full. Images and files are refused,
because their token count does not follow from their size.
"""

from __future__ import annotations

import fcntl
import hmac
import http.client
import json
import os
import secrets
import socket
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import config

UPSTREAM = ("https", "api.openai.com", 443)
MAX_BODY_BYTES = 20_000_000
MAX_REQUESTS = 200
MAX_OUTPUT_PER_REQUEST = 32_000
UPSTREAM_TIMEOUT = 600
# For one whole answer: the timeout above restarts with every byte.
UPSTREAM_DEADLINE = 900

_FIELDS = {
    "model", "input", "instructions", "tools", "tool_choice", "stream", "reasoning",
    "include", "text", "prompt_cache_key", "parallel_tool_calls", "temperature", "top_p",
    "truncation", "max_output_tokens", "store", "service_tier",
}  # fmt: skip
_ITEMS = {
    "message": {"type", "role", "content", "id", "status", "phase"},
    "function_call": {"type", "call_id", "name", "arguments", "id", "status"},
    "function_call_output": {"type", "call_id", "output", "id", "status"},
    "custom_tool_call": {"type", "call_id", "name", "input", "id", "status"},
    "custom_tool_call_output": {"type", "call_id", "output", "id", "status"},
    "reasoning": {"type", "id", "summary", "content", "encrypted_content", "status"},
}
_PARTS = {
    "input_text": {"type", "text"},
    "output_text": {"type", "text", "annotations", "logprobs"},
    "refusal": {"type", "refusal"},
    "summary_text": {"type", "text"},
    "reasoning_text": {"type", "text"},
}
_TOOLS = {
    "function": {"type", "name", "description", "parameters", "strict"},
    "custom": {"type", "name", "description", "format"},
}


class Refused(ValueError):
    """A request the relay will not pass on."""


def _only(value: object, allowed: set[str], what: str) -> dict:
    if not isinstance(value, dict) or set(value) - allowed:
        extra = sorted(set(value) - allowed) if isinstance(value, dict) else type(value).__name__
        raise Refused(f"not allowed in {what}: {extra}")
    return value


def _check_parts(value: object, what: str) -> None:
    if value is None or isinstance(value, str):
        return
    if not isinstance(value, list):
        raise Refused(f"{what} must be text or a list")
    for part in value:
        kind = part.get("type") if isinstance(part, dict) else None
        if not isinstance(kind, str) or kind not in _PARTS:
            raise Refused(f"content part not allowed: {kind!r}")
        _only(part, _PARTS[kind], kind)
        if part.get("annotations"):
            raise Refused("annotations are not allowed")


def checked_request(body: object, model: str, max_output: int) -> dict:
    """The request to send upstream for `body`, or Refused."""
    body = dict(_only(body, _FIELDS, "the request"))
    if body.get("model") != model:
        raise Refused(f"model not allowed: {body.get('model')!r}")
    if body.get("stream") is not True:
        raise Refused("only streamed requests are passed on")
    if body.get("include", []) not in ([], ["reasoning.encrypted_content"]):
        raise Refused("include not allowed")
    if "reasoning" in body and body["reasoning"] is not None:
        _only(body["reasoning"], {"effort", "summary"}, "reasoning")
    if "text" in body:
        _only(body["text"], {"verbosity", "format"}, "text")
    if not isinstance(body.get("instructions", ""), str):
        raise Refused("instructions must be text")

    tools = body.get("tools", [])
    if not isinstance(tools, list):
        raise Refused("tools must be a list")
    for tool in tools:
        kind = tool.get("type") if isinstance(tool, dict) else None
        if not isinstance(kind, str) or kind not in _TOOLS:
            raise Refused(f"tool not allowed: {kind!r}")
        _only(tool, _TOOLS[kind], kind)
    choice = body.get("tool_choice", "auto")
    if isinstance(choice, dict):
        if choice.get("type") not in _TOOLS:
            raise Refused("tool_choice not allowed")
        _only(choice, {"type", "name"}, "tool_choice")
    elif choice not in ("auto", "none", "required"):
        raise Refused("tool_choice not allowed")

    items = body.get("input")
    if not isinstance(items, str):
        if not isinstance(items, list):
            raise Refused("input must be text or a list")
        for item in items:
            kind = item.get("type", "message") if isinstance(item, dict) else None
            if not isinstance(kind, str) or kind not in _ITEMS:
                raise Refused(f"input item not allowed: {kind!r}")
            _only(item, _ITEMS[kind], kind)
            for key in ("content", "output", "summary"):
                if key in item:
                    _check_parts(item[key], key)

    asked = body.get("max_output_tokens")
    limit = min(max_output, MAX_OUTPUT_PER_REQUEST)
    body["max_output_tokens"] = min(asked, limit) if type(asked) is int and asked > 0 else limit
    body["store"] = False
    body["service_tier"] = "default"
    return body


class Budget:
    """Tokens and requests spent, kept in `ledger` and shared by every process using it."""

    def __init__(
        self, max_input: int, max_output: int, ledger: Path, max_requests: int = MAX_REQUESTS
    ):
        self.max_input, self.max_output, self.max_requests = max_input, max_output, max_requests
        self.ledger = Path(ledger)
        self.failed = ""
        self.lock = threading.Lock()

    def _update(self, change) -> object:
        """Run `change(totals)` on the ledger under its lock and write the totals back. A
        ledger that cannot be read raises: forgetting what was spent would allow it again."""
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        with open(self.ledger.with_name(self.ledger.name + ".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                text = self.ledger.read_text(encoding="utf-8")
            except FileNotFoundError:
                totals = {"requests": 0, "input_tokens": 0, "output_tokens": 0}
            else:
                got = json.loads(text)
                totals = {k: int(got[k]) for k in ("requests", "input_tokens", "output_tokens")}
            result = change(totals)
            partial = self.ledger.with_name(self.ledger.name + ".tmp")
            partial.write_text(json.dumps(totals), encoding="utf-8")
            os.replace(partial, self.ledger)
            return result

    def reserve(self, most_input: int, asked_output: int) -> int | None:
        """Charge the most a request could cost. Returns the output it may use, or None if
        it does not fit."""

        def change(totals):
            output = min(asked_output, self.max_output - totals["output_tokens"])
            if (
                totals["requests"] >= self.max_requests
                or totals["input_tokens"] + most_input > self.max_input
                or output <= 0
            ):
                return None
            totals["requests"] += 1
            totals["input_tokens"] += most_input
            totals["output_tokens"] += output
            return output

        return self._update(change)

    def settle(self, reserved: tuple[int, int], actual: tuple[int, int]) -> None:
        def change(totals):
            totals["input_tokens"] += actual[0] - reserved[0]
            totals["output_tokens"] += actual[1] - reserved[1]

        self._update(change)

    def used(self) -> dict:
        return {**self._update(dict), "stopped_by": self.failed}


class Relay:
    """`with Relay(...) as relay:` serves on 127.0.0.1:`relay.port` for bearer `relay.token`."""

    def __init__(self, key: str, model: str, budget: Budget, *, upstream=None) -> None:
        self._key, self.model, self.budget = key, model, budget
        self._upstream = upstream or UPSTREAM
        self.token = secrets.token_urlsafe(32)
        self.refused: list[str] = []
        self._active: socket.socket | None = None
        relay = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 60

            def log_message(self, *args) -> None:
                pass

            def do_POST(self) -> None:
                relay._post(self)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]

    def __enter__(self) -> "Relay":
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def _abort(self) -> None:
        """Cut the connection upstream, which ends the read waiting on it."""
        active = self._active
        if active is not None:
            try:
                active.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def __exit__(self, *exc) -> None:
        self._abort()
        self._server.shutdown()
        self._server.server_close()

    def _answer(self, handler, status: int, message: str) -> None:
        self.refused.append(message)
        data = json.dumps({"error": {"message": message, "type": "relay_refused"}}).encode()
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    def _post(self, handler) -> None:
        sent = handler.headers.get("Authorization", "")
        if not hmac.compare_digest(sent.encode(), f"Bearer {self.token}".encode()):
            return self._answer(handler, 401, "wrong token")
        if handler.path != "/v1/responses":
            return self._answer(handler, 404, "no such path")
        try:
            length = int(handler.headers.get("Content-Length", ""))
        except ValueError:
            return self._answer(handler, 411, "a length is required")
        if not 0 < length <= MAX_BODY_BYTES:
            return self._answer(handler, 413, "request too large")
        raw = handler.rfile.read(length)
        budget = self.budget
        with budget.lock:
            if budget.failed:
                return self._answer(handler, 400, budget.failed)
            try:
                body = checked_request(json.loads(raw), self.model, budget.max_output)
            except (Refused, ValueError, RecursionError) as exc:
                return self._answer(handler, 400, f"refused: {str(exc)[:300]}")
            try:
                # The bytes actually sent: a token is never less than one of them.
                data = json.dumps(body).encode()
                output = budget.reserve(len(data) + 16, body["max_output_tokens"])
                if output is not None and output != body["max_output_tokens"]:
                    body["max_output_tokens"] = output
                    data = json.dumps(body).encode()
            except (OSError, ValueError, KeyError, TypeError) as exc:
                budget.failed = f"the usage ledger cannot be used: {type(exc).__name__}"
                return self._answer(handler, 400, budget.failed)
            if output is None:
                budget.failed = "the token budget is spent"
                return self._answer(handler, 400, budget.failed)
            # A shorter limit cannot make the request longer than what was reserved for it.
            self._forward(handler, data, (len(data) + 16, output))

    def _forward(self, handler, data: bytes, reserved: tuple[int, int]) -> None:
        budget = self.budget
        scheme, host, port = self._upstream
        kind = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        connection = kind(host, port, timeout=UPSTREAM_TIMEOUT)
        # What to settle at: the whole reservation unless there is reason to know better.
        actual = reserved
        complete = False
        deadline = threading.Timer(UPSTREAM_DEADLINE, self._abort)
        deadline.daemon = True
        try:
            headers = {
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            }
            connection.connect()
            self._active = connection.sock
            deadline.start()
            connection.request("POST", "/v1/responses", data, headers)
            answer = connection.getresponse()
            if answer.status != 200:
                # A refused request costs nothing; after any other error that is not known.
                if answer.status in (400, 401, 403, 404, 429):
                    actual = (0, 0)
                detail = answer.read(2000).decode("utf-8", "replace").replace(self._key, "***")
                budget.failed = f"OpenAI answered {answer.status}: {detail[:600]}"
                return self._answer(handler, 400, budget.failed)
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.send_header("Connection", "close")
            handler.end_headers()
            while line := answer.readline():
                event = _event(line)
                actual = _usage(event) or actual
                # "incomplete" is a finished answer too: it reached the output limit.
                complete |= event.get("type") in ("response.completed", "response.incomplete")
                handler.wfile.write(line)
                if line in (b"\n", b"\r\n"):
                    handler.wfile.flush()
            if not complete:
                budget.failed = "the answer stopped before it was complete"
        except (OSError, http.client.HTTPException) as exc:
            budget.failed = f"the request did not complete: {type(exc).__name__}"
        finally:
            deadline.cancel()
            self._active = None
            connection.close()
            try:
                budget.settle(reserved, actual)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                budget.failed = f"the usage ledger cannot be used: {type(exc).__name__}"


def _event(line: bytes) -> dict:
    """What a server-sent data line carries, or nothing."""
    if not line.startswith(b"data:"):
        return {}
    try:
        got = json.loads(line[5:])
    except (ValueError, RecursionError):
        return {}
    return got if isinstance(got, dict) else {}


def _usage(event: dict) -> tuple[int, int] | None:
    """(input, output) tokens if this event reports them."""
    try:
        usage = event["response"]["usage"]
        return int(usage["input_tokens"]), int(usage["output_tokens"])
    except (ValueError, KeyError, TypeError):
        return None


LEDGER = config.ROOT / "runs" / "openai-usage.json"

_budget: Budget | None = None
_key: str = ""


def _read_key(descriptor: int) -> str:
    """The key, from an unnamed pipe only. A file or named pipe has a path that the solver
    might be able to open for itself; on macOS an unnamed pipe has no links."""
    info = os.fstat(descriptor)
    if not stat.S_ISFIFO(info.st_mode) or info.st_nlink:
        raise ValueError("the API key must come from a pipe, not from a file or named pipe")
    with os.fdopen(descriptor, "r", encoding="utf-8", closefd=descriptor > 2) as source:
        return source.read(1000).strip()


def configured() -> tuple[str, Budget]:
    """The key and this process's budget. Paid use needs all three settings:

    HARNESS2_OPENAI_KEY_FD            an unnamed pipe to read the API key from (0 is stdin),
                                      so that it is in no environment, argument or file
    HARNESS2_OPENAI_MAX_INPUT_TOKENS  limits on the totals in the ledger (LEDGER), which
    HARNESS2_OPENAI_MAX_OUTPUT_TOKENS add up over runs until the file is deleted
    """
    global _budget, _key
    if _budget is None:
        try:
            limits = [
                int(os.environ[f"HARNESS2_OPENAI_MAX_{side}_TOKENS"])
                for side in ("INPUT", "OUTPUT")
            ]
            descriptor = int(os.environ["HARNESS2_OPENAI_KEY_FD"])
        except (KeyError, ValueError) as exc:
            raise ValueError(
                "an openai/ solver needs HARNESS2_OPENAI_KEY_FD, "
                "HARNESS2_OPENAI_MAX_INPUT_TOKENS and HARNESS2_OPENAI_MAX_OUTPUT_TOKENS"
            ) from exc
        if min(limits) <= 0:
            raise ValueError("the token limits must be positive")
        key = _read_key(descriptor)
        if not key:
            raise ValueError("no API key on the descriptor")
        _key, _budget = key, Budget(*limits, LEDGER)
    return _key, _budget

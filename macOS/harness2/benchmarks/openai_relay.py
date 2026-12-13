"""A relay on this machine between a sandboxed solver and the OpenAI API.

The solver runs model-written code, so it gets neither the API key nor a route off this
machine. It talks to this relay on localhost with a token of its own; the relay adds the key
and passes on only what a text-and-client-tools conversation with one model needs:

- one path (`POST /v1/responses`), one model, and a fixed list of request fields;
- no tool that runs on OpenAI's side (web search, code interpreter, MCP, ...) and nothing
  that would make OpenAI fetch a URL or open a stored file;
- a token budget shared by every rollout of this process, one request at a time;
- no retrying: after one failure upstream, or a spent budget, everything is refused.

The budget counts what OpenAI reports. It is checked before a request is sent, so the input
of the request in flight can take it past the limit once.
"""

from __future__ import annotations

import hmac
import http.client
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = ("https", "api.openai.com", 443)
MAX_BODY_BYTES = 20_000_000
MAX_REQUESTS = 200
MAX_OUTPUT_PER_REQUEST = 32_000
UPSTREAM_TIMEOUT = 600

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
    "input_image": {"type", "image_url", "detail"},
    "input_file": {"type", "file_data", "filename"},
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
        # Anything but inline data would be fetched by OpenAI, carrying whatever the URL says.
        for key in ("image_url", "file_data"):
            if key in part and not str(part[key]).startswith("data:"):
                raise Refused(f"{key} must be inline data")
        if kind == "input_image" and "image_url" not in part:
            raise Refused("an image must be inline data")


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
    """Tokens and requests left. Shared by every relay of one process."""

    def __init__(self, max_input: int, max_output: int, max_requests: int = MAX_REQUESTS):
        self.max_input, self.max_output, self.max_requests = max_input, max_output, max_requests
        self.input = self.output = self.requests = 0
        self.failed = ""
        # One request upstream at a time, so that the limit can be passed only once.
        self.lock = threading.Lock()

    def used(self) -> dict:
        return {
            "requests": self.requests,
            "input_tokens": self.input,
            "output_tokens": self.output,
            "stopped_by": self.failed,
        }


class Relay:
    """`with Relay(...) as relay:` serves on 127.0.0.1:`relay.port` for bearer `relay.token`."""

    def __init__(self, key: str, model: str, budget: Budget, *, upstream=None) -> None:
        self._key, self.model, self.budget = key, model, budget
        self._upstream = upstream or UPSTREAM
        self.token = secrets.token_urlsafe(32)
        self.refused: list[str] = []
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

    def __exit__(self, *exc) -> None:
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
            # Roughly four bytes a token: enough to stop a request that plainly cannot fit.
            estimate = len(raw) // 4
            if budget.failed:
                return self._answer(handler, 400, budget.failed)
            if (
                budget.requests >= budget.max_requests
                or budget.input + estimate >= budget.max_input
                or budget.output >= budget.max_output
            ):
                budget.failed = "the token budget is spent"
                return self._answer(handler, 400, budget.failed)
            try:
                body = checked_request(
                    json.loads(raw), self.model, budget.max_output - budget.output
                )
            except (Refused, ValueError, RecursionError) as exc:
                return self._answer(handler, 400, f"refused: {str(exc)[:300]}")
            budget.requests += 1
            self._forward(handler, body, estimate)

    def _forward(self, handler, body: dict, estimate: int) -> None:
        budget = self.budget
        scheme, host, port = self._upstream
        kind = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        connection = kind(host, port, timeout=UPSTREAM_TIMEOUT)
        usage = None
        charge = False
        try:
            headers = {
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            }
            connection.request("POST", "/v1/responses", json.dumps(body).encode(), headers)
            charge = True
            answer = connection.getresponse()
            if answer.status != 200:
                charge = False
                detail = answer.read(2000).decode("utf-8", "replace").replace(self._key, "***")
                budget.failed = f"OpenAI answered {answer.status}: {detail[:600]}"
                return self._answer(handler, 400, budget.failed)
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.send_header("Connection", "close")
            handler.end_headers()
            while line := answer.readline():
                usage = _usage(line) or usage
                handler.wfile.write(line)
                if line in (b"\n", b"\r\n"):
                    handler.wfile.flush()
        except (OSError, http.client.HTTPException) as exc:
            budget.failed = f"the request did not complete: {type(exc).__name__}"
        finally:
            connection.close()
            # Without a report, assume the most that the request could have cost.
            if usage is None and charge:
                usage = (estimate, body["max_output_tokens"])
            if usage is not None:
                budget.input += usage[0]
                budget.output += usage[1]


def _usage(line: bytes) -> tuple[int, int] | None:
    """(input, output) tokens if this server-sent line reports them."""
    if not line.startswith(b"data:") or b'"usage"' not in line:
        return None
    try:
        got = json.loads(line[5:])["response"]["usage"]
        return int(got["input_tokens"]), int(got["output_tokens"])
    except (ValueError, KeyError, TypeError):
        return None


_budget: Budget | None = None
_key: str = ""


def configured() -> tuple[str, Budget]:
    """The key and this process's budget. Paid use needs all three settings:

    HARNESS2_OPENAI_KEY_FD            a descriptor to read the API key from (0 is stdin), so
                                      that it is in no environment, argument or file of ours
    HARNESS2_OPENAI_MAX_INPUT_TOKENS  limits for everything this process sends
    HARNESS2_OPENAI_MAX_OUTPUT_TOKENS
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
        with os.fdopen(descriptor, "r", encoding="utf-8", closefd=descriptor > 2) as source:
            key = source.read(1000).strip()
        if not key:
            raise ValueError("no API key on the descriptor")
        _key, _budget = key, Budget(*limits)
    return _key, _budget

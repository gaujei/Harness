"""The relay that lets a sandboxed solver use one OpenAI model without holding the key."""

import json
import os
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from harness2.benchmarks import openai_relay as relay_module
from harness2.benchmarks.openai_relay import Budget, Refused, Relay, checked_request

MODEL = "gpt-test"


def request(**changes):
    body = {
        "model": MODEL,
        "stream": True,
        "input": [{"role": "user", "content": [{"type": "input_text", "text": "hi"}]}],
    }
    body.update(changes)
    return body


def part(value):
    return [{"role": "user", "content": [value]}]


def test_a_conversation_with_client_tools_is_passed_on():
    body = request(
        tools=[{"type": "function", "name": "shell", "parameters": {}}, {"type": "custom"}],
        include=["reasoning.encrypted_content"],
        input=[
            {"type": "function_call", "call_id": "c", "name": "shell", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "c", "output": "done"},
            {"type": "reasoning", "summary": [], "encrypted_content": "x"},
            {"type": "message", "role": "user", "content": [
                {"type": "input_image", "image_url": "data:image/png;base64,AA=="}
            ]},
        ],
    )  # fmt: skip
    out = checked_request(body, MODEL, 1_000_000)
    assert out["store"] is False and out["service_tier"] == "default"
    assert out["max_output_tokens"] == relay_module.MAX_OUTPUT_PER_REQUEST
    assert checked_request(request(max_output_tokens=10_000), MODEL, 50)["max_output_tokens"] == 50


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "gpt-other"},
        {"stream": False},
        {"previous_response_id": "resp_1"},
        {"conversation": "c"},
        {"background": True},
        {"prompt": {"id": "pmpt_1"}},
        {"include": ["web_search_call.results"]},
        {"tools": [{"type": "web_search"}]},
        {"tools": [{"type": "code_interpreter", "container": {"type": "auto"}}]},
        {"tools": [{"type": "mcp", "server_url": "https://x.invalid"}]},
        {"tools": [{"type": "function", "name": "f", "server_url": "https://x.invalid"}]},
        {"tool_choice": {"type": "web_search"}},
        {"input": [{"type": "item_reference", "id": "msg_1"}]},
        {"input": part({"type": "input_image", "image_url": "https://x.invalid/?secret"})},
        {"input": part({"type": "input_image", "file_id": "file_1"})},
        {"input": part({"type": "input_image"})},
        {"input": part({"type": "input_file", "file_url": "https://x.invalid"})},
        {"input": part({"type": "input_file", "file_id": "file_1"})},
        {"input": part({"type": "output_text", "text": "", "annotations": [{"file_id": "f"}]})},
        {"input": [{"type": "function_call_output", "call_id": "c", "output": [
            {"type": "input_image", "image_url": "http://x.invalid"}]}]},
    ],
)  # fmt: skip
def test_anything_that_reaches_further_is_refused(changes):
    with pytest.raises(Refused):
        checked_request(request(**changes), MODEL, 1000)


class Upstream:
    def __init__(self, status=200, usage=True):
        self.seen, self.status, self.usage = [], status, usage
        upstream = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                upstream.seen.append((self.headers["Authorization"], json.loads(raw)))
                self.send_response(upstream.status)
                self.end_headers()
                if upstream.status != 200:
                    self.wfile.write(b'{"error": "bad key sk-real"}')
                elif upstream.usage:
                    done = {"response": {"usage": {"input_tokens": 70, "output_tokens": 30}}}
                    self.wfile.write(f"data: {json.dumps(done)}\n\n".encode())
                else:
                    self.wfile.write(b"data: {}\n\n")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = ("http", "127.0.0.1", self.server.server_address[1])


@pytest.fixture
def upstream():
    made = []

    def make(**kw):
        made.append(Upstream(**kw))
        return made[-1]

    yield make
    for one in made:
        one.server.shutdown()
        one.server.server_close()


def post(relay, body, token=None, path="/v1/responses"):
    sent = urllib.request.Request(
        f"http://127.0.0.1:{relay.port}{path}",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token or relay.token}"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(sent, timeout=10) as answer:
            return answer.status, answer.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def test_the_key_is_added_and_usage_counted(upstream):
    up, budget = upstream(), Budget(10_000, 1000)
    with Relay("sk-real", MODEL, budget, upstream=up.address) as relay:
        status, text = post(relay, request())
        assert status == 200 and "sk-real" not in text
    assert up.seen[0][0] == "Bearer sk-real"
    assert (budget.requests, budget.input, budget.output) == (1, 70, 30)


def test_only_the_holder_of_the_token_and_the_one_path(upstream):
    up = upstream()
    with Relay("sk-real", MODEL, Budget(10_000, 1000), upstream=up.address) as relay:
        assert post(relay, request(), token="guess")[0] == 401
        assert post(relay, request(), path="/v1/files")[0] == 404
        assert post(relay, request(model="gpt-other"))[0] == 400
    assert up.seen == []


@pytest.mark.parametrize(
    "budget", [Budget(100, 1000), Budget(10_000, 30), Budget(10_000, 1000, max_requests=1)]
)
def test_a_spent_budget_stops_further_requests(upstream, budget):
    up = upstream()
    with Relay("sk-real", MODEL, budget, upstream=up.address) as relay:
        assert post(relay, request())[0] == 200
        for _ in range(2):
            # The second request no longer fits.
            if budget.max_input == 100:
                status, text = post(relay, request(instructions="x" * 200))
            else:
                status, text = post(relay, request())
            assert status == 400 and "budget" in text
    assert len(up.seen) == 1


def test_a_failure_upstream_is_not_retried_and_keeps_the_key(upstream):
    up, budget = upstream(status=500), Budget(10_000, 1000)
    with Relay("sk-real", MODEL, budget, upstream=up.address) as relay:
        for _ in range(3):
            status, text = post(relay, request())
            assert status == 400 and "sk-real" not in text
    assert len(up.seen) == 1


def test_an_answer_without_usage_is_charged_in_full(upstream):
    up, budget = upstream(usage=False), Budget(10_000, 1000)
    with Relay("sk-real", MODEL, budget, upstream=up.address) as relay:
        post(relay, request())
    assert budget.input > 0 and budget.output == 1000


def test_paid_use_must_be_set_up(monkeypatch):
    monkeypatch.setattr(relay_module, "_budget", None)
    names = ["KEY_FD", "MAX_INPUT_TOKENS", "MAX_OUTPUT_TOKENS"]
    for name in names:
        monkeypatch.delenv(f"HARNESS2_OPENAI_{name}", raising=False)
    with pytest.raises(ValueError, match="needs"):
        relay_module.configured()
    read, write = os.pipe()
    os.write(write, b"sk-piped\n")
    os.close(write)
    for name, value in zip(names, (str(read), "100", "50")):
        monkeypatch.setenv(f"HARNESS2_OPENAI_{name}", value)
    key, budget = relay_module.configured()
    assert (key, budget.max_input, budget.max_output) == ("sk-piped", 100, 50)
    assert "sk-piped" not in "".join(os.environ.values())
    monkeypatch.setattr(relay_module, "_budget", None)
    monkeypatch.setattr(relay_module, "_key", "")

# Copyright 2026 Harness² Windows Adaptation Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for harness2.platform.lmstudio — local endpoint client."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from harness2.platform import lmstudio


class _FakeModelHandler(BaseHTTPRequestHandler):
    """Minimal HTTP handler that returns a fixed model list."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(
            json.dumps({"data": [{"id": "a/b"}]}).encode("utf-8")
        )

    def log_message(self, format, *args) -> None:  # type: ignore[override]
        pass  # silence stderr noise during tests


@pytest.fixture()
def fake_server() -> str:
    """Start a thread-bound HTTP server on a random port and return it.

    The server is stopped when the fixture goes out of scope.
    """
    server = HTTPServer(("127.0.0.1", 0), _FakeModelHandler)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield url
    server.shutdown()


class TestListModelIds:
    """list_model_ids behaviour."""

    def test_returns_parsed_ids(self, fake_server: str):
        """A running endpoint returns the model IDs from its JSON."""
        result = lmstudio.list_model_ids(base_url=fake_server, timeout=2)
        assert result == ["a/b"]

    def test_returns_empty_on_failure(self):
        """Connection failure returns [] without raising."""
        result = lmstudio.list_model_ids(
            base_url="http://127.0.0.1:1", timeout=0.5
        )
        assert result == []

    def test_default_base_url(self, monkeypatch):
        """When base_url is None, config.LOCAL_BASE_URL is used."""
        import harness2.config as config

        monkeypatch.setattr(config, "LOCAL_BASE_URL", "http://127.0.0.1:9/v1")
        result = lmstudio.list_model_ids(timeout=0.5)
        assert result == []
        assert isinstance(result, list)

    def test_deduplicates(self, tmp_path: Path):
        """Duplicate IDs are deduplicated while preserving order."""
        # Create a server that returns duplicates
        class _DupHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        {"data": [{"id": "x"}, {"id": "x"}, {"id": "y"}]}
                    ).encode("utf-8")
                )

            def log_message(self, format, *args) -> None:  # type: ignore[override]
                pass

        server = HTTPServer(("127.0.0.1", 0), _DupHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            result = lmstudio.list_model_ids(
                base_url=f"http://127.0.0.1:{port}", timeout=2
            )
            assert result == ["x", "y"]
        finally:
            server.shutdown()


class TestSplitProvider:
    """split_provider behaviour."""

    def test_splits_on_first_slash(self):
        result = lmstudio.split_provider("lmstudio/lmstudio-community/qwen")
        assert result == ("lmstudio", "lmstudio-community/qwen")

    def test_no_slash_raises_valueerror(self):
        with pytest.raises(ValueError, match="'/"):
            lmstudio.split_provider("noslash")

    def test_single_slash(self):
        result = lmstudio.split_provider("a/b")
        assert result == ("a", "b")


class TestOpenCodeConfig:
    """opencode_config behaviour."""

    def test_produces_valid_json(self):
        result = lmstudio.opencode_config(["a/b", "c/d"])
        parsed = json.loads(result)
        assert parsed["$schema"] == "https://opencode.ai/config.json"
        assert "provider" in parsed
        assert "lmstudio" in parsed["provider"]

    def test_includes_models(self):
        result = lmstudio.opencode_config(["a/b", "c/d"])
        parsed = json.loads(result)
        models = parsed["provider"]["lmstudio"]["models"]
        assert models == {"a/b": {"name": "a/b"}, "c/d": {"name": "c/d"}}

    def test_includes_base_url(self):
        result = lmstudio.opencode_config(
            ["a/b"], base_url="http://custom:9999/v1"
        )
        parsed = json.loads(result)
        assert (
            parsed["provider"]["lmstudio"]["options"]["baseURL"]
            == "http://custom:9999/v1"
        )

    def test_empty_model_ids_raises_valueerror(self):
        with pytest.raises(ValueError, match="empty"):
            lmstudio.opencode_config([])

    def test_default_base_url(self):
        import harness2.config as config

        result = lmstudio.opencode_config(["a/b"])
        parsed = json.loads(result)
        assert (
            parsed["provider"]["lmstudio"]["options"]["baseURL"]
            == config.LOCAL_BASE_URL
        )

# Copyright 2026 Harness² macOS Adaptation Contributors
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

"""CLI-C: `harness2 check` / `setup` dependency checks and the LM Studio model-state lookup.

A small HTTP server stands in for LM Studio so the tests exercise the real request path.
"""

import json
import stat
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import harness2.config as config
from harness2.cli import check as check_cli
from harness2.cli import setup as setup_cli
from harness2.platform import deps, lmstudio

NATIVE = {
    "data": [
        {"id": "lmstudio-community/qwen3.6-35b-a3b-mlx", "state": "loaded"},
        {"id": "qwen3.8-27b-mlx", "state": "not-loaded"},
    ]
}
V1 = {"data": [{"id": "lmstudio-community/qwen3.6-35b-a3b-mlx"}, {"id": "qwen3.8-27b-mlx"}]}


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - http.server API
        body = {"/api/v0/models": NATIVE, "/v1/models": V1}.get(self.path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):  # keep test output quiet
        pass


@pytest.fixture
def lm_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def fake_opencode(tmp_path):
    path = tmp_path / "opencode"
    path.write_text("#!/bin/sh\necho 'opencode v9.9.9'\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


def test_python_range():
    assert deps.check_python((3, 13)).ok
    assert deps.check_python((3, 12)).ok
    assert not deps.check_python((3, 11)).ok
    assert not deps.check_python((3, 14)).ok


def test_opencode_missing_names_the_setting(tmp_path):
    c = deps.check_opencode(str(tmp_path / "nope"))
    assert not c.ok and "HARNESS2_OPENCODE_BIN" in c.detail


def test_opencode_found_reports_version(fake_opencode):
    c = deps.check_opencode(fake_opencode)
    assert c.ok and "opencode v9.9.9" in c.detail


def test_sandbox_check(tmp_path):
    assert not deps.check_sandbox(str(tmp_path / "sandbox-exec")).ok
    present = tmp_path / "sandbox-exec"
    present.write_text("")
    assert deps.check_sandbox(str(present)).ok


def test_lm_studio_unreachable_is_a_failure():
    c = deps.check_lm_studio("http://127.0.0.1:9/v1")
    assert not c.ok and "no server" in c.detail


def test_lm_studio_reports_loaded_models(lm_server):
    c = deps.check_lm_studio(lm_server)
    assert c.ok
    assert "lmstudio-community/qwen3.6-35b-a3b-mlx" in c.detail
    assert "qwen3.8-27b-mlx" not in c.detail.split("loaded:")[1]


def test_model_states_maps_ids_to_states(lm_server):
    assert lmstudio.model_states(lm_server) == {
        "lmstudio-community/qwen3.6-35b-a3b-mlx": "loaded",
        "qwen3.8-27b-mlx": "not-loaded",
    }
    assert lmstudio.model_states("http://127.0.0.1:9/v1") is None


def test_model_check_only_when_configured(lm_server, monkeypatch):
    monkeypatch.setattr(config, "IMPROVER_MODEL", "")
    assert deps.check_model(None, lm_server) is None
    assert deps.check_model("qwen3.8-27b-mlx", lm_server).ok
    assert not deps.check_model("not-a-model", lm_server).ok


def test_print_report_exit_codes(capsys):
    assert deps.print_report([deps.Check("a", True, "x")]) == 0
    assert deps.print_report([deps.Check("a", False, "x")]) == 1
    assert deps.print_report([deps.Check("a", False, "x", required=False)]) == 0
    out = capsys.readouterr().out
    assert "[FAIL] a: x" in out and "[warn] a: x" in out


@pytest.fixture
def healthy_env(monkeypatch, lm_server, fake_opencode):
    monkeypatch.setattr(config, "LOCAL_BASE_URL", lm_server)
    monkeypatch.setattr(config, "OPENCODE_BIN", fake_opencode)
    monkeypatch.setattr(config, "IMPROVER_MODEL", "")


def test_check_demo_passes_when_everything_is_present(healthy_env, capsys):
    assert check_cli.main(["--bench", "demo"]) == 0
    assert "[ok  ] lm-studio" in capsys.readouterr().out


def test_check_demo_fails_when_lm_studio_is_down(monkeypatch, fake_opencode, capsys):
    monkeypatch.setattr(config, "LOCAL_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(config, "OPENCODE_BIN", fake_opencode)
    monkeypatch.setattr(config, "IMPROVER_MODEL", "")
    assert check_cli.main(["--bench", "demo"]) == 1
    assert "[FAIL] lm-studio" in capsys.readouterr().out


def test_check_requires_dataset_for_upstream_bench(capsys):
    assert check_cli.main(["--bench", "lab"]) == 2
    assert "--dataset" in capsys.readouterr().err


def test_setup_demo_reports_dependencies(healthy_env):
    assert setup_cli.main(["demo"]) == 0


def test_setup_refuses_upstream_install(capsys):
    assert setup_cli.main(["lab"]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_setup_subset_only_applies_to_wb():
    with pytest.raises(SystemExit):
        setup_cli.main(["jb", "--subset", "web"])


@pytest.mark.parametrize("bench", ["demo", "jb"])
def test_setup_rejects_unsupported_substrate(bench, monkeypatch, capsys):
    def unexpected_checks(**kwargs):
        pytest.fail("invalid substrate must be rejected before dependency checks")

    monkeypatch.setattr(setup_cli.deps, "local_checks", unexpected_checks)
    assert setup_cli.main([bench, "--substrate", "cx"]) == 2
    assert "--substrate cx" in capsys.readouterr().err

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

"""Tests for the proposer permission boundary (PR-04) and its config builders."""

import json

import pytest

from harness2.core import sandbox
from harness2.core.proposer import Proposer
from harness2.core.spec import ChannelSpec

MODEL = "lmstudio-community/qwen3.6-35b-a3b-mlx"


def _proposer(model: str = MODEL) -> Proposer:
    return Proposer(ChannelSpec(kind="opencode", model=model))


def test_permission_block_confines_to_cwd(tmp_path):
    root = str(tmp_path.resolve())
    perm = sandbox.permission_block(tmp_path)
    assert perm["edit"] == "allow"
    assert perm["bash"] == "deny"
    assert perm["webfetch"] == "deny"
    assert perm["websearch"] == "deny"
    assert perm["external_directory"]["*"] == "deny"
    assert perm["external_directory"][root] == "allow"
    assert perm["external_directory"][f"{root}/**"] == "allow"


def test_sandbox_config_is_valid_json_with_provider_and_permission(tmp_path):
    cfg = json.loads(sandbox.sandbox_config(tmp_path, "http://127.0.0.1:1234/v1", [MODEL]))
    assert cfg["provider"]["lmstudio"]["options"]["baseURL"] == "http://127.0.0.1:1234/v1"
    assert MODEL in cfg["provider"]["lmstudio"]["models"]
    assert cfg["permission"]["bash"] == "deny"


def test_provider_block_requires_models():
    with pytest.raises(ValueError):
        sandbox.provider_block("http://x/v1", [])


def test_model_arg_keeps_full_lmstudio_id():
    assert _proposer()._model_arg() == f"lmstudio/{MODEL}"


def test_argv_has_no_dir_and_runs_standalone_auto():
    argv = _proposer()._opencode_argv("hi", opencode_bin="/bin/oc")
    assert "--dir" not in argv
    assert argv[0] == "/bin/oc"
    for flag in ("--standalone", "--auto"):
        assert flag in argv
    assert argv[argv.index("--format") + 1] == "json"
    assert argv[argv.index("--model") + 1] == f"lmstudio/{MODEL}"
    assert argv[-1] == "hi"


def test_argv_never_passes_variant_even_when_effort_set():
    # OpenCode v2.4.1 rejects --variant ("Unrecognized flag"); effort must not reach argv.
    p = Proposer(ChannelSpec(kind="opencode", model=MODEL, effort="high"))
    argv = p._opencode_argv("hi", opencode_bin="oc")
    assert "--variant" not in argv


def test_env_injects_config_and_confines_state(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENCODE_PERMISSION", '{"bash":"allow"}')
    cfg = sandbox.sandbox_config(tmp_path, "http://127.0.0.1:1234/v1", [MODEL])
    env = _proposer()._opencode_env(tmp_path, cfg)
    assert env["OPENCODE_CONFIG_CONTENT"] == cfg
    assert env["XDG_DATA_HOME"] == str(tmp_path / ".ocdata")
    assert env["XDG_STATE_HOME"] == str(tmp_path / ".ocstate")
    assert "OPENCODE_PERMISSION" not in env


def test_env_drops_host_secrets(tmp_path, monkeypatch):
    from harness2 import config

    secret = sorted(config.SCRUB_ENV)[0]
    monkeypatch.setenv(secret, "should-not-leak")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    env = _proposer()._opencode_env(tmp_path, "{}")
    assert secret not in env
    assert env["PATH"] == "/usr/bin:/bin"


# ---- OS-level write boundary (sandbox-exec) -------------------------------

import sys as _sys  # noqa: E402

import pytest as _pytest  # noqa: E402


def test_os_profile_denies_writes_except_work(tmp_path):
    prof = sandbox.os_profile(tmp_path)
    assert "(deny file-write*)" in prof
    assert f'(subpath "{tmp_path.resolve()}")' in prof


@_pytest.mark.skipif(_sys.platform != "darwin", reason="sandbox-exec is macOS only")
def test_os_wrap_argv_prefixes_sandbox_exec(tmp_path):
    argv = sandbox.os_wrap_argv(["oc", "run"], tmp_path)
    assert argv[0] == sandbox.SANDBOX_EXEC
    assert argv[1] == "-p"
    assert argv[3:] == ["oc", "run"]


def test_os_wrap_refuses_without_sandbox_exec(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(tmp_path / "missing"))
    with _pytest.raises(sandbox.SandboxUnavailable):
        sandbox.os_wrap_argv(["oc"], tmp_path)


def test_os_env_points_tmpdir_inside_work(tmp_path):
    env = sandbox.os_env({"PATH": "/bin"}, tmp_path)
    assert env["TMPDIR"] == str(tmp_path / ".tmp")
    assert (tmp_path / ".tmp").is_dir()
    assert env["PATH"] == "/bin"


@_pytest.mark.skipif(_sys.platform != "darwin", reason="sandbox-exec is macOS only")
def test_os_sandbox_blocks_outside_write_and_allows_inside(tmp_path):
    import subprocess

    work = tmp_path / "work"
    outside = tmp_path / "outside"
    work.mkdir()
    outside.mkdir()
    script = (
        f"echo in > {work}/in.txt && "
        f"echo out > {outside}/out.txt"
    )
    argv = sandbox.os_wrap_argv(["/bin/sh", "-c", script], work)
    p = subprocess.run(argv, capture_output=True, text=True)
    assert (work / "in.txt").exists()
    assert not (outside / "out.txt").exists()
    assert p.returncode != 0


def test_os_wrap_refuses_off_macos_even_if_sandbox_exec_exists(tmp_path, monkeypatch):
    # Off macOS the write boundary does not exist, so the proposer must refuse, not run.
    present = tmp_path / "sandbox-exec"
    present.write_text("")
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(present))
    monkeypatch.setattr(sandbox.sys, "platform", "win32")
    with _pytest.raises(sandbox.SandboxUnavailable, match="macOS only"):
        sandbox.os_wrap_argv(["oc"], tmp_path)

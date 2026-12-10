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

"""Solver launches are wrapped in the OS-level write boundary (sandbox-exec)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from harness2.core import sandbox


def test_wrap_solver_prefixes_sandbox_exec(tmp_path):
    argv, env = sandbox.wrap_solver(["python3", "-c", "pass"], tmp_path)
    assert argv[0] == sandbox.SANDBOX_EXEC
    assert argv[1] == "-p"
    assert argv[3:] == ["python3", "-c", "pass"]
    assert env["TMPDIR"] == str(tmp_path / ".tmp")
    assert (tmp_path / ".tmp").is_dir()


def test_wrap_solver_refuses_without_sandbox_exec(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(tmp_path / "missing-sandbox-exec"))
    with pytest.raises(sandbox.SandboxUnavailable):
        sandbox.wrap_solver(["python3", "-c", "pass"], tmp_path)


def test_wrap_solver_scrubs_secrets_but_keeps_basics(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    monkeypatch.setenv("LC_ALL", "C")
    _, env = sandbox.wrap_solver(["python3"], tmp_path)
    assert "OPENAI_API_KEY" not in env
    assert "AWS_SECRET_ACCESS_KEY" not in env
    assert env["LC_ALL"] == "C"
    assert "PATH" in env


def test_wrap_solver_passes_explicit_extra_env(tmp_path):
    _, env = sandbox.wrap_solver(["python3"], tmp_path, {"OPENCODE_CONFIG_CONTENT": "{}"})
    assert env["OPENCODE_CONFIG_CONTENT"] == "{}"


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
@pytest.mark.parametrize(
    "command",
    [
        ["/usr/bin/security", "find-generic-password", "-s", "harness2-no-such-item"],
        ["/usr/bin/open", "-g", "-W", "{app}"],
    ],
    ids=["keychain", "open-app"],
)
def test_solver_cannot_use_system_services(tmp_path, command):
    app = tmp_path / "Probe.app" / "Contents"
    (app / "MacOS").mkdir(parents=True)
    launched = tmp_path / "launched"
    probe = app / "MacOS" / "probe"
    probe.write_text(f"#!/bin/sh\ntouch '{launched}'\n", encoding="utf-8")
    probe.chmod(0o755)
    (app / "Info.plist").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>'
        "<key>CFBundleExecutable</key><string>probe</string>"
        "<key>CFBundleIdentifier</key><string>local.harness2.probe</string>"
        "<key>LSBackgroundOnly</key><true/></dict></plist>",
        encoding="utf-8",
    )
    work = tmp_path / "work"
    work.mkdir()
    argv, env = sandbox.wrap_solver([a.format(app=app.parent) for a in command], work)
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
    assert done.returncode != 0
    assert not launched.exists()
    if "security" in command[0]:
        # Without the sandbox it is a plain "not found"; here the keychain is out of reach.
        assert "SecKeychainSearchCreateFromAttributes" in done.stderr


def test_profile_quotes_paths(tmp_path):
    odd = tmp_path / 'a"b'
    assert 'a\\"b' in sandbox.solver_profile(odd)


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_read_preferences(tmp_path):
    command = ["/usr/bin/defaults", "read", "-g", "AppleLocale"]
    if subprocess.run(command, capture_output=True, timeout=30).returncode != 0:
        pytest.skip("this account has no AppleLocale preference to try to read")
    argv, env = sandbox.wrap_solver(command, tmp_path)
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
    assert done.returncode != 0
    assert not done.stdout.strip()


def test_profile_denies_every_service_lookup(tmp_path):
    profile = sandbox.solver_profile(tmp_path)
    assert "(deny mach-lookup)\n" in profile
    assert "(allow mach-lookup" not in profile


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_read_the_clipboard(tmp_path):
    # The rarely used "font" pasteboard; nothing is written, so the user's clipboard is safe.
    command = ["/usr/bin/pbpaste", "-pboard", "font"]
    if subprocess.run(command, capture_output=True, timeout=30).returncode != 0:
        pytest.skip("no pasteboard service in this session")
    argv, env = sandbox.wrap_solver(command, tmp_path)
    done = subprocess.run(argv, env=env, capture_output=True, timeout=30)
    assert done.returncode != 0
    assert not done.stdout

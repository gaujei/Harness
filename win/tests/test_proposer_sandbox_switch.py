"""HARNESS2_SANDBOX opt-in switch in proposer._run_child (WIN-SYNC-08). No real sandbox launched."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from harness2.core import proposer


def test_default_uses_plain_subprocess(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("HARNESS2_SANDBOX", raising=False)
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr(proposer.subprocess, "run", fake_run)
    p = proposer._run_child(["x"], tmp_path, {"A": "1"}, 5, "hello")
    assert p.stdout == "ok" and seen["input"] == "hello" and seen["timeout"] == 5


def test_off_value_is_direct(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("HARNESS2_SANDBOX", "off")
    monkeypatch.setattr(proposer.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", ""))
    assert proposer._run_child(["x"], tmp_path, {}, 5, "").returncode == 0


def test_appcontainer_routes_to_sandbox(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("HARNESS2_SANDBOX", "appcontainer")
    from harness2.core import sandbox_win

    calls = {}

    def fake_sandboxed(cmd, cwd, env, timeout, stdin_text=""):
        calls.update(cmd=cmd, cwd=cwd, timeout=timeout, stdin=stdin_text)
        return 0, "out", "err"

    monkeypatch.setattr(sandbox_win, "run_sandboxed", fake_sandboxed)
    p = proposer._run_child(["claude", "-p"], tmp_path, {}, 9, "mission")
    assert (p.returncode, p.stdout, p.stderr) == (0, "out", "err")
    assert calls["stdin"] == "mission" and calls["timeout"] == 9


def test_unknown_value_is_rejected(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("HARNESS2_SANDBOX", "yes")
    with pytest.raises(ValueError):
        proposer._run_child(["x"], tmp_path, {}, 5, "")

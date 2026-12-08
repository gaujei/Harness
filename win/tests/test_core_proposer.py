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

"""Tests for core/proposer.py (TEST-06).

Windows adaptation notes:
    - Tests cover Proposer, Reply, ProposerError classes.
    - Tests verify JSON parsing and stdout handling functions.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from harness2.core.proposer import (
    SYSTEM_ARG_MAX,
    Proposer,
    ProposerError,
    Reply,
    _call_fingerprint,
)


@pytest.fixture(autouse=True)
def test_guard_no_real_cli(monkeypatch):
    """Tests never run a real claude/bun/opencode: those names resolve to fake paths."""
    real_which = shutil.which
    fake = {
        "claude": "/nonexistent/fake/claude",
        "bun": "/nonexistent/fake/bun",
        "opencode": "/nonexistent/fake/opencode",
    }

    def which(name, *args, **kwargs):
        if name in fake:
            return fake[name]
        return real_which(name, *args, **kwargs)

    monkeypatch.setattr(shutil, "which", which)


class TestProposerError:
    """Test ProposerError exception."""

    def test_proposer_error_inherits_runtime_error(self):
        """ProposerError should inherit from RuntimeError."""
        assert issubclass(ProposerError, RuntimeError)

    def test_proposer_error_message(self):
        """ProposerError should store error message."""
        error = ProposerError("test error")
        assert str(error) == "test error"


class TestReply:
    """Test Reply dataclass."""

    def test_reply_creation(self):
        reply = Reply(label="r1", text="test response", ok=True, cost_usd=0.5)
        assert reply.text == "test response"
        assert reply.cost_usd == 0.5
        assert bool(reply) is True

    def test_reply_defaults(self):
        reply = Reply(label="r1", text="", ok=False)
        assert reply.cost_usd == 0.0
        assert reply.attempts == 0
        assert reply.audit is None
        assert bool(reply) is False


def _spec(model="test-model", kind="opencode"):
    from harness2.core.spec import ChannelSpec

    return ChannelSpec(kind=kind, model=model)


class TestProposer:
    """Test Proposer class."""

    def test_proposer_init(self):
        proposer = Proposer(_spec())
        assert proposer.spec.model == "test-model"
        assert proposer.attempts == 2

    def test_proposer_rejects_blank_model(self):
        with pytest.raises(ValueError):
            Proposer(_spec(model="  "))

    def test_env_differs_by_channel(self):
        assert "ANTHROPIC_MODEL" in Proposer(_spec(kind="claude_cli")).env()
        assert "ANTHROPIC_MODEL" not in Proposer(_spec()).env()


class TestHelperFunctions:
    """Test helper functions."""

    def test_parse_json_valid(self):
        from harness2.core.proposer import _parse_json

        assert _parse_json('{"key": "value"}')["key"] == "value"

    def test_parse_json_invalid(self):
        from harness2.core.proposer import _parse_json

        assert isinstance(_parse_json("not json"), dict)

    def test_strip_oc_banner_noop_without_banner(self):
        from harness2.core.proposer import _strip_oc_banner

        assert _strip_oc_banner("hello\nworld") == "hello\nworld"
        assert _strip_oc_banner("") == ""

    def test_strip_oc_banner_removes_migration_line(self):
        from harness2.core.proposer import _strip_oc_banner

        out = _strip_oc_banner("Database migration complete.\nanswer")
        assert "migration" not in out
        assert "answer" in out

    def test_opencode_stdout_plain_text(self):
        from harness2.core.proposer import _opencode_stdout

        assert _opencode_stdout("just text") == ("just text", "")

    def test_opencode_stdout_json_events(self):
        from harness2.core.proposer import _opencode_stdout

        lines = "\n".join(
            [
                '{"type": "text", "part": {"type": "text", "text": "hello"}}',
                '{"type": "error", "error": {"name": "Boom", "data": {"message": "bad"}}}',
            ]
        )
        text, err = _opencode_stdout(lines)
        assert text == "hello"
        assert err == "bad"


class TestHelpersAndEnv:
    """Cache, audit, harvest helpers and the scrubbed child environment (WIN-PROP task 1)."""

    def test_cached_hit_returns_reply(self, tmp_path):
        (tmp_path / "lbl.k1.response.md").write_text("answer", encoding="utf-8")
        r = Proposer(_spec(), audit_dir=tmp_path)._cached("lbl", "k1")
        assert r is not None
        assert r.ok and r.cached
        assert r.text == "answer"
        assert r.cost_usd == 0.0

    def test_cached_blank_is_miss(self, tmp_path):
        (tmp_path / "lbl.k1.response.md").write_text("  \n", encoding="utf-8")
        assert Proposer(_spec(), audit_dir=tmp_path)._cached("lbl", "k1") is None

    def test_cached_requires_workspace(self, tmp_path):
        (tmp_path / "lbl.k1.response.md").write_text("answer", encoding="utf-8")
        p = Proposer(_spec(), audit_dir=tmp_path)
        assert p._cached("lbl", "k1", require_workspace=True) is None

    def test_write_audit_files(self, tmp_path):
        p = Proposer(_spec(model="test-model"), audit_dir=tmp_path)
        r = Reply(
            label="lbl", text="out", ok=True, cost_usd=0.02, attempts=1, channel="opencode"
        )
        p._write_audit(r, "mission text", "system text", "k1")
        assert (tmp_path / "lbl.k1.mission.md").read_text(encoding="utf-8") == "mission text"
        assert (tmp_path / "lbl.k1.system.md").read_text(encoding="utf-8") == "system text"
        assert (tmp_path / "lbl.k1.response.md").read_text(encoding="utf-8") == "out"
        meta = json.loads((tmp_path / "lbl.k1.meta.json").read_text(encoding="utf-8"))
        assert meta["model"] == "test-model"
        assert meta["attempts"] == 1
        assert meta["cost_usd"] == 0.02

    def test_label_sanitized_no_escape(self, tmp_path):
        p = Proposer(_spec(), audit_dir=tmp_path)
        paths = p._paths("../evil name:中文", "k1")
        for key in ("mission", "system", "response", "meta", "workspace"):
            f = paths[key]
            assert f.parent == tmp_path
            assert "/" not in f.name and "\\" not in f.name
            assert re.fullmatch(r"[A-Za-z0-9_.\-]+", f.name)

    def test_harvest_copies_tree(self, tmp_path):
        audit = tmp_path / "audit"
        sess = tmp_path / "sess"
        (sess / "context" / "harness" / "sub").mkdir(parents=True)
        (sess / "context" / "harness" / "sub" / "a.txt").write_text("v1", encoding="utf-8")
        dest = Proposer(_spec(), audit_dir=audit)._harvest(sess, "context/harness", "lbl")
        assert dest == audit / "lbl.workspace"
        assert (dest / "sub" / "a.txt").read_text(encoding="utf-8") == "v1"

    def test_harvest_missing_returns_none(self, tmp_path):
        p = Proposer(_spec(), audit_dir=tmp_path / "audit")
        assert p._harvest(tmp_path / "sess", "context/none", "lbl") is None

    def test_env_claude_cli_strips_keys(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-value")
        monkeypatch.setenv("OPENAI_API_KEY", "test-key-value")
        env = Proposer(_spec(kind="claude_cli")).env()
        assert "ANTHROPIC_API_KEY" not in env
        assert "OPENAI_API_KEY" not in env

    def test_env_keeps_base_windows_vars(self, monkeypatch):
        for name, value in {
            "PATH": "C:\\bin",
            "SystemRoot": "C:\\Windows",
            "USERPROFILE": "C:\\Users\\t",
            "TEMP": "C:\\Temp",
        }.items():
            monkeypatch.setenv(name, value)
        for kind in ("claude_cli", "opencode"):
            # Windows env names are case-insensitive; compare upper-cased keys.
            env = {k.upper(): v for k, v in Proposer(_spec(kind=kind)).env().items()}
            assert env["PATH"] == "C:\\bin"
            assert env["SYSTEMROOT"] == "C:\\Windows"
            assert env["USERPROFILE"] == "C:\\Users\\t"
            assert env["TEMP"] == "C:\\Temp"

    def test_env_no_vertex_by_default(self, monkeypatch):
        monkeypatch.delenv("HARNESS2_VERTEX_PROJECT", raising=False)
        monkeypatch.delenv("CLAUDE_CODE_USE_VERTEX", raising=False)
        monkeypatch.delenv("ANTHROPIC_VERTEX_PROJECT_ID", raising=False)
        env = Proposer(_spec(kind="claude_cli")).env()
        assert "CLAUDE_CODE_USE_VERTEX" not in env
        assert "ANTHROPIC_VERTEX_PROJECT_ID" not in env

    def test_env_scrubs_token_and_api_key_patterns(self, monkeypatch):
        monkeypatch.setenv("FOO_API_KEY", "test-value")
        monkeypatch.setenv("BAR_SECRET", "test-value")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-value")
        monkeypatch.setenv("GITHUB_TOKEN", "test-value")
        named = [
            "SLACK_BOT_TOKEN",
            "SLACK_WEBHOOK_URL",
            "JIRA_API_TOKEN",
            "HARNESS2_BRIDGE_KEY",
            "ANTHROPIC_BEDROCK_BASE_URL",
            "CLAUDE_CODE_USE_BEDROCK",
        ]
        for name in named:
            monkeypatch.setenv(name, "test-value")
        env = Proposer(_spec()).env()
        assert "FOO_API_KEY" not in env
        assert "BAR_SECRET" not in env
        assert "ANTHROPIC_AUTH_TOKEN" not in env
        for name in named:
            assert name not in env, name
        assert env["GITHUB_TOKEN"] == "test-value"

    def test_env_non_claude_kind_keeps_its_provider_key(self, monkeypatch):
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test-value")
        monkeypatch.setenv("OPENAI_API_KEY", "test-value")
        monkeypatch.setenv("GOOGLE_API_KEY", "test-value")
        env = Proposer(_spec(model="anthropic/test-model", kind="opencode")).env()
        assert env["ANTHROPIC_API_KEY"] == "test-value"
        assert "OPENAI_API_KEY" not in env
        assert "GOOGLE_API_KEY" not in env


import pytest


class _Fake:
    """Stands in for `_claude_cli`: returns scripted (text, cost, err) or raises a scripted error.

    The last step repeats once the list runs out. `on_call` runs with the session cwd first.
    """

    def __init__(self, *steps, on_call=None):
        self.steps = list(steps)
        self.on_call = on_call
        self.calls: list[dict] = []

    def __call__(self, cwd, mission, system, wall):
        self.calls.append({"cwd": Path(cwd), "mission": mission, "system": system, "wall": wall})
        if self.on_call:
            self.on_call(Path(cwd))
        step = self.steps[min(len(self.calls), len(self.steps)) - 1]
        if isinstance(step, BaseException):
            raise step
        return step


def _make(monkeypatch, fake, *, sleeps=None, **kwargs):
    """A claude_cli Proposer whose backend is `fake` and whose sleep is recorded, not real."""
    sleep = sleeps.append if sleeps is not None else (lambda _s: None)
    p = Proposer(_spec(kind="claude_cli"), _sleep=sleep, **kwargs)
    monkeypatch.setattr(p, "_claude_cli", fake)
    return p


class TestCallLoop:
    """Proposer.call(): cache, retry, backend, harvest, cleanup, audit (WIN-PROP task 2)."""

    def test_call_success_first_try(self, monkeypatch):
        fake = _Fake(("hi", 0.01, ""))
        p = _make(monkeypatch, fake)
        r = p.call("mission", None, "lbl")
        assert r.ok and r.text == "hi"
        assert r.attempts == 1
        assert r.cost_usd == 0.01
        assert len(p._calls) == 1

    def test_call_uses_cache(self, monkeypatch, tmp_path):
        fake = _Fake(("first", 0.01, ""))
        p = _make(monkeypatch, fake, audit_dir=tmp_path)
        p.call("mission", None, "lbl")
        r = p.call("mission", None, "lbl")
        assert r.cached and r.text == "first"
        assert len(fake.calls) == 1

    def test_call_retries_then_succeeds(self, monkeypatch):
        fake = _Fake(("", 0.0, "empty"), ("", 0.0, ""), ("ok", 0.02, ""))
        sleeps: list[float] = []
        p = _make(monkeypatch, fake, sleeps=sleeps, attempts=3)
        r = p.call("mission", None, "lbl")
        assert r.ok and r.attempts == 3
        assert sleeps == [10, 20]

    def test_call_timeout_raises(self, monkeypatch, tmp_path):
        fake = _Fake(subprocess.TimeoutExpired(cmd="claude", timeout=5))
        p = _make(monkeypatch, fake, attempts=2, audit_dir=tmp_path)
        with pytest.raises(ProposerError, match="timeout after") as info:
            p.call("mission", None, "lbl", timeout=5)
        assert info.value.attempts == 2
        metas = list(tmp_path.glob("*.meta.json"))
        assert len(metas) == 1
        assert json.loads(metas[0].read_text(encoding="utf-8"))["ok"] is False

    def test_call_generic_exception_recorded(self, monkeypatch):
        fake = _Fake(ValueError("boom"))
        p = _make(monkeypatch, fake)
        with pytest.raises(ProposerError, match="ValueError"):
            p.call("mission", None, "lbl")

    def test_call_harvest(self, monkeypatch, tmp_path):
        def write_tree(cwd):
            tree = cwd / "context" / "harness"
            tree.mkdir(parents=True)
            (tree / "a.txt").write_text("edited", encoding="utf-8")

        fake = _Fake(("done", 0.0, ""), on_call=write_tree)
        audit = tmp_path / "audit"
        p = _make(monkeypatch, fake, audit_dir=audit)
        r = p.call("mission", None, "lbl", harvest="context/harness")
        assert r.workspace is not None
        assert r.workspace.parent == audit
        assert r.workspace.name.endswith(".workspace")
        assert (r.workspace / "a.txt").read_text(encoding="utf-8") == "edited"

    def test_call_harvest_missing_drops_stale(self, monkeypatch, tmp_path):
        audit = tmp_path / "audit"
        audit.mkdir()
        key = _call_fingerprint("lbl", "mission", "", None)
        stale = audit / f"lbl.{key}.workspace"
        stale.mkdir()
        (stale / "old.txt").write_text("stale", encoding="utf-8")
        fake = _Fake(("done", 0.0, ""))
        p = _make(monkeypatch, fake, audit_dir=audit)
        r = p.call("mission", None, "lbl", harvest="context/harness")
        assert r.ok and r.workspace is None
        assert not stale.exists()

    def test_call_cleans_tmpdir(self, monkeypatch):
        made: list[Path] = []
        real_mkdtemp = tempfile.mkdtemp

        def recording_mkdtemp(*args, **kwargs):
            d = real_mkdtemp(*args, **kwargs)
            made.append(Path(d))
            return d

        monkeypatch.setattr(tempfile, "mkdtemp", recording_mkdtemp)
        _make(monkeypatch, _Fake(("ok", 0.0, ""))).call("mission", None, "lbl")
        failing = _make(monkeypatch, _Fake(RuntimeError("x")))
        with pytest.raises(ProposerError):
            failing.call("mission", None, "lbl")
        session_dirs = [d for d in made if d.name.startswith("harness2-prop-")]
        assert len(session_dirs) >= 3
        assert not any(d.exists() for d in session_dirs)

    def test_call_copies_context(self, monkeypatch, tmp_path):
        ctx = tmp_path / "ctx"
        (ctx / "sub").mkdir(parents=True)
        (ctx / "a.txt").write_text("alpha", encoding="utf-8")
        (ctx / "sub" / "b.txt").write_text("beta", encoding="utf-8")
        seen: dict[str, str] = {}

        def check(cwd):
            seen["a"] = (cwd / "context" / "a.txt").read_text(encoding="utf-8")
            seen["b"] = (cwd / "context" / "sub" / "b.txt").read_text(encoding="utf-8")

        fake = _Fake(("ok", 0.0, ""), on_call=check)
        _make(monkeypatch, fake).call("mission", ctx, "lbl")
        assert seen == {"a": "alpha", "b": "beta"}

    def test_call_bad_context_dir_ignored(self, monkeypatch, tmp_path):
        plain_file = tmp_path / "plain.txt"
        plain_file.write_text("x", encoding="utf-8")
        context_seen: list[bool] = []
        fake = _Fake(("ok", 0.0, ""), on_call=lambda cwd: context_seen.append((cwd / "context").exists()))
        p = _make(monkeypatch, fake)
        for bad in (tmp_path / "missing", plain_file):
            r = p.call("mission", bad, "lbl")
            assert r.ok
        assert len(fake.calls) == 2
        assert context_seen == [False, False]


FIXTURES = Path(__file__).parent / "fixtures"
FAKE_PY = FIXTURES / "fake_claude.py"
FAKE_CMD = FIXTURES / "fake_claude.cmd"
OK_JSON = '{"result":"ok","total_cost_usd":0.02,"subtype":"success"}'


def _make_posix_launcher(path: Path, script: Path) -> Path:
    """Run the fake with this test's Python, passing argv and stdin through."""
    python = shlex.quote(sys.executable)
    script_arg = shlex.quote(str(script))
    path.write_bytes(f'#!/bin/sh\nexec {python} {script_arg} "$@"\n'.encode("utf-8"))
    path.chmod(0o700)
    return path


class _FakeCli:
    """Points `claude` at a fake CLI, records every subprocess command, and reads what it got."""

    def __init__(self, monkeypatch, tmp_path):
        self._monkeypatch = monkeypatch
        self._which = shutil.which  # already the guard's version
        self.cmds: list[list[str]] = []
        self.record_file = tmp_path / "fake_record.json"
        monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(self.record_file))
        # fake_claude.cmd calls `python`; make that resolve to this interpreter in any shell.
        monkeypatch.setenv(
            "PATH", os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
        )
        for name in ("FAKE_CLAUDE_STDOUT", "FAKE_CLAUDE_STDERR", "FAKE_CLAUDE_RC", "FAKE_CLAUDE_SLEEP"):
            monkeypatch.delenv(name, raising=False)
        real_run = subprocess.run

        def spy(cmd, *args, **kwargs):
            self.cmds.append(list(cmd))
            # A .py cli cannot be exec'd directly on Windows; run it through this interpreter.
            if str(cmd[0]).lower().endswith(".py"):
                cmd = [sys.executable, *cmd]
            return real_run(cmd, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", spy)

    def use(self, path):
        which = self._which

        def fake_which(name, *args, **kwargs):
            return str(path) if name == "claude" else which(name, *args, **kwargs)

        self._monkeypatch.setattr(shutil, "which", fake_which)

    def set(self, **env):
        names = {"stdout": "STDOUT", "stderr": "STDERR", "rc": "RC", "sleep": "SLEEP"}
        for key, value in env.items():
            self._monkeypatch.setenv(f"FAKE_CLAUDE_{names[key]}", str(value))

    def record(self) -> dict:
        return json.loads(self.record_file.read_text(encoding="utf-8"))


@pytest.fixture
def fake_cli(monkeypatch, tmp_path):
    return _FakeCli(monkeypatch, tmp_path)


@pytest.fixture
def fake_claude_shim(tmp_path):
    if os.name == "nt":
        return FAKE_CMD
    # Keep the .cmd suffix so the proposer still uses the shim's stdin path.
    return _make_posix_launcher(tmp_path / FAKE_CMD.name, FAKE_PY)


def _cli_spec(**kwargs):
    from harness2.core.spec import ChannelSpec

    return ChannelSpec(kind="claude_cli", model="test-model", **kwargs)


class TestClaudeCli:
    """Proposer._claude_cli backend, Windows form (WIN-PROP task 3). Only fake CLIs run."""

    def test_claude_cli_success(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout=OK_JSON)
        out = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert out == ("ok", 0.02, "")

    def test_claude_cli_no_skip_permissions_by_default(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout=OK_JSON)
        Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        cmd = fake_cli.cmds[-1]
        assert "--dangerously-skip-permissions" not in cmd
        assert "-p" in cmd
        assert cmd[cmd.index("--output-format") + 1] == "json"
        assert "--effort" in cmd

    def test_claude_cli_skip_permissions_opt_in(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout=OK_JSON)
        audit = tmp_path / "audit"
        p = Proposer(_cli_spec(skip_permissions=True), audit_dir=audit)
        p.call("mission", None, "lbl")
        assert "--dangerously-skip-permissions" in fake_cli.cmds[-1]
        meta = json.loads(next(audit.glob("*.meta.json")).read_text(encoding="utf-8"))
        assert meta["skip_permissions"] is True

    def test_claude_cli_error_payload(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout='{"is_error":true,"subtype":"error_max_turns","result":"x"}')
        text, _cost, err = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert text == ""
        assert "error_max_turns" in err

    def test_claude_cli_bad_json_rc1(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout="not json", stderr="tail-of-stderr", rc=1)
        text, _cost, err = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert text == ""
        assert "rc=1" in err
        assert "tail-of-stderr" in err

    def test_claude_cli_long_system_goes_to_stdin(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)  # not a .cmd: only the length rule applies
        fake_cli.set(stdout=OK_JSON)
        system = "S" * (SYSTEM_ARG_MAX + 1)
        Proposer(_cli_spec())._claude_cli(tmp_path, "MISSION-BODY", system, 30)
        stdin = fake_cli.record()["stdin"]
        assert stdin.startswith("# SYSTEM INSTRUCTIONS")
        assert stdin.endswith("MISSION-BODY")
        cmd = fake_cli.cmds[-1]
        assert cmd[cmd.index("--append-system-prompt") + 1] == (
            "Follow the SYSTEM INSTRUCTIONS block at the top of the message."
        )
        assert not any(system in arg for arg in cmd)

    def test_claude_cli_mission_not_in_argv(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout=OK_JSON)
        mission = 'say " & del * `x` %PATH%'
        Proposer(_cli_spec())._claude_cli(tmp_path, mission, "", 30)
        assert not any(mission in arg or "del *" in arg for arg in fake_cli.cmds[-1])
        assert fake_cli.record()["stdin"] == mission

    def test_claude_cli_timeout_propagates(self, fake_cli, tmp_path):
        fake_cli.use(FAKE_PY)
        fake_cli.set(stdout=OK_JSON, sleep=5)
        with pytest.raises(subprocess.TimeoutExpired):
            Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 1)

    def test_claude_cli_resolves_cmd_shim(self, fake_cli, fake_claude_shim, tmp_path):
        fake_cli.use(fake_claude_shim)
        fake_cli.set(stdout=OK_JSON)
        out = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert out == ("ok", 0.02, "")
        assert fake_cli.cmds[-1][0].lower().endswith(".cmd")

    def test_claude_cli_system_not_in_argv_on_cmd_shim(self, fake_cli, fake_claude_shim, tmp_path):
        fake_cli.use(fake_claude_shim)
        fake_cli.set(stdout=OK_JSON)
        system = 'rules" & echo pwned > marker.txt\n%PATH% line two'
        mission = "do it"
        Proposer(_cli_spec())._claude_cli(tmp_path, mission, system, 30)
        cmd = fake_cli.cmds[-1]
        assert cmd[cmd.index("--append-system-prompt") + 1] == (
            "Follow the SYSTEM INSTRUCTIONS block at the top of the message."
        )
        for arg in cmd:
            assert "pwned" not in arg and "marker" not in arg and "%PATH%" not in arg
        rec = fake_cli.record()
        assert rec["stdin"] == f"# SYSTEM INSTRUCTIONS\n\n{system}\n\n# END\n\n{mission}"
        assert not any("pwned" in arg for arg in rec["argv"])
        assert not (tmp_path / "marker.txt").exists()


FAKE_BUN_CMD = FIXTURES / "fake_bun.cmd"


class _FakeBun:
    """Points HARNESS2_BUN_PATH at the fake bun and reads back what it was given."""

    def __init__(self, monkeypatch, tmp_path):
        self._monkeypatch = monkeypatch
        self.record_file = tmp_path / "fake_bun_record.json"
        monkeypatch.setenv("FAKE_BUN_RECORD", str(self.record_file))
        # fake_bun.cmd calls `python`; make that resolve to this interpreter in any shell.
        monkeypatch.setenv(
            "PATH", os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
        )
        for name in ("ANSWER", "STDOUT", "STDERR", "RC", "SLEEP"):
            monkeypatch.delenv(f"FAKE_BUN_{name}", raising=False)
        bun = FAKE_BUN_CMD
        if os.name != "nt":
            bun = _make_posix_launcher(tmp_path / "fake_bun", FIXTURES / "fake_bun.py")
        monkeypatch.setenv("HARNESS2_BUN_PATH", str(bun))

    def set(self, **env):
        names = {"answer": "ANSWER", "stdout": "STDOUT", "stderr": "STDERR", "rc": "RC", "sleep": "SLEEP"}
        for key, value in env.items():
            self._monkeypatch.setenv(f"FAKE_BUN_{names[key]}", str(value))

    def record(self) -> dict:
        return json.loads(self.record_file.read_text(encoding="utf-8"))


def _make_checkout(root: Path) -> Path:
    (root / "packages" / "opencode" / "src").mkdir(parents=True)
    (root / "packages" / "opencode" / "src" / "index.ts").write_text("// fake\n", encoding="utf-8")
    return root


@pytest.fixture
def fake_bun(monkeypatch, tmp_path):
    monkeypatch.setenv("HARNESS2_OPENCODE_DIR", str(_make_checkout(tmp_path / "oc")))
    return _FakeBun(monkeypatch, tmp_path)


def _oc_spec(**kwargs):
    from harness2.core.spec import ChannelSpec

    return ChannelSpec(kind="opencode", model="openai/test-model", **kwargs)


def _work_dir(tmp_path: Path) -> Path:
    """A session directory whose path has a space and (on Windows) backslashes."""
    d = tmp_path / "work dir" / "session 1"
    d.mkdir(parents=True)
    return d


class TestOpenCode:
    """Proposer._opencode backend, Windows form (WIN-PROP task 4). Only fake bun runs."""

    def test_opencode_reads_answer_file(self, fake_bun, tmp_path):
        fake_bun.set(answer="ans")
        cwd = _work_dir(tmp_path)
        assert Proposer(_oc_spec())._opencode(cwd, "mission", "", 30) == ("ans", 0.0, "")

    def test_opencode_falls_back_to_stdout(self, fake_bun, tmp_path):
        event = '{"type":"text","part":{"type":"text","text":"from stdout"}}'
        fake_bun.set(stdout=event)
        cwd = _work_dir(tmp_path)
        assert Proposer(_oc_spec())._opencode(cwd, "mission", "", 30) == ("from stdout", 0.0, "")

    def test_opencode_missing_checkout_message(self, monkeypatch, fake_bun, tmp_path):
        empty = tmp_path / "no_checkout"
        empty.mkdir()
        monkeypatch.setenv("HARNESS2_OPENCODE_DIR", str(empty))
        with pytest.raises(FileNotFoundError) as info:
            Proposer(_oc_spec())._opencode(_work_dir(tmp_path), "mission", "", 30)
        assert str(empty) in str(info.value)
        assert "HARNESS2_OPENCODE_DIR" in str(info.value)

    def test_opencode_missing_bun_message(self, monkeypatch, fake_bun, tmp_path):
        monkeypatch.setenv("HARNESS2_BUN_PATH", str(tmp_path / "nope" / "bun.exe"))
        with pytest.raises(FileNotFoundError) as info:
            Proposer(_oc_spec())._opencode(_work_dir(tmp_path), "mission", "", 30)
        assert "HARNESS2_BUN_PATH" in str(info.value)

    def test_opencode_failure_err(self, fake_bun, tmp_path):
        fake_bun.set(rc=1)
        text, cost, err = Proposer(_oc_spec())._opencode(_work_dir(tmp_path), "mission", "", 30)
        assert text == ""
        assert cost == 0.0
        assert "rc=1" in err

    def test_opencode_writes_mission_and_config(self, fake_bun, tmp_path):
        fake_bun.set(answer="a")
        cwd = _work_dir(tmp_path)
        Proposer(_oc_spec(steps=7))._opencode(cwd, "MISSION TEXT", "SYS", 30)
        assert (cwd / "MISSION.md").read_text(encoding="utf-8") == "SYS\n\n---\n\nMISSION TEXT"
        config = json.loads((cwd / "opencode.json").read_text(encoding="utf-8"))
        assert config == {"agent": {"build": {"steps": 7}}}

    def test_opencode_permission_json_windows_path(self, fake_bun, tmp_path):
        fake_bun.set(answer="a")
        cwd = _work_dir(tmp_path)
        Proposer(_oc_spec())._opencode(cwd, "mission", "", 30)
        raw = fake_bun.record()["env"]["OPENCODE_PERMISSION"]
        posix = cwd.as_posix()
        assert json.loads(raw) == {
            "external_directory": {"*": "deny", posix: "allow", f"{posix}/**": "allow"}
        }
        assert "\\" not in raw

    def test_opencode_mission_not_in_argv(self, fake_bun, tmp_path):
        fake_bun.set(answer="a")
        cwd = _work_dir(tmp_path)
        mission = 'boss says " & del * %PATH% `whoami`'
        Proposer(_oc_spec())._opencode(cwd, mission, "", 30)
        assert mission in (cwd / "MISSION.md").read_text(encoding="utf-8")
        joined = " ".join(fake_bun.record()["argv"])
        for piece in ("& del", "%PATH%", "whoami", "boss"):
            assert piece not in joined


# D-11: HARNESS2_CLAUDE_PATH selects the claude executable (WIN-FIX-D11). Only fake CLIs run.

_CLAUDE_ENV = "HARNESS2_CLAUDE_PATH"


def _cli_proposer(**kwargs):
    return Proposer(_cli_spec(), attempts=1, **kwargs)


def test_claude_path_env_used(monkeypatch, fake_cli, tmp_path):
    from harness2.core.proposer import _claude_path

    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    monkeypatch.setenv(_CLAUDE_ENV, str(FAKE_PY))
    fake_cli.set(stdout=OK_JSON)
    assert _claude_path() == str(FAKE_PY)
    _cli_proposer()._claude_cli(tmp_path, "mission", "", 30)
    assert fake_cli.cmds[-1][0] == str(FAKE_PY)


def test_claude_path_falls_back_to_which(monkeypatch, fake_cli, tmp_path):
    from harness2.core.proposer import _claude_path

    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    fake_cli.use(FAKE_PY)
    fake_cli.set(stdout=OK_JSON)
    assert _claude_path() == str(FAKE_PY)
    _cli_proposer()._claude_cli(tmp_path, "mission", "", 30)
    assert fake_cli.cmds[-1][0] == str(FAKE_PY)


def test_claude_path_env_missing_file_error(monkeypatch, fake_cli, tmp_path):
    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    missing = str(tmp_path / "nope" / "claude.exe")
    monkeypatch.setenv(_CLAUDE_ENV, missing)
    with pytest.raises(ProposerError) as info:
        _cli_proposer().call("mission", None, "lbl")
    assert _CLAUDE_ENV in str(info.value)
    assert missing in str(info.value)
    assert fake_cli.cmds == []


def test_claude_path_env_directory_error(monkeypatch, fake_cli, tmp_path):
    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    folder = tmp_path / "claude_dir"
    folder.mkdir()
    monkeypatch.setenv(_CLAUDE_ENV, str(folder))
    with pytest.raises(ProposerError) as info:
        _cli_proposer().call("mission", None, "lbl")
    assert _CLAUDE_ENV in str(info.value)
    assert str(folder) in str(info.value)
    assert fake_cli.cmds == []


def test_claude_path_env_blank_ignored(monkeypatch, fake_cli, tmp_path):
    from harness2.core.proposer import _claude_path

    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    monkeypatch.setenv(_CLAUDE_ENV, "   ")
    fake_cli.use(FAKE_PY)
    fake_cli.set(stdout=OK_JSON)
    assert _claude_path() == str(FAKE_PY)
    _cli_proposer()._claude_cli(tmp_path, "mission", "", 30)
    assert fake_cli.cmds[-1][0] == str(FAKE_PY)


@pytest.mark.parametrize("ext", [".cmd", ".bat"])
def test_claude_path_env_cmd_shim_still_stdin(monkeypatch, fake_cli, tmp_path, ext):
    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    shim = tmp_path / f"claude{ext}"
    if os.name == "nt":
        shutil.copyfile(FAKE_CMD, shim)
        shutil.copyfile(FAKE_PY, tmp_path / FAKE_PY.name)
    else:
        _make_posix_launcher(shim, FAKE_PY)
    monkeypatch.setenv(_CLAUDE_ENV, str(shim))
    fake_cli.set(stdout=OK_JSON)
    system = 'rules" & echo pwned > marker.txt\n%PATH% line two'
    mission = "do it"
    out = _cli_proposer()._claude_cli(tmp_path, mission, system, 30)
    assert out == ("ok", 0.02, "")
    cmd = fake_cli.cmds[-1]
    assert cmd[0] == str(shim)
    assert cmd[cmd.index("--append-system-prompt") + 1] == (
        "Follow the SYSTEM INSTRUCTIONS block at the top of the message."
    )
    for arg in cmd:
        assert "pwned" not in arg and "%PATH%" not in arg
    rec = fake_cli.record()
    assert rec["stdin"] == f"# SYSTEM INSTRUCTIONS\n\n{system}\n\n# END\n\n{mission}"
    assert not (tmp_path / "marker.txt").exists()


def test_claude_path_env_quoted_value(monkeypatch, fake_cli, tmp_path):
    from harness2.core.proposer import _claude_path

    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    monkeypatch.setenv(_CLAUDE_ENV, f'  "{FAKE_PY}"  ')
    fake_cli.set(stdout=OK_JSON)
    assert _claude_path() == str(FAKE_PY)
    _cli_proposer()._claude_cli(tmp_path, "mission", "", 30)
    assert fake_cli.cmds[-1][0] == str(FAKE_PY)


def test_claude_path_env_path_with_spaces(monkeypatch, fake_cli, tmp_path):
    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    folder = tmp_path / "with space" / "bin dir"
    folder.mkdir(parents=True)
    spaced = folder / "fake claude.py"
    shutil.copy(FAKE_PY, spaced)
    monkeypatch.setenv(_CLAUDE_ENV, str(spaced))
    fake_cli.set(stdout=OK_JSON)
    _cli_proposer()._claude_cli(tmp_path, "mission", "", 30)
    cmd = fake_cli.cmds[-1]
    assert cmd[0] == str(spaced)
    assert " " in cmd[0]


def test_claude_path_env_keeps_scrub_and_no_shell(monkeypatch, fake_cli, tmp_path):
    monkeypatch.delenv(_CLAUDE_ENV, raising=False)
    monkeypatch.setenv(_CLAUDE_ENV, str(FAKE_PY))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-value")
    monkeypatch.setenv("OPENAI_API_KEY", "test-value")
    fake_cli.set(stdout=OK_JSON)
    seen_kwargs: list[dict] = []
    seen_cmds: list[object] = []
    inner_run = subprocess.run

    def kwargs_spy(cmd, *args, **kwargs):
        seen_cmds.append(cmd)
        seen_kwargs.append(kwargs)
        return inner_run(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", kwargs_spy)
    _cli_proposer()._claude_cli(tmp_path, "mission", "", 30)
    assert isinstance(seen_cmds[-1], list)
    assert seen_kwargs[-1].get("shell") is not True
    env = seen_kwargs[-1]["env"]
    assert "ANTHROPIC_API_KEY" not in env
    assert "OPENAI_API_KEY" not in env

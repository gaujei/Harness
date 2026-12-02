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
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from harness2.core.proposer import Proposer, ProposerError, Reply, _call_fingerprint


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
        env = Proposer(_spec()).env()
        assert "FOO_API_KEY" not in env
        assert "BAR_SECRET" not in env
        assert "ANTHROPIC_AUTH_TOKEN" not in env
        assert env["GITHUB_TOKEN"] == "test-value"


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

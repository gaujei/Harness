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

"""Tests for core/proposer.py (TEST-06).

macOS adaptation notes:
    - Tests cover Proposer, Reply, ProposerError classes.
    - Tests verify JSON parsing and stdout handling functions.
"""

import json
import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from harness2.core import proposer as proposer_module
from harness2.core.proposer import SYSTEM_ARG_MAX, Proposer, ProposerError, Reply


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


def _spec(model="test-model", kind="opencode", **kwargs):
    from harness2.core.spec import ChannelSpec

    return ChannelSpec(kind=kind, model=model, **kwargs)


@pytest.fixture
def fake_opencode_bin(fake_opencode_bin, monkeypatch):
    """Run the fake's reply modes without a loopback server or detached children."""
    def wrap_fake(argv, cwd, *, program, **kwargs):
        assert program == argv[4] == fake_opencode_bin
        return argv

    monkeypatch.setattr(proposer_module.opencode_server, "free_port", lambda: 47800)
    monkeypatch.setattr(
        proposer_module.opencode_server, "LAUNCH", 'exec "$1" run --model "$3" --format json "$4"'
    )
    # These reply tests run in hosts that prohibit nested sandboxes and process listings.
    monkeypatch.setattr(proposer_module.sandbox, "os_wrap_argv", wrap_fake)
    monkeypatch.setattr(proposer_module.sandbox, "kill_leftovers", lambda cwd: 0)
    monkeypatch.setattr(proposer_module, "_token_pids", lambda token, timeout: [])
    return fake_opencode_bin


class TestProposer:
    """Test Proposer class."""

    def test_proposer_init(self):
        proposer = Proposer(_spec())
        assert proposer.spec.model == "test-model"
        assert proposer.attempts == 2

    def test_proposer_rejects_blank_model(self):
        with pytest.raises(ValueError):
            Proposer(_spec(model="  "))

    def test_env_no_vertex_variables(self):
        """env() must not contain any Google Cloud / Vertex keys (PR-07)."""
        for kind in ("opencode", "claude_cli"):
            keys = Proposer(_spec(kind=kind)).env().keys()
            assert "GOOGLE_VERTEX_PROJECT" not in keys
            assert "GOOGLE_VERTEX_LOCATION" not in keys
            assert "VERTEXAI_LOCATION" not in keys

    def test_proposer_call_model_not_served(self, tmp_path, monkeypatch):
        """call() raises ProposerError when the model is not served."""
        proposer = Proposer(_spec(model="unknown-model"))

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return ["other-model"]

        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        with pytest.raises(ProposerError) as exc_info:
            proposer.call("test mission", tmp_path, "label")

        assert "not served at" in str(exc_info.value)

    def test_call_success(self, tmp_path, fake_opencode_bin, monkeypatch):
        """ok_file mode returns a Reply with ok=True, text=FAKE_OC_ANSWER, attempts=1."""
        import os

        proposer = Proposer(_spec())

        from harness2.config import OPENCODE_BIN
        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "ok_file"
        os.environ["FAKE_OC_ANSWER"] = "FAKE_OC_ANSWER"

        try:
            r = proposer.call("write hello.txt", tmp_path, "label")
        finally:
            os.environ.pop("FAKE_OC_MODE", None)
            os.environ.pop("FAKE_OC_ANSWER", None)

        assert r.ok is True
        assert r.text == "FAKE_OC_ANSWER"
        assert r.attempts == 1

    def test_call_empty_then_fail(self, tmp_path, fake_opencode_bin, monkeypatch):
        """empty mode raises ProposerError after 2 attempts with attempts==2."""
        import os

        proposer = Proposer(_spec())

        from harness2.config import OPENCODE_BIN
        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "empty"

        def _noop_sleep(*args, **kw):
            pass

        monkeypatch.setattr("time.sleep", _noop_sleep)

        try:
            with pytest.raises(ProposerError) as exc_info:
                proposer.call("write hello.txt", tmp_path, "label")

            assert exc_info.value.attempts == 2
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

    def test_call_timeout(self, tmp_path, fake_opencode_bin, monkeypatch):
        """sleep mode with timeout=1 raises ProposerError whose message contains 'timeout'."""
        import os

        proposer = Proposer(_spec())

        from harness2.config import OPENCODE_BIN
        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "sleep"

        try:
            with pytest.raises(ProposerError) as exc_info:
                proposer.call("write hello.txt", tmp_path, "label", timeout=1)

            assert "timeout" in str(exc_info.value)
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

    def test_call_cache(self, tmp_path, fake_opencode_bin, monkeypatch):
        """Second identical call returns cached=True and does not start a subprocess."""
        import os

        # Create a separate context directory so that audit_dir (inside tmp_path)
        # does not change the _call_fingerprint between calls.
        ctx = tmp_path / "ctx"
        ctx.mkdir()
        (ctx / "input.txt").write_text("x", encoding="utf-8")

        monkeypatch.setenv("FAKE_OC_MODE", "record")
        monkeypatch.setenv("FAKE_OC_ANSWER", "cached answer")

        call_count = 0
        run_contained = proposer_module._run_contained

        def _counting_run(*args, **kw):
            nonlocal call_count
            call_count += 1
            return run_contained(*args, **kw)

        monkeypatch.setattr(proposer_module, "_run_contained", _counting_run)

        try:
            # First call: should run the subprocess (counter becomes 1)
            proposer = Proposer(_spec(), audit_dir=tmp_path / "audit")

            from harness2.config import OPENCODE_BIN
            from harness2.platform import lmstudio

            def _fake_list(*args, **kw):
                return [proposer.spec.model]

            monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
            monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

            r1 = proposer.call("write hello.txt", ctx, "cache_label")
            assert r1.ok is True
            assert r1.cached is False

            # Second call: should return cached, no new subprocess (counter stays 1)
            r2 = Proposer(_spec(), audit_dir=tmp_path / "audit").call(
                "write hello.txt", ctx, "cache_label"
            )
            assert r2.ok is True
            assert r2.cached is True

            # Verify only one subprocess was started
            assert call_count == 1
        finally:
            monkeypatch.delenv("FAKE_OC_MODE", raising=False)
            monkeypatch.delenv("FAKE_OC_ANSWER", raising=False)

@pytest.fixture
def fake_cli(tmp_path, monkeypatch, request):
    launcher = tmp_path / "fake claude"
    python = shlex.quote(os.path.realpath(sys.executable))
    script = Path(__file__).with_name("fixtures") / "fake_claude.py"
    launcher.write_text(
        f'#!/bin/sh\nexec {python} {shlex.quote(str(script))} "$@"\n', encoding="utf-8"
    )
    launcher.chmod(0o755)
    record = tmp_path / "claude.json"
    home = Path.home()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(proposer_module, "_claude_path", lambda: str(launcher))
    for name in ("STDOUT", "STDERR", "RC", "SLEEP", "CHILD", "DETACHED"):
        monkeypatch.delenv(f"FAKE_CLAUDE_{name}", raising=False)
    for name in ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
    if "native_process_listing" not in request.fixturenames:
        # Reply and argument tests only launch the fixture's original process group.
        monkeypatch.setattr(proposer_module, "_token_pids", lambda token, timeout: [])

    def read_record():
        return json.loads(record.read_text(encoding="utf-8"))

    return read_record


@pytest.fixture
def native_process_listing():
    try:
        proposer_module._token_pids("test-process-listing", 2)
    except RuntimeError as exc:
        pytest.skip(str(exc))


def _cli_spec(**kwargs):
    return _spec(kind="claude_cli", **kwargs)


class TestClaudeCli:
    def test_claude_cli_success(self, fake_cli, tmp_path):
        assert Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30) == ("ok", 0.02, "")

    def test_claude_cli_no_skip_permissions_by_default(self, fake_cli, tmp_path):
        audit = tmp_path / "audit"
        reply = Proposer(_cli_spec(), audit_dir=audit).call("mission", None, "label")
        assert reply.ok and reply.channel == "claude_cli"
        assert reply.text == "ok"
        assert fake_cli()["argv"] == [
            "-p", "--output-format", "json", "--model", "test-model", "--effort", "high",
            "--tools", "",
        ]
        meta = json.loads(next(audit.glob("*.meta.json")).read_text(encoding="utf-8"))
        assert meta["skip_permissions"] is False

    def test_claude_cli_skip_permissions_opt_in(self, fake_cli, tmp_path):
        audit = tmp_path / "audit"
        Proposer(_cli_spec(), audit_dir=audit).call("mission", None, "label")
        reply = Proposer(_cli_spec(skip_permissions=True), audit_dir=audit).call(
            "mission", None, "label"
        )
        assert not reply.cached
        assert "--dangerously-skip-permissions" in fake_cli()["argv"]
        assert "--tools" not in fake_cli()["argv"]
        metadata = [json.loads(path.read_text(encoding="utf-8")) for path in audit.glob("*.meta.json")]
        assert sorted(meta["skip_permissions"] for meta in metadata) == [False, True]

    def test_claude_cli_cache_uses_model(self, fake_cli, tmp_path, monkeypatch):
        audit = tmp_path / "audit"
        sonnet = Proposer(_cli_spec(model="claude-sonnet-4-6"), audit_dir=audit)
        haiku = Proposer(_cli_spec(model="claude-haiku-4-5"), audit_dir=audit)

        first = sonnet.call("mission", None, "label")
        argv = fake_cli()["argv"]
        assert argv[argv.index("--model") + 1] == sonnet.spec.model

        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", '{"text":"haiku reply"}')
        second = haiku.call("mission", None, "label")
        assert not second.cached
        assert second.text == "haiku reply"
        argv = fake_cli()["argv"]
        assert argv[argv.index("--model") + 1] == haiku.spec.model

        cached = sonnet.call("mission", None, "label")
        assert cached.cached
        assert cached.text == first.text

    @pytest.mark.parametrize(
        ("envelope", "cause"),
        [
            ({"is_error": True, "subtype": "success", "result": "failed"}, "is_error"),
            ({"subtype": "error_max_turns", "result": "failed"}, "error_max_turns"),
            ({}, "missing or invalid reply text"),
            ({"result": ""}, "missing or invalid reply text"),
            ({"text": " \n"}, "missing or invalid reply text"),
            ({"result": {"answer": "x"}}, "missing or invalid reply text"),
            ({"text": 42}, "missing or invalid reply text"),
        ],
    )
    def test_claude_cli_error_payload(self, fake_cli, tmp_path, monkeypatch, envelope, cause):
        monkeypatch.setenv(
            "FAKE_CLAUDE_STDOUT", json.dumps({**envelope, "total_cost_usd": 0.01})
        )
        text, cost, err = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert text == ""
        assert cost == 0.01
        assert err.startswith("CLI error: ")
        assert cause in err

    @pytest.mark.parametrize("stdout", ["not json", "", "[]", '"text"', 'banner\n{"result":"ok"}'])
    def test_claude_cli_requires_json_object(self, fake_cli, tmp_path, monkeypatch, stdout):
        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", stdout)
        assert Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30) == (
            "", 0.0, "not a JSON reply",
        )

    @pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
    def test_claude_cli_rejects_nonstandard_json_constants(
        self, fake_cli, tmp_path, monkeypatch, constant
    ):
        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", f'{{"result":"ok","extra":{constant}}}')
        assert Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30) == (
            "", 0.0, "not a JSON reply",
        )

    def test_claude_cli_json_success_with_nonzero_exit(self, fake_cli, tmp_path, monkeypatch):
        monkeypatch.setenv("FAKE_CLAUDE_RC", "2")
        stderr = "x" * 300 + "tail-of-stderr"
        monkeypatch.setenv("FAKE_CLAUDE_STDERR", stderr)
        with pytest.raises(ProposerError, match=f"rc=2: {stderr[-300:]}$") as exc:
            Proposer(_cli_spec(), attempts=1).call("mission", None, "label")
        assert exc.value.cost_usd == 0.02

    @pytest.mark.parametrize(
        "cost_json", ["null", '"0.02"', '"invalid"', "{}", "[]", "true", "1e309", "-1", str(10**400)]
    )
    def test_claude_cli_invalid_cost_is_zero(self, fake_cli, tmp_path, monkeypatch, cost_json):
        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", f'{{"result":"ok","total_cost_usd":{cost_json}}}')
        assert Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30) == ("ok", 0.0, "")

    def test_claude_cli_caps_cost_per_attempt(self, fake_cli, monkeypatch):
        monkeypatch.setenv(
            "FAKE_CLAUDE_STDOUT", '{"is_error":true,"result":"failed","total_cost_usd":1e308}'
        )

        def prepare_retry(_delay):
            monkeypatch.setenv("FAKE_CLAUDE_STDOUT", '{"result":"ok","total_cost_usd":1e308}')

        monkeypatch.setattr(proposer_module.time, "sleep", prepare_retry)
        reply = Proposer(_cli_spec(), attempts=2).call("mission", None, "label")
        assert reply.attempts == 2
        assert reply.text == "ok"
        assert reply.cost_usd == 2e6

    def test_claude_cli_bad_json_rc1(self, fake_cli, tmp_path, monkeypatch):
        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", "not json")
        monkeypatch.setenv("FAKE_CLAUDE_STDERR", "tail-of-stderr")
        monkeypatch.setenv("FAKE_CLAUDE_RC", "1")
        text, cost, err = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert (text, cost, err) == ("", 0.0, "rc=1: tail-of-stderr")

    def test_claude_cli_rc1_json_result_in_error(self, fake_cli, tmp_path, monkeypatch):
        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", '{"is_error":true,"result":"Not logged in"}')
        monkeypatch.setenv("FAKE_CLAUDE_STDERR", "")
        monkeypatch.setenv("FAKE_CLAUDE_RC", "1")
        text, cost, err = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert (text, cost, err) == ("", 0.0, "rc=1:  | CLI result: Not logged in")

    def test_claude_cli_rc1_blank_result_keeps_old_message(self, fake_cli, tmp_path, monkeypatch):
        monkeypatch.setenv("FAKE_CLAUDE_STDOUT", '{"is_error":true,"result":"   "}')
        monkeypatch.setenv("FAKE_CLAUDE_STDERR", "tail-of-stderr")
        monkeypatch.setenv("FAKE_CLAUDE_RC", "1")
        text, cost, err = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        assert (text, cost, err) == ("", 0.0, "rc=1: tail-of-stderr")

    @pytest.mark.parametrize("character", ["S", "好"])
    def test_claude_cli_long_system_goes_to_stdin(self, fake_cli, tmp_path, character):
        system = character * (SYSTEM_ARG_MAX // len(character.encode("utf-8")) + 1)
        Proposer(_cli_spec())._claude_cli(tmp_path, "MISSION-BODY", system, 30)
        record = fake_cli()
        assert record["stdin"] == f"# SYSTEM INSTRUCTIONS\n\n{system}\n\n# END\n\nMISSION-BODY"
        assert record["argv"][-2:] == [
            "--append-system-prompt",
            "Follow the SYSTEM INSTRUCTIONS block at the top of the message.",
        ]
        assert not any(system in arg for arg in record["argv"])

    def test_claude_cli_mission_not_in_argv(self, fake_cli, tmp_path):
        mission = 'say " & del * `x` %PATH% 好'
        system = 'Follow these rules. Preserve quotes: " & %PATH%\n'
        Proposer(_cli_spec(effort="low"))._claude_cli(tmp_path, mission, system, 30)
        record = fake_cli()
        assert not any(mission in arg or "del *" in arg for arg in record["argv"])
        assert record["argv"][-6:] == [
            "--effort", "low", "--tools", "", "--append-system-prompt", system,
        ]
        assert record["stdin"] == mission

    def test_claude_cli_timeout_propagates(self, fake_cli, tmp_path, monkeypatch):
        monkeypatch.setenv("FAKE_CLAUDE_SLEEP", "30")
        with pytest.raises(subprocess.TimeoutExpired):
            Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 1)

    @pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
    @pytest.mark.parametrize(("settings", "key"), [
        *[({key: None}, key) for key in (
            "apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "gcpAuthRefresh",
        )],
        *[({"env": {key: ""}}, key) for key in (
            "ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "AWS_REGION", "GOOGLE_CLOUD_PROJECT",
            "CLAUDE_CODE_USE_FOUNDRY", "OTHER_API_KEY", "OTHER_AUTH_TOKEN",
        )],
    ])
    def test_claude_cli_refuses_auth_settings(self, fake_cli, tmp_path, name, settings, key):
        root = Path.home() / ".claude"
        root.mkdir()
        (root / name).write_text(json.dumps(settings), encoding="utf-8")
        assert _assert_claude_refused(tmp_path, fake_cli, name).endswith((key, f"({key})"))

    @pytest.mark.parametrize("content", [b"{", b"\xff", b"[]", b'{"bad": NaN}', b'{"env": []}', None])
    def test_claude_cli_refuses_invalid_or_unreadable_settings(self, fake_cli, tmp_path, content):
        root = Path.home() / ".claude"
        root.mkdir()
        path = root / "settings.local.json"
        if content is None:
            path.mkdir()
        else:
            path.write_bytes(content)
        _assert_claude_refused(tmp_path, fake_cli, path.name)

    def test_claude_cli_checks_alternate_settings(self, fake_cli, tmp_path, monkeypatch):
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", "alternate")
        alternate = tmp_path / "alternate"
        alternate.mkdir()
        (alternate / "settings.json").write_text('{"apiKeyHelper": "helper"}', encoding="utf-8")
        _assert_claude_refused(tmp_path, fake_cli, "apiKeyHelper")

    def test_claude_cli_accepts_safe_settings(self, fake_cli, tmp_path):
        root = Path.home() / ".claude"
        root.mkdir()
        (root / "settings.json").write_text('{"env": {"TERM": "dumb"}}', encoding="utf-8")
        (root / "settings.local.json").write_text("{}", encoding="utf-8")
        assert Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30) == ("ok", 0.02, "")

    @pytest.mark.parametrize("key", ["CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"])
    def test_claude_cli_refuses_cloud_routing(self, fake_cli, tmp_path, monkeypatch, key):
        monkeypatch.setenv(key, "")
        _assert_claude_refused(tmp_path, fake_cli, key)

    def test_claude_cli_environment_allow_list(self, fake_cli, tmp_path, monkeypatch):
        blocked = {
            "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL", "AWS_REGION",
            "AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN", "GOOGLE_APPLICATION_CREDENTIALS",
            "OTHER_AUTH_TOKEN", "CLAUDE_CODE_USE_FOUNDRY", "UNLISTED_VARIABLE",
        }
        allowed = {
            "HOME", "USER", "LOGNAME", "SHELL", "PATH", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
            "TMPDIR", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
            "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE", "TZ", "COLORTERM",
            "XDG_STATE_HOME",
        }
        for key in blocked:
            monkeypatch.setenv(key, "fake-secret")
        for key in allowed - {"HOME", "PATH"}:
            monkeypatch.setenv(key, str(tmp_path) if key.endswith("_DIR") else "test-value")
        Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        env = set(fake_cli()["env"])
        assert env.isdisjoint(blocked)
        assert allowed | {"HARNESS2_RUN_TOKEN"} <= env

    def test_claude_cli_timeout_kills_child(self, fake_cli, monkeypatch):
        monkeypatch.setenv("FAKE_CLAUDE_SLEEP", "30")
        monkeypatch.setenv("FAKE_CLAUDE_CHILD", "1")
        # The timeout clock starts when the launcher is spawned; the fake must start Python and
        # write its record before it is killed. The limit went 1 s -> 15 s (a loaded full run failed at 1 s;
        # widened to match the detached-child helper, cause not measured); a margin, not a guarantee.
        with pytest.raises(ProposerError, match="timeout after 15s"):
            Proposer(_cli_spec(), attempts=1).call("mission", None, "label", timeout=15)

        pid = fake_cli()["child_pid"]
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.02)
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return
        pytest.fail(f"Claude CLI child {pid} survived the timeout")

    @pytest.mark.parametrize("timeout", [False, True], ids=["normal-exit", "timeout"])
    def test_claude_cli_kills_detached_child(
        self, native_process_listing, fake_cli, tmp_path, monkeypatch, timeout
    ):
        _assert_claude_detached_child_killed(fake_cli, tmp_path, monkeypatch, timeout)

    @pytest.mark.parametrize("timeout", [False, True], ids=["normal-exit", "timeout"])
    def test_claude_cli_cleans_up_reported_detached_child(self, fake_cli, tmp_path, monkeypatch, timeout):
        def marked_pids(token, remaining):
            try:
                record = fake_cli()
                assert record["run_token"] == token
                assert len(bytes.fromhex(token)) == 16
                pid = record["child_pid"]
                return [pid] if os.getsid(pid) == pid else []
            except (FileNotFoundError, ProcessLookupError):
                return []

        monkeypatch.setattr(proposer_module, "_token_pids", marked_pids)
        _assert_claude_detached_child_killed(fake_cli, tmp_path, monkeypatch, timeout)

    def test_claude_cli_process_listing_filters_tokens_and_users(self, monkeypatch):
        pid, uid = os.getpid(), os.geteuid()
        key = "HARNESS2_RUN_TOKEN"
        output = (
            f"{pid} {uid} self {key}=run\n"
            f"{pid + 1} {uid + 1} other-user {key}=run\n"
            f"{pid + 2} {uid} this-run TERM=dumb {key}=run\n"
            f"{pid + 3} {uid} other-run {key}=run-longer\n"
            f"{pid + 4} {uid} no-token PREFIX_{key}=run\n"
        )

        def ps(argv, **kwargs):
            assert argv == ["/bin/ps", "-axwwE", "-o", "pid=,uid=,command="]
            assert kwargs["check"]
            return subprocess.CompletedProcess(argv, 0, output, "")

        monkeypatch.setattr(proposer_module.subprocess, "run", ps)
        assert proposer_module._token_pids("run", 5) == [pid + 2]

    def test_claude_cli_refuses_launch_without_process_inspection(self, fake_cli, tmp_path, monkeypatch):
        def denied(*args, **kwargs):
            raise PermissionError("ps blocked")

        monkeypatch.setattr(proposer_module.subprocess, "run", denied)
        monkeypatch.setattr(proposer_module, "_token_pids", _native_token_pids)
        with pytest.raises(RuntimeError, match="could not inspect run processes"):
            Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
        with pytest.raises(FileNotFoundError):
            fake_cli()

    def test_claude_cli_fails_if_cleanup_cannot_be_verified(self, fake_cli, tmp_path, monkeypatch):
        def inspect(token, remaining):
            try:
                fake_cli()
            except FileNotFoundError:
                return []
            raise RuntimeError("process inspection failed after launch")

        monkeypatch.setattr(proposer_module, "_token_pids", inspect)
        with pytest.raises(RuntimeError, match="process inspection failed after launch"):
            Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)


def _assert_claude_refused(tmp_path, fake_cli, reason):
    reply, cost, error = Proposer(_cli_spec())._claude_cli(tmp_path, "mission", "", 30)
    assert (reply, cost) == ("", 0.0)
    assert "subscription login" in error and reason in error
    with pytest.raises(FileNotFoundError):
        fake_cli()
    return error


_native_token_pids = proposer_module._token_pids


def _assert_claude_detached_child_killed(fake_cli, tmp_path, monkeypatch, timeout):
    marker = tmp_path / "heartbeat"
    monkeypatch.setenv("FAKE_CLAUDE_DETACHED", str(marker))
    proposer = Proposer(_cli_spec())
    try:
        if timeout:
            monkeypatch.setenv("FAKE_CLAUDE_SLEEP", "30")
            # The timeout clock starts when the launcher is spawned; the fake must start Python and
            # write its record and the child's heartbeat marker before it is killed. The limit went
            # 2 s -> 5 s -> 15 s after a loaded run failed (cause not measured); a margin, not a guarantee.
            with pytest.raises(subprocess.TimeoutExpired):
                proposer._claude_cli(tmp_path, "mission", "", 15)
        else:
            assert proposer._claude_cli(tmp_path, "mission", "", 30) == ("ok", 0.02, "")
        pid = fake_cli()["child_pid"]
        assert marker.is_file(), "detached child did not write its marker"
        size = marker.stat().st_size
        assert size > 0
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                assert marker.stat().st_size == size
                return
            time.sleep(0.02)
        pytest.fail(f"Detached Claude CLI child {pid} survived cleanup")
    finally:
        try:
            pid = fake_cli()["child_pid"]
            if os.getsid(pid) == pid:
                os.kill(pid, signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError):
            pass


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


class TestOpencode:
    """Tests for Proposer._opencode (PR-05)."""

    def _make_proposer(self, model="test-model", kind="opencode"):
        from harness2.core.spec import ChannelSpec

        return Proposer(ChannelSpec(kind=kind, model=model))

    def test_opencode_ok_file(self, tmp_path, fake_opencode_bin, monkeypatch):
        """ok_file mode returns FAKE_OC_ANSWER content."""
        import os

        proposer = self._make_proposer()

        from harness2.config import OPENCODE_BIN
        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "ok_file"
        os.environ["FAKE_OC_ANSWER"] = "FAKE_OC_ANSWER"

        try:
            text, cost, err = proposer._opencode(
                tmp_path, "write hello.txt", "", wall=10
            )
        finally:
            os.environ.pop("FAKE_OC_MODE", None)
            os.environ.pop("FAKE_OC_ANSWER", None)

        assert text == "FAKE_OC_ANSWER"
        assert cost == 0.0
        assert err == ""

    def test_opencode_error_event(self, tmp_path, fake_opencode_bin, monkeypatch):
        """error_event mode returns ('', 0.0, 'bad')."""
        import os

        proposer = self._make_proposer()

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "error_event"

        try:
            text, cost, err = proposer._opencode(
                tmp_path, "write hello.txt", "", wall=10
            )
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

        assert text == ""
        assert cost == 0.0
        assert err == "bad"

    def test_opencode_empty(self, tmp_path, fake_opencode_bin, monkeypatch):
        """empty mode returns ('', 0.0, <non-empty error string>)."""
        import os

        proposer = self._make_proposer()

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "empty"

        try:
            text, cost, err = proposer._opencode(
                tmp_path, "write hello.txt", "", wall=10
            )
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

        assert text == ""
        assert cost == 0.0
        assert len(err) > 0

    def test_opencode_nonzero_exit_is_error_even_with_stdout(
        self, tmp_path, fake_opencode_bin, monkeypatch
    ):
        """A help screen on stdout with exit 1 must not be returned as the answer."""
        import os

        proposer = self._make_proposer()

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "usage_rc1"
        try:
            text, cost, err = proposer._opencode(
                tmp_path, "write hello.txt", "", wall=10
            )
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

        assert text == ""
        assert err.startswith("rc=1")
        assert "USAGE" in err

    def test_opencode_crash(self, tmp_path, fake_opencode_bin, monkeypatch):
        """crash mode returns non-empty error string containing 'rc=3'."""
        import os

        proposer = self._make_proposer()

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "crash"

        try:
            text, cost, err = proposer._opencode(
                tmp_path, "write hello.txt", "", wall=10
            )
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

        assert len(err) > 0
        assert "rc=3" in err

    def test_opencode_model_not_served(self, tmp_path, fake_opencode_bin, monkeypatch):
        """Model ID not in list raises ProposerError; fake not called."""
        proposer = self._make_proposer(model="unknown-model")

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return ["other-model"]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        try:
            with pytest.raises(ProposerError) as exc_info:
                proposer._opencode(tmp_path, "write hello.txt", "", wall=10)

            assert "unknown-model" in str(exc_info.value)
            assert "not served at" in str(exc_info.value)

            # Verify fake was not called: no argv.json should exist
            assert not (tmp_path / "argv.json").is_file()
        finally:
            pass

    def test_opencode_record_sandbox_config(self, tmp_path, fake_opencode_bin, monkeypatch):
        """record mode: verify the sandbox config has proper permission block."""
        import os

        proposer = self._make_proposer()

        from harness2.platform import lmstudio

        def _fake_list(*args, **kw):
            return [proposer.spec.model]

        monkeypatch.setattr("harness2.config.OPENCODE_BIN", fake_opencode_bin)
        monkeypatch.setattr(lmstudio, "list_model_ids", _fake_list)

        os.environ["FAKE_OC_MODE"] = "record"

        try:
            proposer._opencode(
                tmp_path, "write hello.txt", "", wall=10
            )

            # Read the recorded argv.json and check the config
            argv_file = tmp_path / "argv.json"
            assert argv_file.is_file(), "fake_opencode should have written argv.json"

            record = json.loads(argv_file.read_text(encoding="utf-8"))
            config_json = record["OPENCODE_CONFIG_CONTENT"]

            # Parse the config JSON and check permission block
            config = json.loads(config_json)
            permission = config["permission"]

            assert permission["bash"] == "deny"
            assert permission["external_directory"]["*"] == "deny"
        finally:
            os.environ.pop("FAKE_OC_MODE", None)

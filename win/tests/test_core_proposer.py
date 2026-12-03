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
from pathlib import Path

import pytest

from harness2.core.proposer import Proposer, ProposerError, Reply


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

        # Count subprocess.run calls to verify caching
        _call_count = [0]
        real_subprocess_run = __import__("subprocess").run

        def _counting_run(*args, **kw):
            _call_count[0] += 1
            return real_subprocess_run(*args, **kw)

        monkeypatch.setattr("harness2.core.proposer.subprocess.run", _counting_run)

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
            assert _call_count[0] == 1
        finally:
            monkeypatch.delenv("FAKE_OC_MODE", raising=False)
            monkeypatch.delenv("FAKE_OC_ANSWER", raising=False)

    def test_call_claude_cli_not_supported(self):
        """claude_cli kind raises NotImplementedError."""
        proposer = Proposer(_spec(kind="claude_cli"))
        with pytest.raises(NotImplementedError, match="claude_cli is not supported"):
            proposer.call("test mission", None, "label")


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

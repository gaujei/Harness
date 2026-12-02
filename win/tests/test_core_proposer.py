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

from pathlib import Path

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

    def test_env_differs_by_channel(self):
        assert "ANTHROPIC_MODEL" in Proposer(_spec(kind="claude_cli")).env()
        assert "ANTHROPIC_MODEL" not in Proposer(_spec()).env()

    def test_proposer_call_raises_not_implemented(self, tmp_path):
        """call() is a stub on this port until adapter integration lands."""
        with pytest.raises(NotImplementedError):
            Proposer(_spec()).call("test mission", tmp_path, "label")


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


import pytest

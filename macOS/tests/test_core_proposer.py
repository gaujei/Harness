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
        """Reply should create with required fields."""
        reply = Reply(text="test response", tokens=100)
        assert reply.text == "test response"
        assert reply.tokens == 100

    def test_reply_defaults(self):
        """Reply should have sensible defaults."""
        reply = Reply(text="test")
        assert reply.tokens == 0


class TestProposer:
    """Test Proposer class."""

    def test_proposer_init(self):
        """Proposer should initialize with channel spec."""
        from harness2.core.spec import ChannelSpec

        spec = ChannelSpec(kind="opencode", model="test-model")
        proposer = Proposer(spec)
        assert proposer is not None

    def test_proposer_name(self):
        """Proposer should have a name attribute."""
        from harness2.core.spec import ChannelSpec

        spec = ChannelSpec(kind="opencode", model="test-model")
        proposer = Proposer(spec)
        assert hasattr(proposer, "name")

    def test_proposer_call_raises_not_implemented(self):
        """Proposer.call() should raise NotImplementedError (stub)."""
        from harness2.core.spec import ChannelSpec

        spec = ChannelSpec(kind="opencode", model="test-model")
        proposer = Proposer(spec)
        with pytest.raises(NotImplementedError):
            proposer.call("test mission")


class TestHelperFunctions:
    """Test helper functions."""

    def test_parse_json_valid(self):
        """_parse_json should parse valid JSON stdout."""
        from harness2.core.proposer import _parse_json

        result = _parse_json('{"key": "value"}')
        assert result["key"] == "value"

    def test_parse_json_invalid(self):
        """_parse_json should handle invalid JSON."""
        from harness2.core.proposer import _parse_json

        result = _parse_json("not json")
        assert isinstance(result, dict)

    def test_strip_oc_banner(self):
        """_strip_oc_banner should remove OpenCode banner."""
        from harness2.core.proposer import _strip_oc_banner

        result = _strip_oc_banner("Banner\n---\nContent")
        assert "Banner" not in result

    def test_opencode_stdout(self):
        """_opencode_stdout should parse stdout into text and cost."""
        from harness2.core.proposer import _opencode_stdout

        text, cost = _opencode_stdout('{"output": "test", "cost": 0.1}')
        assert isinstance(text, str)
        assert isinstance(cost, float)


# Import fixtures and pytest
import pytest
from tests.conftest import sample_channel_spec

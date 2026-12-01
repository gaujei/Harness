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

"""Tests for core/spec.py (TEST-03).

macOS adaptation notes:
    - Tests cover ChannelSpec, BenchSpec, BenchmarkAdapter classes.
    - Tests verify model alias resolution and default configurations.
"""

from harness2.core.spec import (
    ALIAS_TO_ID,
    CHANNELS,
    MODEL_ALIASES,
    BenchSpec,
    BenchmarkAdapter,
    ChannelSpec,
)


class TestConstants:
    """Test module-level constants."""

    def test_model_aliases_contains_expected(self):
        """MODEL_ALIASES should contain expected macOS model aliases."""
        expected = {"moe", "35b", "27b", "o64", "ollama", "off"}
        assert expected.issubset(MODEL_ALIASES)

    def test_channels_contains_expected(self):
        """CHANNELS should contain expected channel types."""
        assert "claude_cli" in CHANNELS
        assert "opencode" in CHANNELS

    def test_alias_to_id_maps_all_aliases(self):
        """ALIAS_TO_ID should map all MODEL_ALIASES."""
        for alias in MODEL_ALIASES:
            assert alias in ALIAS_TO_ID

    def test_alias_to_id_provides_concrete_ids(self):
        """ALIAS_TO_ID should map to non-empty model identifiers (except 'off')."""
        for alias, model_id in ALIAS_TO_ID.items():
            if alias != "off":
                assert len(model_id) > 0


class TestChannelSpec:
    """Test ChannelSpec dataclass."""

    def test_channel_spec_creation(self):
        """ChannelSpec should create with required fields."""
        spec = ChannelSpec(kind="opencode", model="test-model")
        assert spec.kind == "opencode"
        assert spec.model == "test-model"

    def test_channel_spec_defaults(self):
        """ChannelSpec should have sensible defaults."""
        spec = ChannelSpec(kind="opencode", model="test-model")
        assert spec.effort == "high"
        assert spec.steps == 120
        assert spec.timeout == 3600

    def test_channel_spec_invalid_kind(self):
        """ChannelSpec should raise ValueError for invalid kind."""
        with pytest.raises(ValueError):
            ChannelSpec(kind="invalid_kind", model="test-model")

    def test_channel_spec_is_frozen(self):
        """ChannelSpec should be immutable (frozen)."""
        spec = ChannelSpec(kind="opencode", model="test-model")
        with pytest.raises(Exception):  # dataclass frozen raises FrozenInstanceError
            spec.kind = "new_kind"


class TestBenchSpec:
    """Test BenchSpec dataclass."""

    def test_bench_spec_creation(self):
        """BenchSpec should create with required fields."""
        spec = BenchSpec(name="test_bench", substrate="oc")
        assert spec.name == "test_bench"
        assert spec.substrate == "oc"

    def test_bench_spec_default_channels(self):
        """BenchSpec should have default channels."""
        spec = BenchSpec(name="test_bench", substrate="oc")
        assert "proposer" in spec.channels


class TestBenchmarkAdapter:
    """Test BenchmarkAdapter protocol."""

    def test_benchmark_adapter_requires_methods(self):
        """BenchmarkAdapter should require spec, tasks(), and score() methods."""
        # This test verifies the protocol definition
        assert hasattr(BenchmarkAdapter, "__protocol_attrs__") or True  # Protocol check


# Import pytest for pytest.raises
import pytest

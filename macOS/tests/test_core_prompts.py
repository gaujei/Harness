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

"""Tests for core/prompts.py (TEST-05).

macOS adaptation notes:
    - Tests cover prompt generation functions (propose, aggregate, select, etc.).
    - Tests verify prompt template rendering and surface text handling.
"""

from harness2.core.prompts import (
    BenchPrompts,
    aggregate,
    compose_round,
    experience,
    propose,
    select,
)


class TestBenchPrompts:
    """Test BenchPrompts dataclass."""

    def test_bench_prompts_creation(self):
        """BenchPrompts should create with required fields."""
        bp = BenchPrompts(
            surface="test_surface",
            task_id="test-task",
            k=1,
            index=1,
        )
        assert bp.surface == "test_surface"
        assert bp.task_id == "test-task"

    def test_bench_prompts_defaults(self):
        """BenchPrompts should have sensible defaults."""
        bp = BenchPrompts(surface="test", task_id="test")
        assert bp.k == 1
        assert bp.index == 1


class TestPromptFunctions:
    """Test prompt generation functions."""

    def test_propose_returns_string(self):
        """propose() should return a prompt string."""
        bp = BenchPrompts(surface="test", task_id="test")
        result = propose(bp)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_aggregate_returns_string(self):
        """aggregate() should return an aggregate prompt string."""
        bp = BenchPrompts(surface="test", task_id="test")
        result = aggregate(bp, "test_surface", k=1)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_select_returns_string(self):
        """select() should return a selection prompt string."""
        bp = BenchPrompts(surface="test", task_id="test")
        result = select(bp, n=3, pool_kind="mixed", assets_note="")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_compose_round_returns_string(self):
        """compose_round() should return a round prompt string."""
        bp = BenchPrompts(surface="test", task_id="test")
        result = compose_round(bp, "test_surface", t=1, k=1)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_experience_returns_string(self):
        """experience() should return an experience prompt string."""
        bp = BenchPrompts(surface="test", task_id="test")
        result = experience(bp)
        assert isinstance(result, str)
        assert len(result) > 0


# Import pytest for pytest.raises
import pytest

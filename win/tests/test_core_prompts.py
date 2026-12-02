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

"""Tests for core/prompts.py (TEST-05).

Windows adaptation notes:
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


import pytest


@pytest.fixture
def bp() -> BenchPrompts:
    return BenchPrompts(work="drafting contract summaries")


class TestBenchPrompts:
    """Test BenchPrompts dataclass."""

    def test_bench_prompts_creation(self):
        bp = BenchPrompts(work="drafting", domain_word="legal", prompt_pack="tts")
        assert bp.work == "drafting"
        assert bp.domain_word == "legal"
        assert bp.prompt_pack == "tts"

    def test_bench_prompts_defaults(self):
        bp = BenchPrompts(work="drafting")
        assert bp.domain_word == "domain"
        assert bp.prompt_pack == "adapt"
        assert bp.selection_conformance == "full"

    def test_invalid_prompt_pack_rejected(self):
        with pytest.raises(ValueError):
            BenchPrompts(work="x", prompt_pack="bogus")

    @pytest.mark.parametrize("bad", ["benchmark", "grader", "rubric", "score"])
    def test_measurement_words_rejected(self, bad):
        with pytest.raises(ValueError):
            BenchPrompts(work=f"improve the {bad} results")


class TestPromptFunctions:
    """Test prompt generation functions."""

    @pytest.mark.parametrize("surface", ["codex", "opencode"])
    @pytest.mark.parametrize("dim", ["INV", "DOM"])
    def test_propose_returns_string(self, bp, surface, dim):
        result = propose(bp, dim, surface)
        assert isinstance(result, str) and result

    def test_propose_surface_spec_without_prompt_text(self, bp, sample_surface_spec):
        with pytest.raises(ValueError):
            propose(bp, "INV", sample_surface_spec)  # "test" has no prompt surface

    def test_propose_rejects_bad_dim(self, bp):
        with pytest.raises(ValueError):
            propose(bp, "XYZ", "codex")

    def test_propose_unknown_surface(self, bp):
        with pytest.raises(ValueError):
            propose(bp, "INV", "nonexistent")

    def test_aggregate_returns_string(self, bp):
        result = aggregate(bp, "codex", k=2)
        assert isinstance(result, str) and result

    def test_select_returns_string(self, bp):
        result = select(bp, 3, pool_kind="mixed", assets_note="")
        assert isinstance(result, str) and result

    def test_compose_round_returns_string(self, bp):
        result = compose_round(bp, "codex", t=1, k=1)
        assert isinstance(result, str) and result

    def test_experience_returns_string(self, bp):
        result = experience(bp)
        assert isinstance(result, str) and result

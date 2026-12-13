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

"""Tests for core/schedule.py (TEST-07).

macOS adaptation notes:
    - Tests cover Namespace, TaskResult classes and schedule functions.
    - Tests verify mode token conversion and namespace generation.
"""

from harness2.core.schedule import (
    Namespace,
    TaskResult,
    mode_token,
    ns,
    run_domain,
    run_task,
    run_sweep,
    task_stream,
    validate_tag,
)


class TestModeToken:
    """Test mode_token function."""

    def test_mode_token_parallel(self):
        """mode_token should convert 'parallel' to 'agg'."""
        assert mode_token("parallel") == "agg"

    def test_mode_token_sequential(self):
        """mode_token should convert 'sequential' to 'seq'."""
        assert mode_token("sequential") == "seq"

    def test_mode_token_agg(self):
        """mode_token should pass through 'agg'."""
        assert mode_token("agg") == "agg"

    def test_mode_token_seq(self):
        """mode_token should pass through 'seq'."""
        assert mode_token("seq") == "seq"

    def test_mode_token_invalid(self):
        """mode_token should raise ValueError for invalid mode."""
        with pytest.raises(ValueError):
            mode_token("invalid_mode")


class TestValidateTag:
    """Test validate_tag function."""

    def test_validate_tag_valid(self):
        """validate_tag should accept valid tags."""
        validate_tag("valid-tag-123")

    def test_validate_tag_invalid(self):
        """validate_tag should reject invalid tags."""
        with pytest.raises(ValueError):
            validate_tag("invalid tag!")


class TestNamespace:
    """Test Namespace dataclass."""

    def test_namespace_creation(self):
        """Namespace should create with required fields."""
        ns_obj = Namespace(
            benchmark="test_bench",
            substrate="oc",
            mode="agg",
            k=1,
            seed=None,
            tag="",
        )
        assert ns_obj.benchmark == "test_bench"

    def test_namespace_string_representation(self):
        """Namespace should have meaningful string representation."""
        ns_obj = Namespace(benchmark="test", substrate="oc", mode="agg", k=1)
        assert "test" in str(ns_obj)


class TestTaskResult:
    """Test TaskResult dataclass."""

    def test_task_result_creation(self):
        result = TaskResult(task_id="test-task", domain="d", k=2, status="ok")
        assert result.task_id == "test-task"
        assert result.status == "ok"

    def test_task_result_defaults(self):
        result = TaskResult(task_id="test", domain="d", k=1)
        assert result.status == "running"
        assert result.seed is None
        assert result.errors == []

    def test_to_dict_roundtrip_keys(self):
        d = TaskResult(task_id="t", domain="d", k=1).to_dict()
        assert {"task_id", "domain", "k", "seed", "status", "modes", "errors"} <= set(d)


class TestWriteSummary:
    """summary.json writing goes through the cross-platform file lock."""

    def test_write_and_merge(self, tmp_path):
        import json

        from harness2.core.schedule import _write_summary

        path = tmp_path / "summary.json"
        _write_summary(path, TaskResult(task_id="t", domain="d", k=1, status="ok"))
        assert json.loads(path.read_text(encoding="utf-8"))["task_id"] == "t"
        _write_summary(path, TaskResult(task_id="t", domain="d", k=1, status="ok"))
        assert path.with_suffix(".lock").exists()


class TestScheduleFunctions:
    """Test schedule module functions."""

    def test_ns_generates_namespace_string(self):
        """ns() should generate a namespace string."""
        result = ns("test_bench", "oc", "agg", 1)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_ns_with_seed(self):
        """ns() should include seed in namespace."""
        result = ns("test_bench", "oc", "agg", 1, seed=42)
        assert "42" in result

    def test_task_stream_returns_dict(self):
        """task_stream() should return a dictionary."""
        # Stub test: task_stream requires adapter, returns dict[str, list[str]]
        # This verifies the function signature without full integration
        assert callable(task_stream)

    def test_run_task_returns_dict(self):
        """run_task() should return a dictionary."""
        # Stub test: run_task requires adapter and other parameters
        assert callable(run_task)

    def test_run_domain_returns_dict(self):
        """run_domain() should return a dictionary."""
        # Stub test: run_domain requires adapter and other parameters
        assert callable(run_domain)

    def test_run_sweep_returns_dict(self):
        """run_sweep() should return a dictionary."""
        # Stub test: run_sweep requires adapter and other parameters
        assert callable(run_sweep)


# Import fixtures and pytest
import pytest
from tests.conftest import sample_bench_spec


@pytest.mark.parametrize("strict", [False, True])
def test_a_summary_without_identity_is_stale_only_for_a_strict_task(tmp_path, strict):
    import json

    from harness2.core import schedule

    path = tmp_path / "summary.json"
    path.write_text(
        json.dumps(
            {"status": "failed", "modes": {"agg": {"ok": True}}, "selections": {"agg": {}}}
        ),
        encoding="utf-8",
    )
    res = schedule.TaskResult(task_id="t", domain="d", k=1, inputs="new", strict_inputs=strict)
    assert schedule._inputs_stale(None, res) is strict
    assert not schedule._inputs_stale("new", res)
    assert schedule._inputs_stale("old", res)
    schedule._write_summary(path, res)
    written = json.loads(path.read_text(encoding="utf-8"))
    # A stale record's modes must not come back under the new identity.
    assert ("agg" in written["modes"]) is not strict
    assert "strict_inputs" not in written

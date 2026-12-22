import pytest

from harness2.mesh.usage_record import UsageRecord, from_codex_usage


def test_actual_overlap_and_separate_estimates():
    record = UsageRecord(source="backend", source_input=100, cache_input=40,
                         output=30, reasoning_raw=10, cache_in_input=True,
                         reasoning_in_output=True, est_source_input=200,
                         est_cache_input=50, est_output=40, est_reasoning_raw=5,
                         est_cache_in_input=False, est_reasoning_in_output=False)
    assert record.actual_total() == 130
    assert record.estimated_total() == 295


def test_unknown_never_uses_estimate_or_zero():
    record = UsageRecord(source_input=10, cache_in_input=False, output=0,
                         reasoning_in_output=True, est_cache_input=3)
    assert record.actual_total() is None
    assert record.estimated_total() is None
    assert UsageRecord(source_input=0, cache_input=0, output=0, reasoning_raw=0,
                       cache_in_input=False, reasoning_in_output=False).actual_total() == 0


@pytest.mark.parametrize("kwargs, error", [
    ({"source_input": -1}, ValueError),
    ({"source_input": True}, TypeError),
    ({"output": 1.5}, TypeError),
    ({"cache_in_input": 1}, TypeError),
    ({"source_input": 1, "cache_input": 2, "cache_in_input": True}, ValueError),
    ({"output": 1, "reasoning_raw": 2, "reasoning_in_output": True}, ValueError),
    ({"source": " "}, ValueError),
])
def test_invalid_direct_construction(kwargs, error):
    with pytest.raises(error):
        UsageRecord(**kwargs)


def test_unknown_parent_with_known_subset_is_preserved():
    record = UsageRecord(cache_input=5, cache_in_input=True)
    assert record.input_total() is None
    assert record.cache_input == 5


def test_codex_usage_does_not_double_count_subsets():
    record = from_codex_usage({"input_tokens": 100, "cached_input_tokens": 80,
                               "output_tokens": 25, "reasoning_output_tokens": 15})
    assert record.source == "codex.turn.completed"
    assert record.actual_total() == 125
    assert record.estimated_total() is None


def test_codex_usage_preserves_missing_and_rejects_invalid_values():
    assert from_codex_usage({"input_tokens": 10}).actual_total() is None
    with pytest.raises(ValueError):
        from_codex_usage({"input_tokens": 1, "cached_input_tokens": 2})
    with pytest.raises(TypeError):
        from_codex_usage({"output_tokens": True})

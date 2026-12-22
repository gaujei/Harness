import copy

import pytest

from harness2.core.sweep_coverage import summarize_coverage
from harness2.core.trajectory_contrast import compare_observations


def test_failed_and_absent_domains_are_unknown():
    counts = compare_observations({}, ["base"], ["final"])["counts"]
    rows = [{"domain": "a", "observation_counts": {"agg": counts},
             "observation_tasks": {"agg": 1}, "observation_unknown_tasks": {"agg": 2}},
            {"domain": "b", "error": "failed"}]
    original = copy.deepcopy(rows)
    result = summarize_coverage(rows, ["agg", "seq"], {"a": 3, "b": 2, "c": 1})
    assert result["observation_tasks"] == {"agg": 1, "seq": 0}
    assert result["observation_unknown_tasks"] == {"agg": 5, "seq": 6}
    assert result["observation_counts"]["agg"] == counts
    assert rows == original


def test_invalid_coverage_rejected():
    with pytest.raises(ValueError):
        summarize_coverage([{"domain": "a"}] * 2, ["agg"], {"a": 1})
    with pytest.raises(ValueError):
        summarize_coverage([{"domain": "other"}], ["agg"], {"a": 1})
    with pytest.raises(ValueError):
        summarize_coverage([], ["agg"], {"a": -1})
    with pytest.raises(ValueError):
        summarize_coverage([{"domain": "a", "observation_tasks": {"agg": 2}}],
                           ["agg"], {"a": 1})

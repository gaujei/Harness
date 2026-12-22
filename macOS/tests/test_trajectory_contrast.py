"""Tests for trajectory_contrast.compare_observations."""

import json
from types import SimpleNamespace
from typing import Any


from harness2.core.trajectory_contrast import compare_observations


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _rv(ok: bool, delivered: bool) -> SimpleNamespace:
    """Build a RunView-like object with extra private fields to prove
    they do not leak into the output of compare_observations."""
    return SimpleNamespace(
        ok=ok,
        delivered=delivered,
        _internal_tag="should-not-appear",
        _extra_sensitive=42,
    )


def _roundtrip(obj: Any) -> Any:
    return json.loads(json.dumps(obj))


# -----------------------------------------------------------------------
# 1. Four states
# -----------------------------------------------------------------------

class TestFourStates:
    def test_delivered(self) -> None:
        rollouts = {"a": _rv(ok=True, delivered=True)}
        result = compare_observations(rollouts, ["a"], [])
        assert result["baseline"][0]["state"] == "delivered"

    def test_failed(self) -> None:
        rollouts = {"a": _rv(ok=False, delivered=True)}
        result = compare_observations(rollouts, ["a"], [])
        assert result["baseline"][0]["state"] == "failed"

    def test_not_delivered(self) -> None:
        rollouts = {"a": _rv(ok=True, delivered=False)}
        result = compare_observations(rollouts, ["a"], [])
        assert result["baseline"][0]["state"] == "not_delivered"

    def test_missing(self) -> None:
        rollouts: dict[str, Any] = {}
        result = compare_observations(rollouts, ["a"], [])
        assert result["baseline"][0]["state"] == "missing"

    def test_all_four_in_one_call(self) -> None:
        rollouts = {
            "del": _rv(ok=True, delivered=True),
            "fail": _rv(ok=False, delivered=True),
            "nodel": _rv(ok=True, delivered=False),
        }
        result = compare_observations(rollouts, ["del", "fail", "nodel", "miss"], [])
        states = [r["state"] for r in result["baseline"]]
        assert states == ["delivered", "failed", "not_delivered", "missing"]


# -----------------------------------------------------------------------
# 2. Order preservation
# -----------------------------------------------------------------------

class TestOrderPreservation:
    def test_baseline_order(self) -> None:
        rollouts = {"b": _rv(True, True), "a": _rv(True, True), "c": _rv(False, False)}
        result = compare_observations(rollouts, ["c", "a", "b"], [])
        assert [r["label"] for r in result["baseline"]] == ["c", "a", "b"]

    def test_candidate_order(self) -> None:
        rollouts = {"x": _rv(True, True), "y": _rv(False, False), "z": _rv(True, False)}
        result = compare_observations(rollouts, [], ["z", "x", "y"])
        assert [r["label"] for r in result["candidates"]] == ["z", "x", "y"]

    def test_both_sides_ordered(self) -> None:
        rollouts = {"a": _rv(True, True), "b": _rv(False, False)}
        result = compare_observations(rollouts, ["b", "a"], ["a", "b"])
        bl = [r["label"] for r in result["baseline"]]
        cl = [r["label"] for r in result["candidates"]]
        assert bl == ["b", "a"]
        assert cl == ["a", "b"]


# -----------------------------------------------------------------------
# 3. Missing / absent labels (缺項)
# -----------------------------------------------------------------------

class TestMissingLabels:
    def test_empty_rollouts(self) -> None:
        result = compare_observations({}, ["a", "b"], [])
        assert all(r["state"] == "missing" for r in result["baseline"])

    def test_partial_overlap(self) -> None:
        rollouts = {"seen": _rv(True, True)}
        result = compare_observations(rollouts, ["seen", "missed"], [])
        assert result["baseline"][0]["state"] == "delivered"
        assert result["baseline"][1]["state"] == "missing"

    def test_empty_label_lists(self) -> None:
        rollouts = {"a": _rv(True, True)}
        result = compare_observations(rollouts, [], [])
        assert result["baseline"] == []
        assert result["candidates"] == []

    def test_counts_fill_zero(self) -> None:
        rollouts = {"del": _rv(True, True)}
        result = compare_observations(rollouts, ["del", "miss"], ["miss"])
        baseline_counts = result["counts"]["baseline"]
        candidate_counts = result["counts"]["candidates"]
        # baseline: delivered=1, missing=1, others 0
        assert baseline_counts["delivered"] == 1
        assert baseline_counts["missing"] == 1
        assert baseline_counts["failed"] == 0
        assert baseline_counts["not_delivered"] == 0
        # candidate: missing=1, others 0
        assert candidate_counts["missing"] == 1
        assert candidate_counts["delivered"] == 0
        assert candidate_counts["failed"] == 0
        assert candidate_counts["not_delivered"] == 0


# -----------------------------------------------------------------------
# 4. JSON serialisation
# -----------------------------------------------------------------------

class TestJsonSerialization:
    def _roundtrip(self, obj: Any) -> Any:
        return _roundtrip(obj)

    def test_result_is_json_serializable(self) -> None:
        rollouts = {
            "a": _rv(True, True),
            "b": _rv(False, False),
        }
        result = compare_observations(rollouts, ["a", "b"], [])
        decoded = self._roundtrip(result)
        assert isinstance(decoded, dict)
        assert "baseline" in decoded
        assert "candidates" in decoded
        assert "counts" in decoded

    def test_nested_json_keys(self) -> None:
        rollouts = {"x": _rv(True, True)}
        result = compare_observations(rollouts, ["x"], ["x"])
        decoded = self._roundtrip(result)
        assert set(decoded.keys()) == {"baseline", "candidates", "counts"}
        assert set(decoded["counts"].keys()) == {"baseline", "candidates"}

    def test_no_extra_top_level_keys(self) -> None:
        rollouts = {"a": _rv(True, True)}
        result = compare_observations(rollouts, ["a"], [])
        decoded = self._roundtrip(result)
        assert set(decoded.keys()) == {"baseline", "candidates", "counts"}


# -----------------------------------------------------------------------
# 5. Private fields do not leak into output
# -----------------------------------------------------------------------

class TestNoPrivateLeak:
    def _roundtrip(self, obj: Any) -> Any:
        return _roundtrip(obj)

    def test_slots_prevent_arbitrary_setattr(self) -> None:
        """SimpleNamespace allows arbitrary attributes; we verify the
        output dict does not pick them up, rather than checking
        __slots__ behaviour."""
        rv = _rv(True, True)
        rv._leak = "oops"  # permitted on SimpleNamespace
        rollouts = {"a": rv}
        result = compare_observations(rollouts, ["a"], [])
        assert result["baseline"][0] == {"label": "a", "state": "delivered"}

    def test_slots_prevent_arbitrary_getattr(self) -> None:
        """Extra private fields exist on the object but are never read."""
        rv = _rv(True, True)
        assert hasattr(rv, "_extra_sensitive")
        rollouts = {"a": rv}
        result = compare_observations(rollouts, ["a"], [])
        assert "_internal_tag" not in json.dumps(result)
        assert "_extra_sensitive" not in json.dumps(result)

    def test_json_no_private_fields(self) -> None:
        rollouts = {"a": _rv(True, True)}
        result = compare_observations(rollouts, ["a"], [])
        decoded = self._roundtrip(result)

        def _check_no_leak(obj: Any, path: str = "") -> None:
            if isinstance(obj, dict):
                for key, val in obj.items():
                    _check_no_leak(val, f"{path}.{key}")
                # Only public keys allowed in result sub-objects
                if "state" in obj and "label" in obj:
                    assert set(obj.keys()) == {"label", "state"}, (
                        f"Unexpected keys at {path}: {obj.keys()}"
                    )
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    _check_no_leak(item, f"{path}[{i}]")

        _check_no_leak(decoded)


def test_mode_result_records_explicit_baseline_and_finals(tmp_path):
    from harness2.core.recursion import ModeResult
    from harness2.core.spec import RunView

    result = ModeResult(
        mode="agg", task_id="t", k=1, baseline_labels=["base1"],
        rollouts={
            "base1": RunView("base1", "b", tmp_path, True, False),
            "agg1": RunView("agg1", "a", tmp_path, True, True),
        },
        finals=["agg1", "missing"],
    )
    contrast = result.to_dict()["trajectory"]["contrast"]
    assert contrast["baseline"] == [{"label": "base1", "state": "not_delivered"}]
    assert contrast["counts"]["candidates"]["delivered"] == 1
    assert contrast["counts"]["candidates"]["missing"] == 1
    assert str(tmp_path) not in json.dumps(contrast)

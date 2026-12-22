"""Tests for trajectory_evidence.summarize_trajectory."""

import json



class _FakeStage:
    """Minimal stage-like object for testing."""

    def __init__(
        self,
        label: str = "",
        dim: str = "",
        kept_base: bool = False,
        fell_back: bool = False,
        execution_failed: bool = False,
    ) -> None:
        self.label = label
        self.dim = dim
        self.kept_base = kept_base
        self.fell_back = fell_back
        self.execution_failed = execution_failed


class _FakeRunView:
    """Minimal rollout-like object for testing."""

    def __init__(
        self,
        label: str = "",
        ok: bool = True,
        delivered: bool = True,
    ) -> None:
        self.label = label
        self.ok = ok
        self.delivered = delivered


def _make_rollouts(
    entries: list[tuple[str, bool, bool]],
) -> dict[str, object]:
    return {label: _FakeRunView(label=label, ok=ok, delivered=is_delivered) for label, ok, is_delivered in entries}


# ---------------------------------------------------------------------------
# Import under test — temporary direct import for initial development.
# ---------------------------------------------------------------------------
from harness2.core import trajectory_evidence

summarize_trajectory = trajectory_evidence.summarize_trajectory


# ---- basic ordering -------------------------------------------------------

def test_stages_keep_original_order() -> None:
    stages = [
        _FakeStage("c", "DIM_C"),
        _FakeStage("a", "DIM_A"),
        _FakeStage("b", "DIM_B"),
    ]
    result = summarize_trajectory(stages, {}, [])
    labels = [s["label"] for s in result["stages"]]
    assert labels == ["c", "a", "b"]


def test_rollouts_sorted_by_label() -> None:
    rollouts = _make_rollouts([("z", True, True), ("a", True, True), ("m", True, True)])
    result = summarize_trajectory([], rollouts, [])
    labels = [r["label"] for r in result["rollouts"]]
    assert labels == ["a", "m", "z"]


def test_finals_keep_original_order() -> None:
    result = summarize_trajectory([], {}, ["c", "a", "b"])
    assert result["finals"] == ["c", "a", "b"]


# ---- empty data -----------------------------------------------------------

def test_empty_input() -> None:
    result = summarize_trajectory([], {}, [])
    assert result == {
        "stages": [],
        "rollouts": [],
        "finals": [],
        "counts": {
            "stages": 0,
            "rollouts": 0,
            "delivered": 0,
            "failed_rollouts": 0,
        },
    }


# ---- stage flags ----------------------------------------------------------

def test_stage_kept_base() -> None:
    stages = [_FakeStage("s1", "INV", kept_base=True)]
    result = summarize_trajectory(stages, {}, [])
    assert result["stages"][0]["kept_base"] is True


def test_stage_fell_back() -> None:
    stages = [_FakeStage("s1", "DOM", fell_back=True)]
    result = summarize_trajectory(stages, {}, [])
    assert result["stages"][0]["fell_back"] is True


def test_stage_execution_failed() -> None:
    stages = [_FakeStage("s1", "INV", execution_failed=True)]
    result = summarize_trajectory(stages, {}, [])
    assert result["stages"][0]["execution_failed"] is True


def test_combined_flags() -> None:
    stages = [_FakeStage("combo", "INV", kept_base=True, fell_back=True, execution_failed=True)]
    result = summarize_trajectory(stages, {}, [])
    entry = result["stages"][0]
    assert entry["kept_base"] is True
    assert entry["fell_back"] is True
    assert entry["execution_failed"] is True


# ---- rollout flags --------------------------------------------------------

def test_rollout_ok_and_delivered() -> None:
    rollouts = _make_rollouts([("ok", True, True)])
    result = summarize_trajectory([], rollouts, [])
    entry = result["rollouts"][0]
    assert entry["ok"] is True
    assert entry["delivered"] is True


def test_rollout_not_ok() -> None:
    rollouts = _make_rollouts([("nope", False, False)])
    result = summarize_trajectory([], rollouts, [])
    entry = result["rollouts"][0]
    assert entry["ok"] is False
    assert entry["delivered"] is False


def test_rollout_ok_but_not_delivered() -> None:
    rollouts = _make_rollouts([("partial", True, False)])
    result = summarize_trajectory([], rollouts, [])
    entry = result["rollouts"][0]
    assert entry["ok"] is True
    assert entry["delivered"] is False


# ---- counts ---------------------------------------------------------------

def test_counts_delivered() -> None:
    rollouts = _make_rollouts([
        ("ok1", True, True),
        ("ok2", True, True),
        ("fail", False, False),
    ])
    result = summarize_trajectory([], rollouts, [])
    assert result["counts"]["delivered"] == 2


def test_counts_failed_rollouts() -> None:
    rollouts = _make_rollouts([
        ("ok", True, True),
        ("bad_ok", False, True),  # not ok → failed
        ("bad_del", True, False),  # not delivered → failed
    ])
    result = summarize_trajectory([], rollouts, [])
    assert result["counts"]["failed_rollouts"] == 2


def test_counts_stages_and_rollouts() -> None:
    stages = [
        _FakeStage("s1", "A"),
        _FakeStage("s2", "B"),
    ]
    rollouts = _make_rollouts([("r1", True, True), ("r2", False, False), ("r3", True, True)])
    result = summarize_trajectory(stages, rollouts, [])
    assert result["counts"]["stages"] == 2
    assert result["counts"]["rollouts"] == 3


def test_delivered_and_failed_rollouts_no_overlap() -> None:
    """delivered (ok and delivered) + failed_rollouts (otherwise) == total."""
    rollouts = _make_rollouts([
        ("ok_del", True, True),      # delivered
        ("ok_not_del", True, False),  # failed (not delivered)
        ("not_ok_del", False, True),  # failed (not ok)
        ("not_ok_not_del", False, False),  # failed
    ])
    result = summarize_trajectory([], rollouts, [])
    counts = result["counts"]
    assert counts["delivered"] + counts["failed_rollouts"] == counts["rollouts"]
    assert counts["delivered"] == 1
    assert counts["failed_rollouts"] == 3


# ---- JSON serialisability -------------------------------------------------

def test_json_serialisable() -> None:
    stages = [
        _FakeStage("a", "INV", kept_base=False, fell_back=True, execution_failed=False),
    ]
    rollouts = _make_rollouts([("z", True, True), ("a", False, False)])
    finals = ["z"]
    result = summarize_trajectory(stages, rollouts, finals)
    # Should not raise
    json.dumps(result)


def test_json_round_trip() -> None:
    stages = [
        _FakeStage("a", "INV", kept_base=True, fell_back=False, execution_failed=True),
    ]
    rollouts = _make_rollouts([("r1", True, True)])
    finals = ["r1"]
    result = summarize_trajectory(stages, rollouts, finals)
    text = json.dumps(result)
    restored = json.loads(text)
    assert restored == result


# ---- no private fields ----------------------------------------------------

PRIVATE_FIELDS = {"error", "notes", "run_dir", "cost_usd", "wall_s", "tree", "attempts"}


def test_no_private_fields_in_stages() -> None:
    stages = [
        _FakeStage("a", "INV", kept_base=True, fell_back=False, execution_failed=True),
    ]
    result = summarize_trajectory(stages, {}, [])
    for entry in result["stages"]:
        for field in PRIVATE_FIELDS:
            assert field not in entry, f"stage contains private field {field!r}"


def test_no_private_fields_in_rollouts() -> None:
    rollouts = _make_rollouts([("r1", True, True)])
    result = summarize_trajectory([], rollouts, [])
    for entry in result["rollouts"]:
        for field in PRIVATE_FIELDS:
            assert field not in entry, f"rollout contains private field {field!r}"


def test_no_private_fields_in_counts() -> None:
    result = summarize_trajectory([], {}, [])
    for field in PRIVATE_FIELDS:
        assert field not in result["counts"], f"counts contains private field {field!r}"


# ---- combined full trajectory ---------------------------------------------

def test_full_trajectory() -> None:
    stages = [
        _FakeStage("inv1", "INV", kept_base=False, fell_back=True, execution_failed=False),
        _FakeStage("dom1", "DOM", kept_base=True, fell_back=False, execution_failed=False),
        _FakeStage("agg1", "AGG", kept_base=False, fell_back=False, execution_failed=True),
    ]
    rollouts = _make_rollouts([
        ("inv1", True, False),
        ("dom1", True, True),
        ("agg1", False, False),
    ])
    finals = ["dom1", "agg1"]

    result = summarize_trajectory(stages, rollouts, finals)

    # stages order
    assert [s["label"] for s in result["stages"]] == ["inv1", "dom1", "agg1"]

    # rollouts sorted
    assert [r["label"] for r in result["rollouts"]] == ["agg1", "dom1", "inv1"]

    # finals order preserved
    assert result["finals"] == ["dom1", "agg1"]

    # counts
    assert result["counts"]["stages"] == 3
    assert result["counts"]["rollouts"] == 3
    assert result["counts"]["delivered"] == 1
    assert result["counts"]["failed_rollouts"] == 2


def test_mode_result_includes_evidence(tmp_path):
    from harness2.core.recursion import ModeResult, Stage
    from harness2.core.spec import RunView

    result = ModeResult(
        mode="agg", task_id="t", k=1,
        stages=[Stage(label="agg1", dim="AGG", tree={}, fell_back=True)],
        rollouts={"agg1": RunView("agg1", "run", tmp_path, True, True)},
        finals=["agg1"],
    )
    data = result.to_dict()
    evidence = data["trajectory"]
    assert evidence["counts"] == {
        "stages": 1, "rollouts": 1, "delivered": 1, "failed_rollouts": 0,
    }
    assert evidence["stages"][0]["fell_back"] is True
    assert evidence["finals"] == ["agg1"]
    assert str(tmp_path) not in json.dumps(evidence)
    assert data["fell_back"] == ["agg1"]

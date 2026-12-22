import copy
from types import SimpleNamespace

from harness2.core.observation_recovery import recover_legacy_counts
from harness2.core.trajectory_contrast import compare_observations


def test_recovery_matches_current_contrast():
    rows = [
        {"label": "b", "ok": True, "delivered": False},
        {"label": "c", "ok": False, "delivered": False},
        {"label": "d", "ok": True, "delivered": True},
    ]
    trajectory = {"rollouts": rows, "finals": ["d", "c", "absent"]}
    base = [{"label": "b"}, {"label": "absent"}]
    before = copy.deepcopy((trajectory, base))
    views = {r["label"]: SimpleNamespace(**r) for r in rows}
    expected = compare_observations(views, ["b", "absent"], trajectory["finals"])["counts"]
    assert recover_legacy_counts(trajectory, base) == expected
    assert (trajectory, base) == before


def test_invalid_legacy_data_is_unknown():
    valid = {"rollouts": [{"label": "b", "ok": True, "delivered": True}], "finals": []}
    base = [{"label": "b"}]
    assert recover_legacy_counts(valid, []) is None
    assert recover_legacy_counts(valid, base * 2) is None
    assert recover_legacy_counts({**valid, "rollouts": valid["rollouts"] * 2}, base) is None
    assert recover_legacy_counts({**valid, "finals": [1]}, base) is None
    assert recover_legacy_counts({**valid, "rollouts": [{"label": "b", "ok": 1}]}, base) is None
    assert recover_legacy_counts({"rollouts": []}, base) is None

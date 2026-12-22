"""Tests for ``sum_observation_counts``."""

import copy
import pytest

from harness2.core.observation_totals import sum_observation_counts


_EMPTY = {k: 0 for k in ("missing", "failed", "not_delivered", "delivered")}
_ZEROS = {"baseline": dict(_EMPTY), "candidates": dict(_EMPTY)}


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

def _item(bm=1, bf=2, bnd=3, bd=4, cm=5, cf=6, cnd=7, cd=8):
    return {
        "baseline": {
            "missing": bm,
            "failed": bf,
            "not_delivered": bnd,
            "delivered": bd,
        },
        "candidates": {
            "missing": cm,
            "failed": cf,
            "not_delivered": cnd,
            "delivered": cd,
        },
    }


# ---------------------------------------------------------------------------
# Empty sequence
# ---------------------------------------------------------------------------

def test_empty_sequence():
    assert sum_observation_counts([]) == _ZEROS


# ---------------------------------------------------------------------------
# Single item
# ---------------------------------------------------------------------------

def test_single_item():
    result = sum_observation_counts([_item()])
    assert result == {
        "baseline": {"missing": 1, "failed": 2, "not_delivered": 3, "delivered": 4},
        "candidates": {"missing": 5, "failed": 6, "not_delivered": 7, "delivered": 8},
    }


# ---------------------------------------------------------------------------
# Multiple items
# ---------------------------------------------------------------------------

def test_multiple_items():
    items = [
        _item(bm=1, bf=0, bnd=0, bd=0, cm=1, cf=0, cnd=0, cd=0),
        _item(bm=2, bf=3, bnd=4, bd=5, cm=6, cf=7, cnd=8, cd=9),
        _item(bm=10, bf=20, bnd=30, bd=40, cm=50, cf=60, cnd=70, cd=80),
    ]
    result = sum_observation_counts(items)
    assert result == {
        "baseline": {"missing": 13, "failed": 23, "not_delivered": 34, "delivered": 45},
        "candidates": {"missing": 57, "failed": 67, "not_delivered": 78, "delivered": 89},
    }


def test_multiple_items_all_zeros():
    items = [_item(bm=0, bf=0, bnd=0, bd=0, cm=0, cf=0, cnd=0, cd=0) for _ in range(10)]
    assert sum_observation_counts(items) == _ZEROS


# ---------------------------------------------------------------------------
# Input not modified
# ---------------------------------------------------------------------------

def test_input_not_modified():
    item = _item()
    original = copy.deepcopy(item)
    sum_observation_counts([item])
    assert item == original


def test_empty_list_unchanged():
    items: list = []
    sum_observation_counts(items)
    assert items == []


# ---------------------------------------------------------------------------
# Invalid data – non-dict item
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_item", [None, "hello", 42, [1], (1, 2), True, False])
def test_invalid_item_type(bad_item):
    with pytest.raises(ValueError):
        sum_observation_counts([bad_item])


# ---------------------------------------------------------------------------
# Invalid data – missing side
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("side", ("baseline", "candidates"))
def test_missing_side(side):
    with pytest.raises(ValueError, match=f"'{side}'"):
        sum_observation_counts([{k: dict(_EMPTY) for k in ("baseline", "candidates") if k != side}])


# ---------------------------------------------------------------------------
# Invalid data – missing state key
# ---------------------------------------------------------------------------

def test_missing_state_key():
    partial = {"baseline": {"missing": 1}, "candidates": dict(_EMPTY)}
    with pytest.raises(ValueError, match="'failed'"):
        sum_observation_counts([partial])


# ---------------------------------------------------------------------------
# Invalid data – bool value (bool is subclass of int, must be rejected)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", [True, False])
def test_bool_value(value):
    bad = _item()
    bad["baseline"]["missing"] = value
    with pytest.raises(ValueError):
        sum_observation_counts([bad])


# ---------------------------------------------------------------------------
# Invalid data – negative value
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "side,key",
    [
        ("baseline", "missing"),
        ("baseline", "failed"),
        ("candidates", "not_delivered"),
        ("candidates", "delivered"),
    ],
)
def test_negative_value(side, key):
    bad = _item()
    bad[side][key] = -1
    with pytest.raises(ValueError):
        sum_observation_counts([bad])


# ---------------------------------------------------------------------------
# Invalid data – wrong value type (str, float, None)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["abc", 1.5, None])
def test_wrong_value_type(value):
    bad = _item()
    bad["baseline"]["missing"] = value
    with pytest.raises(ValueError):
        sum_observation_counts([bad])


# ---------------------------------------------------------------------------
# Invalid data – non-list input
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_items", [None, "abc", 42, {"a": 1}])
def test_non_list_input(bad_items):
    with pytest.raises(ValueError):
        sum_observation_counts(bad_items)


# ---------------------------------------------------------------------------
# Invalid data – side is not a dict
# ---------------------------------------------------------------------------

def test_side_not_dict():
    bad = _item()
    bad["baseline"] = [1, 2, 3]
    with pytest.raises(ValueError):
        sum_observation_counts([bad])


def test_tuple_sequence():
    assert sum_observation_counts((_item(),)) == sum_observation_counts([_item()])

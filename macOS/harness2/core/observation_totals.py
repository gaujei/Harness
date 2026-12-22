"""Observation totals – sum observation counts across multiple items."""

from collections.abc import Sequence


_REQUIRED_KEYS = ("missing", "failed", "not_delivered", "delivered")
_SIDES = ("baseline", "candidates")

# Zeroed state dict used when the input sequence is empty.
_EMPTY_STATES = {k: 0 for k in _REQUIRED_KEYS}


def _validate_counts(counts, label: str) -> dict:
    """Validate and return a *copy* of the counts mapping.

    Parameters
    ----------
    counts : any
        Expected to be a dict whose values are non-negative integers
        (excluding ``bool``) with exactly the four required keys.
    label : str
        Human-readable description of *counts* for error messages.

    Raises
    ------
    ValueError
        If *counts* is not a dict, does not have the required keys, or
        any value is invalid (bool, negative, wrong type).
    """
    if not isinstance(counts, dict):
        raise ValueError(f"{label} must be a dict, got {type(counts).__name__}")

    for key in _REQUIRED_KEYS:
        if key not in counts:
            raise ValueError(f"{label} is missing required key '{key}'")

    for key in _REQUIRED_KEYS:
        value = counts[key]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"{label}['{key}'] must be a non-negative integer, "
                f"got {type(value).__name__}: {value!r}"
            )
        if value < 0:
            raise ValueError(
                f"{label}['{key}'] must be non-negative, got {value}"
            )

    return {key: counts[key] for key in _REQUIRED_KEYS}


def _sum_sides(items: Sequence) -> dict:
    """Internal accumulator – build the side-level sums."""
    totals = {side: {key: 0 for key in _REQUIRED_KEYS} for side in _SIDES}

    for item in items:
        if not isinstance(item, dict):
            raise ValueError(
                f"Each item must be a dict, got {type(item).__name__}"
            )
        for side in _SIDES:
            if side not in item:
                raise ValueError(f"Item is missing required side '{side}'")
            counts = _validate_counts(item[side], f"Item['{side}']")
            for key in _REQUIRED_KEYS:
                totals[side][key] += counts[key]

    return totals


def sum_observation_counts(items):
    """Sum *missing*, *failed*, *not_delivered*, *delivered* across items.

    Parameters
    ----------
    items : list of dict
        Each element must be a dict with ``"baseline"`` and ``"candidates"``
        keys; each side maps to a dict with the four required state keys
        holding non-negative integers.

    Returns
    -------
    dict
        ``{"baseline": {…}, "candidates": {…}}`` with summed counts.
        Empty *items* yields all zeros.

    Raises
    ------
    ValueError
        On any invalid item, side, count key, or count value.
    """
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        raise ValueError(
            f"items must be a list, got {type(items).__name__}"
        )

    return _sum_sides(items)

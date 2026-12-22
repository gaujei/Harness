"""Summarise a single trajectory for JSON serialisation.

Public API
----------
summarize_trajectory(stages, rollouts, finals) -> dict

This function extracts only explicitly-known fields from stage and rollout
objects so that *ModeResult.to_dict* (and any downstream consumers) can
serialise evidence without leaking private details, paths, or error text.
"""

from __future__ import annotations

from typing import Any


def summarize_trajectory(
    stages: list[Any],
    rollouts: dict[str, Any],
    finals: list[str],
) -> dict:
    """Return a JSON-serialisable summary of one trajectory.

    Parameters
    ----------
    stages:
        Sequence of stage-like objects carrying at least ``label``, ``dim``,
        ``kept_base``, ``fell_back``, and ``execution_failed``.
    rollouts:
        Mapping from rollout label to rollout-like objects carrying at least
        ``label``, ``ok``, and ``delivered``.
    finals:
        List of rollout labels that represent final outcomes (preserves
        input order).

    Returns
    -------
    dict
        JSON-serialisable summary containing ``stages``, ``rollouts``,
        ``finals``, and ``counts``.
    """
    # -- stages -------------------------------------------------------------
    stage_entries: list[dict[str, Any]] = []
    for s in stages:
        stage_entries.append(
            {
                "label": s.label,
                "dim": s.dim,
                "kept_base": bool(s.kept_base),
                "fell_back": bool(s.fell_back),
                "execution_failed": bool(s.execution_failed),
            }
        )

    # -- rollouts (sorted by label) -----------------------------------------
    rollout_entries: list[dict[str, Any]] = []
    for label in sorted(rollouts):
        rv = rollouts[label]
        rollout_entries.append(
            {
                "label": rv.label,
                "ok": bool(rv.ok),
                "delivered": bool(rv.delivered),
            }
        )

    # -- counts -------------------------------------------------------------
    delivered_count = sum(1 for rv in rollouts.values() if rv.ok and rv.delivered)
    failed_rollout_count = sum(1 for rv in rollouts.values() if not rv.ok or not rv.delivered)

    return {
        "stages": stage_entries,
        "rollouts": rollout_entries,
        "finals": list(finals),
        "counts": {
            "stages": len(stages),
            "rollouts": len(rollouts),
            "delivered": delivered_count,
            "failed_rollouts": failed_rollout_count,
        },
    }

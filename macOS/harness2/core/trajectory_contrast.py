"""Trajectory contrast observation module.

Pure function compare_observations records what happened across two
label sequences without inferring winners, scores, or reasons.
"""

from typing import Any, Protocol


class RunView(Protocol):
    """Minimal protocol describing the telemetry surface needed by
    compare_observations: read-only *ok* and *delivered* booleans.

    Any object (dataclass, namedtuple, SimpleNamespace, etc.) that
    exposes these two bool attributes satisfies the protocol.
    """

    @property
    def ok(self) -> bool: ...

    @property
    def delivered(self) -> bool: ...


def compare_observations(
    rollouts: dict[str, RunView],
    baseline_labels: list[str],
    candidate_labels: list[str],
) -> dict[str, Any]:
    """Compare observations across two label sequences.

    Parameters
    ----------
    rollouts : dict[str, RunView]
        Mapping from label string to an object satisfying the
        *RunView* protocol (must expose ``ok`` and ``delivered``).
    baseline_labels : list[str]
        Ordered list of labels to observe for the baseline side.
    candidate_labels : list[str]
        Ordered list of labels to observe for the candidate side.

    Returns
    -------
    dict
        JSON-serialisable dictionary with keys ``baseline``,
        ``candidates``, and ``counts``.  No extra metadata, paths,
        error traces, or notes are included.
    """

    def _classify(runview: "RunView") -> str:
        if runview.ok and runview.delivered:
            return "delivered"
        if not runview.ok:
            return "failed"
        return "not_delivered"

    def _records(labels: list[str]) -> list[dict[str, str]]:
        return [
            {"label": label, "state": _classify(rollouts[label])}
            if label in rollouts
            else {"label": label, "state": "missing"}
            for label in labels
        ]

    def _state_counts(labels: list[str]) -> dict[str, int]:
        counts = {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0}
        for label in labels:
            state = (
                _classify(rollouts[label]) if label in rollouts else "missing"
            )
            counts[state] += 1
        return counts

    return {
        "baseline": _records(baseline_labels),
        "candidates": _records(candidate_labels),
        "counts": {
            "baseline": _state_counts(baseline_labels),
            "candidates": _state_counts(candidate_labels),
        },
    }

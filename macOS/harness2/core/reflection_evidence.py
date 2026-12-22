"""Reflection evidence – write compare_observations results to JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .trajectory_contrast import compare_observations


def write_contrast(
    context_root: Path,
    rollouts: dict[str, Any],
    baseline_labels: list[str],
    candidate_labels: list[str],
) -> Path:
    """Call *compare_observations* and persist the result as JSON.

    Parameters
    ----------
    context_root : Path
        An existing directory used as the destination for ``contrast.json``.
    rollouts : dict[str, Any]
        Mapping from label to an object with ``ok`` and ``delivered`` attrs.
    baseline_labels : list[str]
        Labels for the baseline side.
    candidate_labels : list[str]
        Labels for the candidate side.

    Returns
    -------
    Path
        The path to the written ``contrast.json``.
    """
    result = compare_observations(rollouts, baseline_labels, candidate_labels)

    output_path = context_root / "contrast.json"
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path

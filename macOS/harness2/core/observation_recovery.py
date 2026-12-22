"""Recover observation counts from legacy trajectory summaries."""
from types import SimpleNamespace

from .trajectory_contrast import compare_observations


def recover_legacy_counts(trajectory, base):
    """Return counts when the recorded labels and observations are usable."""
    if not isinstance(trajectory, dict) or not isinstance(base, list) or not base:
        return None
    rollouts = trajectory.get("rollouts")
    finals = trajectory.get("finals")
    if not isinstance(rollouts, list) or not isinstance(finals, list):
        return None
    if not all(isinstance(label, str) for label in finals) or len(set(finals)) != len(finals):
        return None
    labels = []
    for item in base:
        if not isinstance(item, dict) or not isinstance(item.get("label"), str):
            return None
        labels.append(item["label"])
    if len(set(labels)) != len(labels):
        return None
    views = {}
    for item in rollouts:
        if not isinstance(item, dict) or not isinstance(item.get("label"), str):
            return None
        label = item["label"]
        if label in views or not isinstance(item.get("ok"), bool) or not isinstance(item.get("delivered"), bool):
            return None
        views[label] = SimpleNamespace(ok=item["ok"], delivered=item["delivered"])
    return compare_observations(views, labels, finals)["counts"]

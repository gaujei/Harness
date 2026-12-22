"""Format observation counts into a short Markdown summary.

Pure function ``format_observation_counts`` reads the ``counts``
sub-dictionary produced by ``trajectory_contrast.compare_observations``
and renders a brief, neutral Markdown listing of both sides' four
state tallies.  No inferences about quality or winners are made.
"""

from typing import Any


def format_observation_counts(contrast: dict[str, Any]) -> str:
    """Render *counts* from *compare_observations* as neutral Markdown.

    Parameters
    ----------
    contrast : dict
        The full output of ``compare_observations``.  Only the nested
        *counts* → {baseline, candidates} → {missing, failed,
        not_delivered, delivered} sub-dict is used.

    Returns
    -------
    str
        A short Markdown string with two side-by-side count tables,
        or an empty string when data is missing or invalid.
    """

    if not isinstance(contrast, dict):
        return ""
    counts: Any = contrast.get("counts")
    if not isinstance(counts, dict):
        return ""

    baseline: Any = counts.get("baseline")
    candidates: Any = counts.get("candidates")
    if not isinstance(baseline, dict) or not isinstance(candidates, dict):
        return ""

    keys = ("missing", "failed", "not_delivered", "delivered")
    values: dict[str, int] = {}
    for side in ("baseline", "candidates"):
        raw = (baseline if side == "baseline" else candidates)
        side_vals: dict[str, int] = {}
        for k in keys:
            v = raw.get(k)
            # Reject booleans explicitly (bool is subclass of int).
            if isinstance(v, bool):
                return ""
            if not isinstance(v, int) or v < 0:
                return ""
            side_vals[k] = v
        values[side] = side_vals

    lines: list[str] = []
    for label, vals in [("Baseline", values["baseline"]),
                        ("Candidates", values["candidates"])]:
        lines.append(f"### {label}")
        lines.append("")
        lines.append("| Category | Count |")
        lines.append("|----------|-------|")
        for k in keys:
            lines.append(f"| {k} | {vals[k]} |")
        lines.append("")

    return "\n".join(lines)

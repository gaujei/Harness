def format_coverage(result):
    """Format coverage result into a human-readable string.

    Args:
        result: dict output from run_sweep.

    Returns:
        A string with one line per mode that has valid observation counts,
        joined by newlines.  Empty string if no data.
    """
    if not isinstance(result, dict):
        return ""
    modes = result.get("modes")
    observation_tasks = result.get("observation_tasks")
    observation_unknown_tasks = result.get("observation_unknown_tasks")

    if not isinstance(modes, (list, tuple)) or not isinstance(observation_tasks, dict) or not isinstance(observation_unknown_tasks, dict):
        return ""

    def _is_valid_count(value):
        """Return True if value is a non-negative integer (bool excluded)."""
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0

    lines = []
    for mode in modes:
        if not isinstance(mode, str):
            continue
        known = observation_tasks.get(mode)
        unknown = observation_unknown_tasks.get(mode)
        if _is_valid_count(known) and _is_valid_count(unknown):
            lines.append(f"Observations {mode}: {known} known, {unknown} unknown")

    return "\n".join(lines)

def format_observation_states(result, modes):
    """Format observation states for given modes.

    Args:
        result: dict with key "observation_counts" mapping mode -> {
            "baseline": {"missing": int, "failed": int, "not_delivered": int, "delivered": int},
            "candidates": {"missing": int, "failed": int, "not_delivered": int, "delivered": int}
        }
        modes: list of mode strings in preferred output order

    Returns:
        Newline-joined string of formatted lines.
    """
    if not isinstance(result, dict):
        return ""
    observation_counts = result.get("observation_counts")
    if not isinstance(observation_counts, dict):
        return ""

    fields = ["delivered", "not_delivered", "failed", "missing"]
    parts = []

    for mode in modes:
        mode_data = observation_counts.get(mode)
        if not isinstance(mode_data, dict):
            continue

        roles = ("baseline", "candidates")
        if any(not isinstance(mode_data.get(role), dict) for role in roles):
            continue
        if any(type(mode_data[role].get(field)) is not int or mode_data[role][field] < 0
               for role in roles for field in fields):
            continue
        for role in roles:
            values = mode_data[role]
            parts.append("Observations {} {}: {}".format(
                mode, role, ", ".join("{}={}".format(f, values[f]) for f in fields)
            ))

    return "\n".join(parts)

"""Filter and align coverage summary dicts for specified modes."""


def coverage_summary(known, unknown, modes):
    """Return ``(known_out, unknown_out)`` for the given ``modes``.

    * Only keys listed in ``modes`` appear in the output.
    * If a mode is present in ``unknown`` but missing from ``known``,
      the known value defaults to ``0``.
    * If a mode is missing from ``unknown``, it is silently skipped
      (no value is guessed).
    * Both sides must be valid non-negative integers; ``bool`` values are
      rejected even though ``bool`` is a subclass of ``int``.
    * The original input dicts are never modified.

    Parameters
    ----------
    known : dict
        mode -> non-negative int (may be a subset of *modes*).
    unknown : dict
        mode -> non-negative int (may be a subset of *modes*).
    modes : iterable of str
        The set of mode names to include in the output.

    Returns
    -------
    tuple(dict, dict)
        ``(known_out, unknown_out)`` – aligned dicts for every mode that
        exists in ``unknown``.
    """

    def _validate_non_negative_int(value):
        # bool is a subclass of int; reject it explicitly.
        if type(value) is not int:
            raise TypeError(
                f"expected non-negative int, got {type(value).__name__}"
            )
        if value < 0:
            raise ValueError("expected non-negative int, got negative value")

    known_out = {}
    unknown_out = {}

    for mode in modes:
        if mode not in unknown:
            # Skip modes not present in unknown – do not guess.
            continue

        unk_val = unknown[mode]
        _validate_non_negative_int(unk_val)
        unknown_out[mode] = unk_val

        if mode in known:
            known_val = known[mode]
            _validate_non_negative_int(known_val)
            known_out[mode] = known_val
        else:
            # Known is missing but unknown has a value → default to 0.
            known_out[mode] = 0

    return known_out, unknown_out

"""Usage record for tracking token usage in AI model interactions.

Stores raw values independently and computes totals using inclusion flags.
Estimated and actual totals are calculated separately without mixing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Optional


# ── Integer fields that must reject bool ──────────────────────────────
_INT_FIELDS = (
    "source_input",
    "cache_input",
    "reasoning_raw",
    "output",
    "est_source_input",
    "est_cache_input",
    "est_reasoning_raw",
    "est_output",
)

# ── Flag fields (bool only) ───────────────────────────────────────────
_FLAG_FIELDS = (
    "cache_in_input",
    "reasoning_in_output",
    "est_cache_in_input",
    "est_reasoning_in_output",
)


@dataclass(frozen=True, eq=True)
class UsageRecord:
    """Immutable usage-record dataclass.

    All numeric fields are non-negative *int* (not ``bool``) or ``None``.
    Two flags indicate whether cache / reasoning are already included in
    their respective parent fields.  Estimated and actual totals are
    computed independently from each other.

    Validation rules
    ----------------
    * Flags must be consistent with the raw values (subset ⊆ total).
    * A flag that is ``True`` but whose subset exceeds the parent → invalid.
    * A flag that is ``False`` but the raw value does not exist (None) → invalid.
    * Any ``None`` requirement in a computation path yields ``None`` result.
    """

    source: Optional[str] = None  # Unknown when the backend did not report a source.

    def __post_init__(self) -> None:
        if self.source is not None and (not isinstance(self.source, str) or not self.source.strip()):
            raise ValueError("source must be a non-blank string or None")
        self.validate(**{f.name: getattr(self, f.name) for f in fields(self)})

    # ── Actual (directly recorded) fields ───────────────────────────
    source_input: Optional[int] = None          # raw source / input token count
    cache_input: Optional[int] = None           # raw cache token count
    reasoning_raw: Optional[int] = None         # raw reasoning token count
    output: Optional[int] = None                # raw output token count

    cache_in_input: Optional[bool] = None       # True → cache already in source_input
    reasoning_in_output: Optional[bool] = None  # True → reasoning already in output

    # ── Estimated fields (independent from actual) ──────────────────
    est_source_input: Optional[int] = None
    est_cache_input: Optional[int] = None
    est_reasoning_raw: Optional[int] = None
    est_output: Optional[int] = None

    est_cache_in_input: Optional[bool] = None
    est_reasoning_in_output: Optional[bool] = None

    # ── Construction helpers ────────────────────────────────────────
    @classmethod
    def validate(cls, **kwargs: object) -> None:
        """Validate field types and flag consistency *before* creating record.

        Raises
        ------
        TypeError
            If a numeric field is ``bool`` or negative.
        ValueError
            If flags and values are inconsistent (e.g. subset > total).
        """
        for fname, val in kwargs.items():
            if fname in _INT_FIELDS:
                if val is not None and isinstance(val, bool):
                    raise TypeError(
                        f"{fname}: bool is rejected, use int or None"
                    )
                if val is not None and not isinstance(val, int):
                    raise TypeError(
                        f"{fname} must be non-negative int or None, got {val!r}"
                    )
                if val is not None and val < 0:
                    raise ValueError(
                        f"{fname} must be non-negative, got {val}"
                    )
            if fname in _FLAG_FIELDS:
                if val is not None and not isinstance(val, bool):
                    raise TypeError(
                        f"{fname} must be bool or None, got {val!r}"
                    )

        # Flag / value consistency checks (subset must not exceed total)
        if kwargs.get("cache_in_input") is True:
            src = kwargs.get("source_input")
            if src is not None and kwargs.get("cache_input") is not None and kwargs["cache_input"] > src:
                raise ValueError(
                    "cache_in_input=True but cache_input > source_input"
                )
        if kwargs.get("reasoning_in_output") is True:
            out = kwargs.get("output")
            if out is not None and kwargs.get("reasoning_raw") is not None and kwargs["reasoning_raw"] > out:
                raise ValueError(
                    "reasoning_in_output=True but reasoning_raw > output"
                )
        if kwargs.get("est_cache_in_input") is True:
            src = kwargs.get("est_source_input")
            if src is not None and kwargs.get("est_cache_input") is not None and kwargs["est_cache_input"] > src:
                raise ValueError(
                    "est_cache_in_input=True but est_cache_input > est_source_input"
                )
        if kwargs.get("est_reasoning_in_output") is True:
            out = kwargs.get("est_output")
            if out is not None and kwargs.get("est_reasoning_raw") is not None and kwargs["est_reasoning_raw"] > out:
                raise ValueError(
                    "est_reasoning_in_output=True but est_reasoning_raw > est_output"
                )

    @classmethod
    def create(cls, **kwargs: object) -> "UsageRecord":
        """Validate then build a ``UsageRecord``."""
        cls.validate(**kwargs)
        return cls(**kwargs)  # type: ignore[arg-type]

    # ── Actual computation ──────────────────────────────────────────
    def input_total(self) -> Optional[int]:
        """Actual total token count for *input* side.

        Returns ``None`` when a required field is missing or inconsistent.
        """
        if self.cache_in_input is None:
            return None

        # source_input must exist when cache_in_input is True or the only input
        if self.source_input is None:
            return None

        result = self.source_input  # type: ignore[union-attr]

        if not self.cache_in_input:
            if self.cache_input is None:
                return None
            result += self.cache_input

        return result

    def output_total(self) -> Optional[int]:
        """Actual total token count for *output* side."""
        if self.reasoning_in_output is None:
            return None

        if self.output is None:
            return None

        result = self.output  # type: ignore[union-attr]

        if not self.reasoning_in_output:
            if self.reasoning_raw is None:
                return None
            result += self.reasoning_raw

        return result

    def actual_total(self) -> Optional[int]:
        """Actual grand total = input_total + output_total.

        Returns ``None`` if either subtotal cannot be computed
        (unknown field or overlap problem).  Never mixes estimated values.
        """
        a = self.input_total()
        if a is None:
            return None
        b = self.output_total()
        if b is None:
            return None
        return a + b

    # ── Estimated computation ───────────────────────────────────────
    def est_input_total(self) -> Optional[int]:
        """Estimated total token count for *input* side (estimates only)."""
        if self.est_cache_in_input is None:
            return None

        if self.est_source_input is None:
            return None

        result = self.est_source_input  # type: ignore[union-attr]

        if not self.est_cache_in_input:
            if self.est_cache_input is None:
                return None
            result += self.est_cache_input

        return result

    def est_output_total(self) -> Optional[int]:
        """Estimated total token count for *output* side (estimates only)."""
        if self.est_reasoning_in_output is None:
            return None

        if self.est_output is None:
            return None

        result = self.est_output  # type: ignore[union-attr]

        if not self.est_reasoning_in_output:
            if self.est_reasoning_raw is None:
                return None
            result += self.est_reasoning_raw

        return result

    def estimated_total(self) -> Optional[int]:
        """Estimated grand total = est_input_total + est_output_total.

        Returns ``None`` when a required estimate is missing or
        inconsistent.  Never mixes with actual values.
        """
        a = self.est_input_total()
        if a is None:
            return None
        b = self.est_output_total()
        if b is None:
            return None
        return a + b


def from_codex_usage(usage: Mapping[str, object]) -> UsageRecord:
    """Convert the usage object from one Codex turn.completed event.

    Cached input and reasoning output are subsets of their respective totals.
    Missing fields remain unknown. The caller is responsible for counting each
    completed turn once.
    """
    if not isinstance(usage, Mapping):
        raise TypeError("Codex usage must be a mapping")
    return UsageRecord(
        source="codex.turn.completed",
        source_input=usage.get("input_tokens"),  # type: ignore[arg-type]
        cache_input=usage.get("cached_input_tokens"),  # type: ignore[arg-type]
        output=usage.get("output_tokens"),  # type: ignore[arg-type]
        reasoning_raw=usage.get("reasoning_output_tokens"),  # type: ignore[arg-type]
        cache_in_input=True,
        reasoning_in_output=True,
    )

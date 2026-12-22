"""Tests for :func:`observation_notes.format_observation_counts`."""


from harness2.core.observation_notes import format_observation_counts


# ── fixtures ──────────────────────────────────────────────────────

def _make_counts(baseline: dict[str, int],
                 candidates: dict[str, int]) -> dict:
    return {"counts": {"baseline": baseline, "candidates": candidates}}


# ── valid data ────────────────────────────────────────────────────

class TestValid:
    def test_basic_counts(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 1, "not_delivered": 2, "delivered": 7},
            {"missing": 0, "failed": 0, "not_delivered": 3, "delivered": 6},
        )
        result = format_observation_counts(contrast)
        assert "### Baseline" in result
        assert "### Candidates" in result
        # All four categories appear for each side.
        for cat in ("missing", "failed", "not_delivered", "delivered"):
            assert f"| {cat} |" in result

    def test_output_contains_correct_values(self):
        contrast = _make_counts(
            {"missing": 2, "failed": 3, "not_delivered": 0, "delivered": 5},
            {"missing": 1, "failed": 0, "not_delivered": 4, "delivered": 8},
        )
        result = format_observation_counts(contrast)
        # Baseline numbers.
        assert "| missing | 2 |" in result
        assert "| failed | 3 |" in result
        assert "| not_delivered | 0 |" in result
        assert "| delivered | 5 |" in result
        # Candidates numbers.
        assert "| missing | 1 |" in result
        assert "| failed | 0 |" in result
        assert "| not_delivered | 4 |" in result
        assert "| delivered | 8 |" in result


# ── zero counts ───────────────────────────────────────────────────

class TestZeroCounts:
    def test_all_zeros(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
        )
        result = format_observation_counts(contrast)
        assert result != ""
        assert "| missing | 0 |" in result
        assert "| delivered | 0 |" in result


# ── missing / wrong fields ───────────────────────────────────────

class TestMissingFields:
    def test_empty_input(self):
        assert format_observation_counts({}) == ""

    def test_missing_counts_key(self):
        contrast = {"baseline": [], "candidates": []}
        assert format_observation_counts(contrast) == ""

    def test_counts_not_dict(self):
        assert format_observation_counts({"counts": "bad"}) == ""

    def test_missing_baseline_sub(self):
        contrast = _make_counts({}, {"missing": 0, "failed": 0,
                                       "not_delivered": 0, "delivered": 0})
        assert format_observation_counts(contrast) == ""

    def test_missing_key_within_side(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 0},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
        )
        assert format_observation_counts(contrast) == ""

    def test_baseline_not_dict(self):
        contrast = _make_counts("bad",
                                {"missing": 0, "failed": 0,
                                 "not_delivered": 0, "delivered": 0})
        assert format_observation_counts(contrast) == ""


# ── negative numbers ──────────────────────────────────────────────

class TestNegativeNumbers:
    def test_negative_baseline(self):
        contrast = _make_counts(
            {"missing": -1, "failed": 0, "not_delivered": 0, "delivered": 0},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
        )
        assert format_observation_counts(contrast) == ""

    def test_negative_candidates(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
            {"missing": 0, "failed": -3, "not_delivered": 0, "delivered": 0},
        )
        assert format_observation_counts(contrast) == ""


# ── boolean values (bool is subclass of int, must reject) ────────

class TestBoolValues:
    def test_bool_in_baseline(self):
        contrast = _make_counts(
            {"missing": True, "failed": 0, "not_delivered": 0, "delivered": 0},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
        )
        assert format_observation_counts(contrast) == ""

    def test_bool_in_candidates(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
            {"missing": 0, "failed": False, "not_delivered": 0, "delivered": 0},
        )
        assert format_observation_counts(contrast) == ""

    def test_bool_false_still_rejected(self):
        contrast = _make_counts(
            {"missing": False, "failed": 0, "not_delivered": 0, "delivered": 0},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 0},
        )
        assert format_observation_counts(contrast) == ""


# ── extra fields must not leak ───────────────────────────────────

class TestExtraFieldsNoLeak:
    def test_label_not_in_output(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 1, "not_delivered": 0, "delivered": 5,
             "label": "SECRET"},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 3},
        )
        result = format_observation_counts(contrast)
        assert "SECRET" not in result

    def test_private_metadata_not_in_output(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 1, "not_delivered": 0, "delivered": 5},
            {
                "missing": 0, "failed": 0, "not_delivered": 0,
                "delivered": 3, "_internal_note": "leak_me"},
        )
        result = format_observation_counts(contrast)
        assert "leak_me" not in result

    def test_extra_keys_in_baseline_ok_but_no_leak(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 1, "not_delivered": 0, "delivered": 5,
             "extra": "should_not_appear"},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 3},
        )
        result = format_observation_counts(contrast)
        assert "should_not_appear" not in result


# ── no inference or quality claims ───────────────────────────────

class TestNoInference:
    def test_no_winner_mentioned(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 1, "not_delivered": 0, "delivered": 5},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 3},
        )
        result = format_observation_counts(contrast)
        lower = result.lower()
        for word in ("better", "worse", "winner", "loser", "superior",
                      "inferior", "outperform"):
            assert word not in lower, f"'{word}' should not appear"

    def test_no_quality_assessment(self):
        contrast = _make_counts(
            {"missing": 0, "failed": 1, "not_delivered": 0, "delivered": 5},
            {"missing": 0, "failed": 0, "not_delivered": 0, "delivered": 3},
        )
        result = format_observation_counts(contrast)
        lower = result.lower()
        for word in ("quality", "good", "bad", "recommend", "should"):
            assert word not in lower, f"'{word}' should not appear"


def test_non_dict_input():
    assert format_observation_counts(None) == ""

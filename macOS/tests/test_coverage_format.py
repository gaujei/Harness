import unittest

from harness2.cli.coverage_format import format_coverage


class TestFormatCoverage(unittest.TestCase):
    """Tests for format_coverage(result) -> str."""

    def _base(self, extra=None):
        return {
            "modes": ["a", "b"],
            "observation_tasks": {"a": 1, "b": 2},
            "observation_unknown_tasks": {"a": 3, "b": 4},
            **(extra or {}),
        }

    # --- order ---
    def test_order_preserved(self):
        result = {
            "modes": ["x", "y", "z"],
            "observation_tasks": {"x": 1, "y": 2, "z": 3},
            "observation_unknown_tasks": {"x": 10, "y": 20, "z": 30},
        }
        expected = (
            "Observations x: 1 known, 10 unknown\n"
            "Observations y: 2 known, 20 unknown\n"
            "Observations z: 3 known, 30 unknown"
        )
        self.assertEqual(format_coverage(result), expected)

    # --- zero ---
    def test_zero_values(self):
        result = {
            "modes": ["m"],
            "observation_tasks": {"m": 0},
            "observation_unknown_tasks": {"m": 0},
        }
        self.assertEqual(format_coverage(result), "Observations m: 0 known, 0 unknown")

    # --- missing fields ---
    def test_missing_modes(self):
        self.assertEqual(format_coverage({}), "")
        self.assertEqual(
            format_coverage({"observation_tasks": {}, "observation_unknown_tasks": {}}), ""
        )

    def test_missing_task_maps(self):
        result = {"modes": ["a"]}
        self.assertEqual(format_coverage(result), "")

    def test_missing_single_mode(self):
        result = {
            "modes": ["a", "b"],
            "observation_tasks": {"a": 1},
            "observation_unknown_tasks": {"a": 2},
        }
        # only "a" is present; "b" is missing -> skip "b"
        self.assertEqual(format_coverage(result), "Observations a: 1 known, 2 unknown")

    # --- bool (should NOT be treated as int) ---
    def test_bool_not_int(self):
        result = {
            "modes": ["a"],
            "observation_tasks": {"a": True},
            "observation_unknown_tasks": {"a": False},
        }
        self.assertEqual(format_coverage(result), "")

    def test_one_bool_one_int(self):
        result = {
            "modes": ["a"],
            "observation_tasks": {"a": 5},
            "observation_unknown_tasks": {"a": True},
        }
        self.assertEqual(format_coverage(result), "")

    # --- negative numbers ---
    def test_negative_known(self):
        result = {
            "modes": ["a"],
            "observation_tasks": {"a": -1},
            "observation_unknown_tasks": {"a": 5},
        }
        self.assertEqual(format_coverage(result), "")

    def test_negative_unknown(self):
        result = {
            "modes": ["a"],
            "observation_tasks": {"a": 5},
            "observation_unknown_tasks": {"a": -3},
        }
        self.assertEqual(format_coverage(result), "")

    def test_both_negative(self):
        result = {
            "modes": ["a"],
            "observation_tasks": {"a": -1},
            "observation_unknown_tasks": {"a": -2},
        }
        self.assertEqual(format_coverage(result), "")

    # --- empty string result (no valid data) ---
    def test_empty_modes(self):
        result = {
            "modes": [],
            "observation_tasks": {},
            "observation_unknown_tasks": {},
        }
        self.assertEqual(format_coverage(result), "")

    # --- all valid, mixed modes ---
    def test_all_modes_valid(self):
        result = {
            "modes": ["p", "q"],
            "observation_tasks": {"p": 10, "q": 0},
            "observation_unknown_tasks": {"p": 0, "q": 7},
        }
        expected = "Observations p: 10 known, 0 unknown\nObservations q: 0 known, 7 unknown"
        self.assertEqual(format_coverage(result), expected)


if __name__ == "__main__":
    unittest.main()


def test_invalid_containers():
    assert format_coverage(None) == ""
    assert format_coverage({"modes": ["a"], "observation_tasks": [], "observation_unknown_tasks": {}}) == ""

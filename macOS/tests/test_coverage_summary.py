"""Tests for coverage_summary.coverage_summary."""

import unittest

from harness2.core.coverage_summary import coverage_summary


class CoverageSummaryTest(unittest.TestCase):

    # ── basic happy path ──────────────────────────────────────────────
    def test_known_and_unknown_both_present(self):
        known = {"a": 10, "b": 20}
        unknown = {"a": 2, "b": 5}
        modes = ["a", "b"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {"a": 10, "b": 20})
        self.assertEqual(u_out, {"a": 2, "b": 5})

    # ── known missing, unknown has value → known defaults to 0 ───────
    def test_known_missing_unknown_present(self):
        known = {"a": 10}
        unknown = {"a": 2, "b": 5}
        modes = ["a", "b"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {"a": 10, "b": 0})
        self.assertEqual(u_out, {"a": 2, "b": 5})

    # ── unknown missing → mode is skipped entirely ───────────────────
    def test_unknown_missing_mode_skipped(self):
        known = {"a": 10, "c": 30}
        unknown = {"a": 2}
        modes = ["a", "b", "c"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        # 'b' missing from unknown → skipped; 'c' missing → skipped.
        self.assertEqual(k_out, {"a": 10})
        self.assertEqual(u_out, {"a": 2})

    # ── completely empty (all-unknown set) ───────────────────────────
    def test_completely_unknown(self):
        known = {}
        unknown = {"x": 3, "y": 7}
        modes = ["x", "y"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {"x": 0, "y": 0})
        self.assertEqual(u_out, {"x": 3, "y": 7})

    # ── zero values (known and unknown both 0) ───────────────────────
    def test_zero_values(self):
        known = {"a": 0}
        unknown = {"a": 0}
        modes = ["a"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {"a": 0})
        self.assertEqual(u_out, {"a": 0})

    # ── partial missing: some known absent, others present ───────────
    def test_partial_missing(self):
        known = {"a": 10}
        unknown = {"a": 2, "b": 5, "c": 0}
        modes = ["a", "b", "c"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {"a": 10, "b": 0, "c": 0})
        self.assertEqual(u_out, {"a": 2, "b": 5, "c": 0})

    # ── bool values are rejected ─────────────────────────────────────
    def test_bool_rejected_known(self):
        known = {"a": True}
        unknown = {"a": 2}
        modes = ["a"]

        with self.assertRaises(TypeError):
            coverage_summary(known, unknown, modes)

    def test_bool_rejected_unknown(self):
        known = {"a": 10}
        unknown = {"a": True}
        modes = ["a"]

        with self.assertRaises(TypeError):
            coverage_summary(known, unknown, modes)

    def test_bool_rejected_both(self):
        known = {"a": True}
        unknown = {"a": True}
        modes = ["a"]

        with self.assertRaises(TypeError):
            coverage_summary(known, unknown, modes)

    # ── extra modes in `modes` list that are absent from both dicts ─
    def test_extra_modes_absent_from_both(self):
        known = {"a": 10}
        unknown = {"a": 2}
        modes = ["a", "z"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        # 'z' absent from unknown → skipped.
        self.assertEqual(k_out, {"a": 10})
        self.assertEqual(u_out, {"a": 2})

    # ── extra modes in `modes` with some present, some absent ───────
    def test_extra_modes_mixed(self):
        known = {"a": 10}
        unknown = {"a": 2, "b": 5}
        modes = ["a", "b", "z"]

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {"a": 10, "b": 0})
        self.assertEqual(u_out, {"a": 2, "b": 5})

    # ── negative values are rejected ─────────────────────────────────
    def test_negative_known(self):
        known = {"a": -1}
        unknown = {"a": 2}
        modes = ["a"]

        with self.assertRaises(ValueError):
            coverage_summary(known, unknown, modes)

    def test_negative_unknown(self):
        known = {"a": 10}
        unknown = {"a": -5}
        modes = ["a"]

        with self.assertRaises(ValueError):
            coverage_summary(known, unknown, modes)

    # ── input dicts are not modified ─────────────────────────────────
    def test_input_not_modified(self):
        known = {"a": 10}
        unknown = {"a": 2, "b": 5}

        known_copy = dict(known)
        unknown_copy = dict(unknown)

        coverage_summary(known, unknown, ["a", "b"])

        self.assertEqual(known, known_copy)
        self.assertEqual(unknown, unknown_copy)

    # ── empty inputs and empty modes ─────────────────────────────────
    def test_empty_everything(self):
        known = {}
        unknown = {}
        modes = []

        k_out, u_out = coverage_summary(known, unknown, modes)

        self.assertEqual(k_out, {})
        self.assertEqual(u_out, {})

    # ── string type in values is rejected ───────────────────────────
    def test_string_value_rejected(self):
        known = {"a": "ten"}
        unknown = {"a": 2}
        modes = ["a"]

        with self.assertRaises(TypeError):
            coverage_summary(known, unknown, modes)

    # ── float value rejected ─────────────────────────────────────────
    def test_float_value_rejected(self):
        known = {"a": 10.5}
        unknown = {"a": 2}
        modes = ["a"]

        with self.assertRaises(TypeError):
            coverage_summary(known, unknown, modes)


if __name__ == "__main__":
    unittest.main()

# Copyright 2026 Harness² macOS Adaptation Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for CLI modules (TEST-09).

macOS adaptation notes:
    - Tests cover CLI argument parsing and stub command functions.
    - Tests verify CLI help output and error handling.
"""

import subprocess
import sys

from harness2.cli._common import (
    BENCHES,
    SUBSTRATES,
    WB_SUBSETS,
    HelpFormatter,
    add_cell_args,
    add_modes_arg,
    add_run_identity_args,
    mode_label,
    parse_modes,
)


class TestCLIConstants:
    """Test CLI module constants."""

    def test_benches_contains_expected(self):
        """BENCHES should contain expected benchmark names."""
        assert "jb" in BENCHES
        assert "wb" in BENCHES
        assert "lab" in BENCHES

    def test_substrates_contains_expected(self):
        """SUBSTRATES should contain expected substrate names."""
        assert "oc" in SUBSTRATES
        assert "cx" in SUBSTRATES

    def test_wb_subsets_contains_expected(self):
        """WB_SUBSETS should contain expected WorkBuddy subsets."""
        assert "office" in WB_SUBSETS
        assert "web" in WB_SUBSETS
        assert "code" in WB_SUBSETS


class TestCLIHelpers:
    """Test CLI helper functions."""

    def test_help_formatter_inherits_expected(self):
        """HelpFormatter should inherit from expected formatters."""
        import argparse

        assert issubclass(HelpFormatter, argparse.ArgumentDefaultsHelpFormatter)
        assert issubclass(HelpFormatter, argparse.RawDescriptionHelpFormatter)

    def test_add_cell_args_creates_arguments(self, capsys):
        """add_cell_args should add --bench, --subset, --substrate arguments."""
        import argparse

        parser = argparse.ArgumentParser()
        group = parser.add_argument_group("test")
        add_cell_args(group)
        # Verify arguments are added (parse should fail without --bench)
        with pytest.raises(SystemExit):
            parser.parse_args([])

    def test_add_modes_arg_creates_argument(self, capsys):
        """add_modes_arg should add --mode/--modes argument."""
        import argparse

        parser = argparse.ArgumentParser()
        add_modes_arg(parser)
        args = parser.parse_args(["--mode", "parallel"])
        assert args.modes == "parallel"

    def test_add_run_identity_args_creates_arguments(self, capsys):
        """add_run_identity_args should add --k, --seed, --mode arguments."""
        import argparse

        parser = argparse.ArgumentParser()
        add_run_identity_args(parser)
        args = parser.parse_args(["--k", "2", "--seed", "42"])
        assert args.k == 2
        assert args.seed == 42

    def test_parse_modes_parallel(self):
        """parse_modes should convert 'parallel' to 'agg'."""
        result = parse_modes("parallel")
        assert result == ("agg",)

    def test_parse_modes_sequential(self):
        """parse_modes should convert 'sequential' to 'seq'."""
        result = parse_modes("sequential")
        assert result == ("seq",)

    def test_parse_modes_both(self):
        """parse_modes should handle 'parallel,sequential'."""
        result = parse_modes("parallel,sequential")
        assert result == ("agg", "seq")

    def test_parse_modes_invalid(self):
        """parse_modes should raise ValueError for invalid modes."""
        with pytest.raises(ValueError):
            parse_modes("invalid_mode")

    def test_mode_label_agg(self):
        """mode_label should convert 'agg' to 'parallel'."""
        assert mode_label("agg") == "parallel"

    def test_mode_label_seq(self):
        """mode_label should convert 'seq' to 'sequential'."""
        assert mode_label("seq") == "sequential"

    def test_mode_label_unknown(self):
        """mode_label should pass through unknown tokens."""
        assert mode_label("unknown") == "unknown"


class TestCLICommands:
    """Test CLI command stubs."""

    def test_check_main_rejects_upstream_bench(self):
        """cli.check.main() refuses upstream-only benches (CLI-C, BENCH-B)."""
        from harness2.cli.check import main

        result = main(["--bench", "lab"])
        assert result == 2

    def test_demo_main_succeeds(self, tmp_path):
        """cli.demo.main() is implemented (deterministic, no model) and should succeed."""
        from harness2.cli.demo import main

        result = main(["--output", str(tmp_path / "demo"), "--k", "1", "--mode", "parallel"])
        assert result == 0

    def test_report_main_rejects_upstream_bench(self):
        """cli.report.main() refuses upstream-only benches (CLI-B, BENCH-B)."""
        from harness2.cli.report import main

        result = main(["--bench", "lab"])
        assert result == 2

    def test_judge_main_rejects_upstream_bench(self):
        """cli.judge.main() refuses upstream-only benches (CLI-B, BENCH-B)."""
        from harness2.cli.judge import main

        result = main(["--bench", "lab"])
        assert result == 2

    def test_setup_main_rejects_upstream_install(self):
        """cli.setup.main() refuses upstream-only installs (CLI-C, BENCH-B)."""
        from harness2.cli.setup import main

        result = main(["lab"])
        assert result == 2

    def test_bridge_main_returns_nonzero(self):
        """cli.bridge.main() should return non-zero for stub."""
        from harness2.cli.bridge import main

        result = main([])
        assert result == 1

    def test_run_sweep_main_rejects_upstream_bench(self):
        """cli.run_sweep.main() refuses upstream-only benches (CLI-A, BENCH-B)."""
        from harness2.cli.run_sweep import main

        result = main(["--bench", "lab"])
        assert result == 2


# Import fixtures and pytest
import pytest

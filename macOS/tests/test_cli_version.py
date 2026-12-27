"""`harness2 --version` follows the common command-line format (version line on stdout, exit 0)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from harness2 import __version__
from harness2.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_version_prints_one_line_on_stdout_and_returns_zero(capsys):
    assert main(["--version"]) == 0
    out = capsys.readouterr()
    assert out.out == f"harness2 {__version__}\n" and out.err == ""
    assert re.fullmatch(r"harness2 \d+\.\d+\.\d+\n", out.out)


def test_version_matches_the_project_file():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(rf'^version = "{re.escape(__version__)}"', text, re.M)


def test_help_lists_version_and_still_returns_zero(capsys):
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "--version" in out


def test_version_through_the_real_entry_point_writes_no_file(tmp_path):
    r = subprocess.run([sys.executable, "-m", "harness2.cli", "--version"], cwd=tmp_path,
                       capture_output=True, text=True, env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and r.stdout == f"harness2 {__version__}\n"
    assert not list(tmp_path.iterdir())


def test_an_unknown_argument_returns_two_and_prints_usage(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--bogus"])
    assert exc.value.code == 2
    assert "usage:" in capsys.readouterr().err


def test_version_with_an_extra_argument_returns_two(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version", "unexpected"])
    assert exc.value.code == 2
    assert "usage:" in capsys.readouterr().err

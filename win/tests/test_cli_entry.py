"""Entry-point contract: --help / --version exit 0; a bad command exits 2 and writes to stderr."""

from __future__ import annotations

import pytest

import re
from pathlib import Path

from harness2 import __version__
from harness2.cli import main

_PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def test_help_exits_zero_and_lists_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "usage: harness2" in out
    assert "demo" in out


def test_version_is_one_line_module_id_and_semver(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    out = capsys.readouterr().out
    assert out == f"harness2-windows {__version__}\n"


def test_invalid_command_exits_two_and_reports_on_stderr(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["no-such-command"])
    assert excinfo.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("usage: harness2")
    assert "invalid_command: invalid command 'no-such-command'" in err


def test_missing_required_argument_uses_invalid_argument_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["switch"])
    assert excinfo.value.code == 2
    err = capsys.readouterr().err
    assert "invalid_argument:" in err


def test_help_lists_version_and_still_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    assert "--version" in capsys.readouterr().out


def test_version_matches_the_project_file() -> None:
    text = _PYPROJECT.read_text(encoding="utf-8")
    assert re.search(rf'^version = "{re.escape(__version__)}"', text, re.M)


def test_version_output_is_one_semver_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    out = capsys.readouterr().out
    assert re.fullmatch(r"harness2-windows \d+\.\d+\.\d+\n", out)

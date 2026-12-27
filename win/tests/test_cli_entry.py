"""Entry-point contract: --help / --version exit 0; a bad command exits 2 and writes to stderr."""

from __future__ import annotations

import pytest

from harness2 import __version__
from harness2.cli import main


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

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


def test_mask_home_hides_account_folder(monkeypatch, tmp_path):
    from pathlib import Path

    from harness2.cli import mask_home

    home = tmp_path / "Ann"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    masked = mask_home(str(home / "AppData" / "python.exe"))
    assert masked.startswith("%USERPROFILE%")
    assert "Ann" not in masked
    # A sibling folder whose name starts with the same letters must not be masked.
    sibling = str(tmp_path / "Anna" / "x.exe")
    assert mask_home(sibling) == sibling
    assert mask_home(str(home).upper()) == "%USERPROFILE%"
    # Forward-slash spelling of the same home folder is masked too.
    assert mask_home(str(home).replace("\\", "/") + "/bin/pwsh.exe") == "%USERPROFILE%\\bin\\pwsh.exe"
    assert mask_home("not-a-home-path") == "not-a-home-path"
    assert mask_home("") == ""


def test_status_environment_output_is_masked(monkeypatch, tmp_path, capsys):
    from pathlib import Path

    from harness2 import cli
    from harness2 import platform as hp
    from harness2.platform import model_manager as mm

    home = tmp_path / "Ann"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(
        hp, "check_development_environment", lambda: {"python_path": str(home / "py.exe")}
    )
    monkeypatch.setattr(mm, "get_status", lambda: type("S", (), {"has_models": False, "lmstudio_models": [], "ollama_models": []})())
    monkeypatch.setattr(mm, "lms_installed", lambda: False)
    monkeypatch.setattr(mm, "ollama_installed", lambda: False)
    cli.main(["status"])
    out = capsys.readouterr().out
    assert "%USERPROFILE%" in out
    assert "Ann" not in out


def test_check_env_output_is_masked(monkeypatch, tmp_path, capsys):
    from pathlib import Path

    from harness2 import cli
    from harness2 import platform as hp

    home = tmp_path / "Ann"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(
        hp, "check_development_environment", lambda: {"python_path": str(home / "py.exe")}
    )
    assert cli.main(["check-env"]) == 0
    out = capsys.readouterr().out
    assert "%USERPROFILE%" in out
    assert "Ann" not in out

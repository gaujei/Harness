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
    assert out.out == f"harness2-mac {__version__}\n" and out.err == ""
    assert re.fullmatch(r"harness2-mac \d+\.\d+\.\d+\n", out.out)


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
    assert r.returncode == 0 and r.stdout == f"harness2-mac {__version__}\n"
    assert not list(tmp_path.iterdir())


def test_an_unknown_argument_returns_two_and_prints_usage(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--bogus"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "usage:" in err and err.splitlines()[-1].startswith("usage_error: ")


def test_version_with_an_extra_argument_returns_two(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version", "unexpected"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "usage:" in err and err.splitlines()[-1].startswith("usage_error: ")


@pytest.mark.parametrize("argv", [["--version", "demo"], ["--version", "status"], ["--version", "--bogus"],
                                  ["--version", "x"], ["--ver"], ["--v"], ["-V"]])
def test_version_takes_no_other_argument_and_no_abbreviation(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    out = capsys.readouterr()
    assert "usage:" in out.err and out.out == ""
    assert out.err.splitlines()[-1].startswith("usage_error: ") and ": error:" not in out.err


def test_version_does_not_run_a_subcommand(monkeypatch, capsys):
    import harness2.cli as cli

    called = []
    monkeypatch.setattr(cli, "_cmd_status", lambda: called.append("status") or 0)
    with pytest.raises(SystemExit):
        cli.main(["--version", "status"])
    assert called == []


def test_version_prints_the_package_version(monkeypatch, capsys):
    import harness2.cli as cli

    monkeypatch.setattr(cli, "__version__", "9.8.7")
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out == "harness2-mac 9.8.7\n"


def test_version_does_not_import_the_config_module():
    code = ("import sys; from harness2.cli import main; main(['--version']);"
            " sys.exit(1 if 'harness2.config' in sys.modules else 0)")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr


def test_a_version_flag_after_a_subcommand_goes_to_that_subcommand(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["demo", "--version"])  # the demo module's own parser rejects it; nothing prints a version
    assert exc.value.code == 2
    assert "harness2-mac 0." not in capsys.readouterr().out


def test_version_writes_nothing_even_with_a_scratch_home(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    r = subprocess.run([sys.executable, "-m", "harness2.cli", "--version"], cwd=tmp_path, capture_output=True,
                       text=True, env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(home)})
    assert r.returncode == 0
    assert list(home.iterdir()) == []


@pytest.mark.parametrize("command", ["status", "check-env"])
@pytest.mark.parametrize("extra", ["--version", "--bogus", "x"])
def test_local_commands_reject_extra_arguments_without_running(command, extra, monkeypatch, capsys):
    import harness2.cli as cli

    called = []
    monkeypatch.setattr(cli, "_cmd_status", lambda: called.append(1) or 0)
    monkeypatch.setattr(cli, "_cmd_check_env", lambda: called.append(2) or 0)
    with pytest.raises(SystemExit) as exc:
        cli.main([command, extra])
    assert exc.value.code == 2 and called == []
    err = capsys.readouterr().err
    assert "usage:" in err and err.splitlines()[-1].startswith(f"usage_error: {command} takes no ")


@pytest.mark.parametrize("command,attr", [("status", "_cmd_status"), ("check-env", "_cmd_check_env")])
def test_local_commands_still_run_without_arguments(command, attr, monkeypatch):
    import harness2.cli as cli

    monkeypatch.setattr(cli, attr, lambda: 0)
    assert cli.main([command]) == 0


def test_short_help_flag_prints_usage_and_returns_zero(capsys):
    assert main(["-h"]) == 0
    assert "usage:" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["status", "check-env"])
def test_local_commands_reject_an_empty_string_argument(command, capsys):
    with pytest.raises(SystemExit) as exc:
        main([command, ""])
    assert exc.value.code == 2


@pytest.mark.parametrize("command,called,not_called", [("status", "_cmd_status", "_cmd_check_env"),
                                                       ("check-env", "_cmd_check_env", "_cmd_status")])
def test_each_local_command_runs_only_its_own_function(command, called, not_called, monkeypatch):
    import harness2.cli as cli

    calls = []
    monkeypatch.setattr(cli, called, lambda: calls.append(called) or 0)
    monkeypatch.setattr(cli, not_called, lambda: calls.append(not_called) or 0)
    assert cli.main([command]) == 0
    assert calls == [called]


def test_version_does_not_import_the_platform_modules():
    code = ("import sys; from harness2.cli import main; main(['--version']);"
            " bad = [m for m in sys.modules if m.startswith(('harness2.platform', 'harness2.config'))];"
            " sys.exit(1 if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr


def test_version_starts_no_subprocess():
    code = ("import subprocess, sys\n"
            "def boom(*a, **k): raise SystemExit(7)\n"
            "subprocess.Popen.__init__ = boom\n"
            "from harness2.cli import main\n"
            "sys.exit(main(['--version']))\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and r.stdout == f"harness2-mac {__version__}\n", r.stderr

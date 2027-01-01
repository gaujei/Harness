"""Usage errors of the forwarded subcommands: usage line, then `usage_error: ...`, exit 2."""

from __future__ import annotations

import argparse
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

import harness2.cli as cli

ROOT = Path(__file__).resolve().parents[1]
ENV = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"}

# Command -> the `prog` its usage line shows; what the user typed.
PROG = {
    "run": "harness2 run",
    "judge": "harness2 judge",
    "report": "harness2 report",
    "backend-report": "harness2 backend-report",
    "metrics": "harness2 metrics",
    "setup": "harness2 setup",
    "check": "harness2 check",
    "demo": "harness2 demo",
    "bridge": "harness2 bridge",
    "pack": "harness2 pack",
    "uninstall": "harness2 uninstall",
}


def _error(argv, prog, capsys) -> str:
    """Run `main(argv)`, check the usage-error shape, return the message."""
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2
    out = capsys.readouterr()
    assert out.out == "" and ": error:" not in out.err
    assert all(ch.isprintable() or ch == "\n" for ch in out.err), repr(out.err)
    lines = out.err.splitlines()
    assert (lines[0] + " ").startswith(f"usage: {prog} "), lines[0]
    assert [n for n, line in enumerate(lines) if line.startswith("usage_error:")] == [len(lines) - 1]
    assert lines[-1].startswith("usage_error: ") and lines[-1] != "usage_error: "
    return lines[-1].removeprefix("usage_error: ")


def test_the_table_covers_every_forwarded_command():
    assert set(PROG) == set(cli._FORWARDED)


# `--help=x` fails inside argparse itself, before required arguments are checked, so no command runs.
@pytest.mark.parametrize("command", sorted(PROG))
def test_a_forwarded_usage_error_has_the_top_level_shape(command, capsys):
    message = _error([command, "--help=a\nb\x1b[31m"], PROG[command], capsys)
    assert "--help" in message and "\\x1b[31m" in message


@pytest.mark.parametrize("command", sorted(PROG))
def test_forwarded_help_still_works_and_argparse_is_put_back(command, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([command, "--help"])
    assert exc.value.code == 0
    assert (capsys.readouterr().out.splitlines()[0] + " ").startswith(f"usage: {PROG[command]} ")
    module = importlib.import_module(f"harness2.cli.{cli._FORWARDED[command]}")
    assert module.argparse is argparse


@pytest.mark.parametrize("command", sorted(PROG))
def test_forwarded_help_names_only_the_harness2_command(command, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([command, "--help"])
    assert exc.value.code == 0
    assert "harness2.cli." not in capsys.readouterr().out


# argparse echoes unknown options as typed (no repr), so these exercise the escaping.
@pytest.mark.parametrize("command,before", [("demo", []), ("uninstall", []),
                                            ("pack", ["validate", "d"])])
def test_an_unknown_option_is_shown_escaped_on_one_line(command, before, capsys):
    message = _error([command, *before, "--zz\n\x1b[31m\x00"], PROG[command], capsys)
    assert message.endswith("--zz \\x1b[31m\\x00")


@pytest.mark.parametrize("rest,prog", [
    ([], "harness2 pack"),
    (["bogus"], "harness2 pack"),
    (["validate"], "harness2 pack validate"),
    (["validate", "--help=\x1b"], "harness2 pack validate"),
])
def test_pack_nested_usage_errors(rest, prog, capsys):
    _error(["pack", *rest], prog, capsys)


@pytest.mark.parametrize("argv", [["demo", "--zz\x1b[31m"], ["demo", "--k", "0"],
                                  ["pack", "validate"]])
def test_forwarded_usage_errors_through_the_real_entry_point(argv, tmp_path):
    r = subprocess.run([sys.executable, "-m", "harness2.cli", *argv], cwd=tmp_path,
                       capture_output=True, text=True, env=ENV)
    assert r.returncode == 2 and r.stdout == "", r.stderr
    lines = r.stderr.splitlines()
    assert lines[0].startswith("usage: ") and lines[-1].startswith("usage_error: ")
    assert "\x1b" not in r.stderr and ": error:" not in r.stderr and "Traceback" not in r.stderr
    assert not list(tmp_path.iterdir())


def test_argparse_is_put_back_after_a_usage_error(capsys):
    _error(["demo", "--k", "0"], PROG["demo"], capsys)
    assert importlib.import_module("harness2.cli.demo").argparse is argparse


def test_argparse_is_put_back_when_the_command_raises(monkeypatch):
    module = importlib.import_module("harness2.cli.demo")

    def boom(_argv):
        assert module.argparse is not argparse  # the stand-in is in place while the command runs
        raise RuntimeError("boom")

    monkeypatch.setattr(module, "main", boom)
    with pytest.raises(RuntimeError):
        cli.main(["demo"])
    assert module.argparse is argparse


def test_forwarded_help_on_an_ascii_stream_does_not_crash(tmp_path):
    env = {**ENV, "PYTHONIOENCODING": "ascii"}
    r = subprocess.run([sys.executable, "-m", "harness2.cli", "backend-report", "--help"], cwd=tmp_path,
                       capture_output=True, env=env)
    assert r.returncode == 0 and b"Traceback" not in r.stderr
    r.stdout.decode("ascii")  # raises if anything outside ASCII was written
    assert r.stdout.startswith(b"usage: ")


# Only forwarding renames the prog; the module's own `main` keeps it. `--help` exits inside
# parse_args, so the command itself does not run.
@pytest.mark.parametrize("command", ["backend-report", "judge", "metrics", "pack", "report", "run"])
def test_the_module_run_directly_keeps_its_own_prog(command, capsys):
    name = cli._FORWARDED[command]
    with pytest.raises(SystemExit):
        cli.main([command, "--help"])  # forward first: the rename must not outlive the call
    capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        importlib.import_module(f"harness2.cli.{name}").main(["--help"])
    assert exc.value.code == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert (first + " ").startswith(f"usage: harness2.cli.{name} "), first

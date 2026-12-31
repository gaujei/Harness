"""Top-level `harness2` usage errors (usage line, then `usage_error: ...`, exit 2) and ASCII help."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from harness2.cli import main

ROOT = Path(__file__).resolve().parents[1]
ENV = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"}


def _usage_error(argv, capsys) -> str:
    """Run `main(argv)`, check the shape every usage error shares, return its message."""
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    out = capsys.readouterr()
    lines = out.err.splitlines()
    assert out.out == "" and ": error:" not in out.err
    assert "usage:" in lines[0] and not lines[0].startswith("usage_error")
    assert [n for n, line in enumerate(lines) if line.startswith("usage_error:")] == [len(lines) - 1]
    assert lines[-1].startswith("usage_error: ") and lines[-1] != "usage_error: "
    return lines[-1].removeprefix("usage_error: ")


@pytest.mark.parametrize("argv", [["bogus"], ["--bogus"], ["-x"], ["--ver"], ["--version", "x"],
                                  ["--version", "demo"], ["--version", "--bogus"], ["status", "x"],
                                  ["check-env", "x"], ["status", ""]])
def test_every_top_level_usage_error_ends_with_one_usage_error_line(argv, capsys):
    assert _usage_error(argv, capsys)


def test_an_unknown_command_is_named_with_the_choices(capsys):
    message = _usage_error(["bogus"], capsys)
    assert message.startswith("invalid command 'bogus' (choose from ") and "check-env" in message


def test_version_followed_by_anything_is_a_usage_error(capsys):
    assert "'x'" in _usage_error(["--version", "x"], capsys)
    assert _usage_error(["--version", "demo"], capsys) == "--version takes no other argument"


@pytest.mark.parametrize("command", ["status", "check-env"])
def test_local_command_with_an_extra_word_does_not_run(command, monkeypatch, capsys):
    import harness2.cli as cli

    called = []
    monkeypatch.setattr(cli, "_cmd_status", lambda: called.append(1) or 0)
    monkeypatch.setattr(cli, "_cmd_check_env", lambda: called.append(2) or 0)
    assert _usage_error([command, "x"], capsys) == f"{command} takes no arguments (got 'x')"
    assert called == []


def test_a_line_break_in_an_argument_does_not_add_a_line(capsys):
    assert _usage_error(["--version", "--a\nb"], capsys).endswith("--a b")


@pytest.mark.parametrize("argv", [["bogus"], ["--version", "x"], ["status", "x"]])
def test_usage_errors_through_the_real_entry_point(argv, tmp_path):
    r = subprocess.run([sys.executable, "-m", "harness2.cli", *argv], cwd=tmp_path,
                       capture_output=True, text=True, env=ENV)
    assert r.returncode == 2 and r.stdout == "", r.stderr
    lines = r.stderr.splitlines()
    assert "usage:" in lines[0] and lines[-1].startswith("usage_error: ")
    assert "Traceback" not in r.stderr and ": error:" not in r.stderr


@pytest.mark.parametrize("command", ["switch", "unload"])
def test_refused_commands_keep_their_own_message(command, capsys):
    assert main([command, "x"]) == 2
    out = capsys.readouterr()
    assert out.out == "" and out.err.startswith(f"{command} is disabled: ")
    assert "usage" not in out.err


@pytest.mark.parametrize("argv", [["--help"], ["-h"], []])
def test_help_on_an_ascii_only_stdout_returns_zero_without_a_traceback(argv, tmp_path):
    r = subprocess.run([sys.executable, "-m", "harness2.cli", *argv], cwd=tmp_path,
                       capture_output=True, env={**ENV, "PYTHONIOENCODING": "ascii"})
    assert r.returncode == 0, r.stderr
    assert b"Traceback" not in r.stderr and b"UnicodeEncodeError" not in r.stderr
    text = r.stdout.decode("ascii")  # raises if anything outside ASCII was written
    assert "usage:" in text and "--version" in text and "Harness?" in text


def test_help_in_the_c_locale_returns_zero_without_a_traceback(tmp_path):
    r = subprocess.run([sys.executable, "-m", "harness2.cli", "--help"], cwd=tmp_path,
                       capture_output=True, env={**ENV, "LANG": "C", "LC_ALL": "C"})
    assert r.returncode == 0, r.stderr
    assert b"Traceback" not in r.stderr and b"usage:" in r.stdout


def test_help_keeps_the_superscript_where_the_stream_can_encode_it(capsys):
    assert main(["--help"]) == 0
    assert "Harness²" in capsys.readouterr().out


@pytest.mark.parametrize("errors,expected", [("strict", b"Harness?"),
                                             ("backslashreplace", b"Harness\\xb2")])
def test_help_on_an_ascii_stream_follows_the_stream(errors, expected, monkeypatch):
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="ascii", errors=errors)
    monkeypatch.setattr(sys, "stdout", stream)
    assert main(["--help"]) == 0
    stream.flush()
    assert expected in raw.getvalue() and b"--version" in raw.getvalue()


def test_help_with_no_stdout_goes_to_stderr_as_argparse_does(capsys, monkeypatch):
    # capsys before monkeypatch: sys.stdout is put back before capsys restores its own streams.
    monkeypatch.setattr(sys, "stdout", None)  # what `harness2 --help >&-` leaves
    assert main(["--help"]) == 0
    out = capsys.readouterr()
    assert out.out == "" and "usage:" in out.err and "--version" in out.err


def test_help_with_no_stdout_on_an_ascii_stderr_does_not_raise(monkeypatch):
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", stream)
    assert main(["--help"]) == 0
    stream.flush()
    assert b"usage:" in raw.getvalue() and b"Harness?" in raw.getvalue()


def test_help_with_stdout_really_closed_goes_to_stderr(tmp_path):
    # `harness2 --help >&-`: descriptor 1 is closed before exec, so the child has no sys.stdout.
    r = subprocess.run([sys.executable, "-m", "harness2.cli", "--help"], cwd=tmp_path,
                       stderr=subprocess.PIPE, env=ENV, preexec_fn=lambda: os.close(1))
    assert r.returncode == 0, r.stderr
    assert b"usage:" in r.stderr and b"Traceback" not in r.stderr


def test_help_with_neither_stdout_nor_stderr_returns_zero(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert main(["--help"]) == 0


def test_other_line_breaks_in_an_argument_do_not_add_a_line(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version", "--a\rb\u2028c\nd"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    lines = err.splitlines()
    assert lines[-1].startswith("usage_error: ") and lines[-1].endswith("--a b c d")
    assert len([line for line in lines if line.startswith("usage_error:")]) == 1
    assert err.endswith("\n") and not err.endswith("\n\n")


def test_version_then_help_on_an_ascii_only_stdout_prints_the_help(tmp_path):
    r = subprocess.run([sys.executable, "-m", "harness2.cli", "--version", "--help"],
                       cwd=tmp_path, capture_output=True,
                       env={**ENV, "PYTHONIOENCODING": "ascii"})
    assert r.returncode == 0, r.stderr
    assert b"Traceback" not in r.stderr
    text = r.stdout.decode("ascii")  # raises if anything outside ASCII was written
    assert "usage:" in text and "Harness?" in text


@pytest.mark.parametrize("raw,shown", [("\x1b[31m", "\\x1b[31m"), ("\x00", "\\x00"), ("\x7f", "\\x7f"),
                                       ("\t", "\\t"), ("\x9b", "\\x9b"), ("\u202e", "\\u202e")])
def test_a_control_character_in_an_argument_is_shown_as_its_escape(raw, shown, capsys):
    # `--version` then an unknown option: argparse puts the argument in the message as typed (no repr)
    message = _usage_error(["--version", f"--a{raw}b"], capsys)
    assert message.endswith(f"--a{shown}b")
    assert raw not in message and all(ch.isprintable() for ch in message)


def test_control_characters_next_to_a_line_break_still_give_one_line(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version", "--a\nb\x1b[31mc\x00d\x7fe"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    lines = err.splitlines()
    assert lines[-1].startswith("usage_error: ") and lines[-1].endswith("--a b\\x1b[31mc\\x00d\\x7fe")
    assert len([line for line in lines if line.startswith("usage_error:")]) == 1
    assert err.endswith("\n") and not err.endswith("\n\n")
    assert not {"\x1b", "\x00", "\x7f"} & set(err)


@pytest.mark.parametrize("typed", ["--中文²", "--a\\x1bb"])
def test_printable_text_is_left_as_typed(typed, capsys):
    assert _usage_error(["--version", typed], capsys).endswith(f": {typed}")

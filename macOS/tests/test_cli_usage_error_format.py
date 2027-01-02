"""Argument errors the modules print themselves: one `usage_error: ...` line, exit 2."""

from __future__ import annotations

import pytest

from harness2.cli import _common as C
from harness2.cli import check, judge, metrics, report, run_sweep, setup, uninstall

CASES = [
    (run_sweep, ["--bench", "demo", "--k", "0"], "--k must be positive"),
    (run_sweep, ["--bench", "demo", "--workers", "0"], "--workers must be positive"),
    (run_sweep, ["--bench", "demo", "--split", "train"], "requires --split-file"),
    (judge, ["--bench", "demo", "--k", "0"], "--k must be positive"),
    (judge, ["--bench", "lab"], "upstream-only"),
    (report, ["--bench", "lab"], "upstream-only"),
    (report, ["--bench", "demo", "--k", "abc"], "got 'abc'"),
    (metrics, ["--bench", "lab", "--metrics-dir", "x"], "upstream-only"),
    (metrics, ["--bench", "demo", "--k", "0", "--metrics-dir", "x"], "--k must be positive"),
    (check, ["--bench", "demo", "--judge"], "--judge is only supported for jb"),
    (check, ["--bench", "demo", "--substrate", "cx"], "not supported"),
    (setup, ["lab"], "upstream-only"),
    (setup, ["demo", "--judge"], "--judge is only supported for jb"),
    (uninstall, [], "only --list is available"),
    (run_sweep, ["--bench", "demo", "--modes", "nope"], ""),
    (judge, ["--bench", "demo", "--modes", "nope"], ""),
    (report, ["--bench", "demo", "--k", "0"], "--k takes a comma list"),
    (run_sweep, ["--bench", "jb"], "--allow-real-run"),
    (check, ["--bench", "lab"], "--dataset"),
]


@pytest.mark.parametrize("module,argv,needle", CASES)
def test_argument_errors_use_the_usage_error_line(module, argv, needle, capsys):
    assert module.main(argv) == 2
    out = capsys.readouterr()
    assert out.out == ""
    lines = out.err.splitlines()
    assert len(lines) == 1, out.err
    assert lines[0].startswith("usage_error: ") and needle in lines[0]


def test_usage_error_folds_lines_and_escapes_control_characters(capsys):
    assert C.usage_error("a\nb\x1b[31m\u2028c") == 2
    err = capsys.readouterr().err
    assert err == "usage_error: a b\\x1b[31m c\n"  # U+2028 is a line break: folded first


def test_usage_error_keeps_printable_text(capsys):
    C.usage_error("--k 必須為正數 \\x1b")
    assert capsys.readouterr().err == "usage_error: --k 必須為正數 \\x1b\n"


def test_the_forwarded_entry_point_passes_the_line_through(capsys):
    import harness2.cli as cli

    assert cli.main(["run", "--bench", "demo", "--k", "0"]) == 2
    err = capsys.readouterr().err
    assert err.splitlines() == ["usage_error: --k must be positive"]


@pytest.mark.parametrize(
    "extra_args,output_name,needle",
    [
        (["--max-tasks", "0"], "max-tasks", "--max-tasks must be positive"),
        (["--only-domains", "nosuch"], "only-domains", "unknown domain"),
    ],
)
def test_run_sweep_real_run_argument_errors(extra_args, output_name, needle, tmp_path, capsys):
    argv = ["--bench", "demo", "--k", "1", *extra_args, "--output", str(tmp_path / output_name)]
    assert run_sweep.main(argv) == 2
    out = capsys.readouterr()
    assert out.out == ""
    lines = out.err.splitlines()
    assert len(lines) == 1, out.err
    assert lines[0].startswith("usage_error: ")
    assert needle in lines[0]
    assert "Traceback" not in out.err
    assert not (tmp_path / output_name / "sweep.json").exists()


def test_run_sweep_dry_run_max_tasks_zero_is_a_usage_error(tmp_path, capsys):
    argv = ["--bench", "demo", "--k", "1", "--dry-run", "--max-tasks", "0",
            "--output", str(tmp_path / "o")]
    assert run_sweep.main(argv) == 2
    assert capsys.readouterr().err.startswith("usage_error: --max-tasks must be positive")


def test_run_sweep_dry_run_unknown_domain_is_a_usage_error(tmp_path, capsys):
    argv = ["--bench", "demo", "--k", "1", "--dry-run", "--only-domains", "nosuch",
            "--output", str(tmp_path / "o")]
    assert run_sweep.main(argv) == 2
    out = capsys.readouterr()
    assert out.out == ""
    lines = out.err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("usage_error: ")
    assert "unknown domain" in lines[0]


def test_run_sweep_dry_run_bad_split_file_stays_exit_3(tmp_path, capsys):
    split = tmp_path / "split.json"
    split.write_text('{"benchmark": "demo", "train": ["no-such-task"], "test": []}', encoding="utf-8")
    argv = ["--bench", "demo", "--k", "1", "--dry-run", "--split-file", str(split),
            "--split", "train", "--output", str(tmp_path / "o")]
    assert run_sweep.main(argv) == 3  # data error, not an argument error: no usage_error prefix
    assert not capsys.readouterr().err.startswith("usage_error: ")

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

"""Command line and exit codes of the JobBench runner (runner plan, T4)."""

import subprocess
import sys

import pytest

from harness2 import config
from harness2.benchmarks import jb_opencode_runner as runner
from harness2.core import sandbox

TASK = "analyst/task1"


@pytest.fixture
def cli(monkeypatch, make_fake_opencode, tmp_path):
    folder = tmp_path / "dataset" / "analyst" / "task1" / "task_folder"
    folder.mkdir(parents=True)
    (folder / "TASK_INSTRUCTIONS.txt").write_text("Write the report.", encoding="utf-8")

    def _run(mode="jb_ok", settings=None, *extra, task=TASK, model="lmstudio/m"):
        monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode(mode, **(settings or {})))
        return runner.main(
            [task, model, str(tmp_path / "run"), "--dataset-root", str(tmp_path / "dataset"),
             "--drain-grace", "2", *extra]
        )

    return _run


def test_runner_cli_marker_exit_zero(cli, tmp_path):
    assert cli() == 0
    assert (tmp_path / "run" / "marker.json").is_file()
    assert (tmp_path / "run" / "work" / "deliverable" / "answer.md").is_file()


def test_runner_cli_no_marker_exit_nonzero(cli, tmp_path):
    assert cli("jb_flood", {"FAKE_OC_BYTES": "20000"}, "--max-bytes", "1000") == 6
    assert not (tmp_path / "run" / "marker.json").exists()


@pytest.mark.parametrize("task", ["../task1", "analyst/..", "analyst", "a/b/c", "analyst/nope"])
def test_runner_cli_rejects_bad_task_id(cli, tmp_path, task):
    assert cli(task=task) == 2
    assert not (tmp_path / "run").exists()


@pytest.mark.parametrize(
    "extra", [("--timeout", "0"), ("--timeout", "nan"), ("--max-bytes", "-1"), ("--bogus",)]
)
def test_runner_cli_invalid_input_exit_two(cli, tmp_path, extra):
    assert cli("jb_ok", None, *extra) == 2
    assert not (tmp_path / "run").exists()


def test_runner_cli_empty_model_exit_two(cli, tmp_path):
    assert cli(model=" ") == 2
    assert not (tmp_path / "run").exists()


def test_runner_cli_non_empty_run_dir_exit_two(cli, tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "keep").write_text("old", encoding="utf-8")
    assert cli() == 2
    assert (tmp_path / "run" / "keep").read_text(encoding="utf-8") == "old"


def test_runner_cli_internal_error_exit_three(cli, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(tmp_path / "missing"))
    assert cli() == 3
    assert "SandboxUnavailable" in capsys.readouterr().err


def test_runner_cli_missing_opencode_exit_three(cli, tmp_path, monkeypatch, capsys):
    cli_args = [TASK, "lmstudio/m", str(tmp_path / "run"),
                "--dataset-root", str(tmp_path / "dataset")]
    monkeypatch.setattr(config, "OPENCODE_BIN", str(tmp_path / "no-opencode"))
    assert runner.main(cli_args) == 3
    assert "Unavailable" in capsys.readouterr().err
    assert not (tmp_path / "run").exists()


def test_runner_cli_timeout_exit_four(cli):
    assert cli("jb_sleep", None, "--timeout", "3") == 4


def test_runner_cli_nonzero_exit_five(cli, tmp_path):
    assert cli("jb_nonzero") == 5
    assert (tmp_path / "run" / "marker.json").is_file()


@pytest.mark.parametrize("mode", ["jb_error_event", "jb_no_deliverable"])
def test_runner_cli_exit_zero_solver_that_failed_exit_five(cli, mode):
    assert cli(mode) == 5


@pytest.mark.parametrize("status", ["timeout", "failed", "success"])
def test_runner_cli_incomplete_takes_priority(tmp_path, status):
    result = {"status": status, "output_complete": False}
    assert runner.exit_code(result, tmp_path) == 6


def test_runner_cli_launch_error_exit_three(tmp_path):
    result = {"status": "launch_error", "output_complete": False}
    assert runner.exit_code(result, tmp_path) == 3


def test_runner_module_entry_point(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "harness2.benchmarks.jb_opencode_runner", "bad", "m/x",
         str(tmp_path / "run"), "--dataset-root", str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 2
    assert "not a JobBench task id" in done.stderr

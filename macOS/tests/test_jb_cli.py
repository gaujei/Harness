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

"""`--bench jb` through run_sweep, judge and report: real runner and sandbox, fake solver."""

import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jb_judge
from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.cli import _common as C
from harness2.cli import judge as judge_cli
from harness2.cli import report as report_cli
from harness2.cli import run_sweep as sweep_cli
from harness2.core.proposer import Proposer, Reply


class Scripted(Proposer):
    def call(self, mission, context_dir, label, **kwargs) -> Reply:
        context = Path(context_dir)
        workspace = None
        if label.startswith("select."):
            chosen = sorted((context / "candidates").glob("*.md"))[0].stem
            text = f"<why>It delivered.</why>\n```choice\n{chosen}\n```"
        elif label.startswith("experience."):
            text = "NO_ENTRY"
        else:
            workspace = context / "harness"
            prompt = workspace / "systemprompt.md"
            prompt.write_text(prompt.read_text(encoding="utf-8") + "\nCheck twice.\n", "utf-8")
            text = "<notes>Ask for a second check.</notes>"
        reply = Reply(label=label, text=text, ok=True, attempts=1, workspace=workspace)
        self._calls.append(reply)
        return reply


@pytest.fixture
def dataset(tmp_path):
    task = tmp_path / "dataset" / "lawyers" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "task_folder" / "TASK_INSTRUCTIONS.txt").write_text("Write it.", encoding="utf-8")
    (task / "RUBRICS.json").write_text('["SECRET"]', encoding="utf-8")
    return tmp_path / "dataset"


@pytest.fixture
def fakes(monkeypatch, make_fake_opencode):
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode("jb_ok"))
    monkeypatch.setattr(config, "SOLVER_MODEL_OC", "lmstudio/m")
    monkeypatch.setattr(config, "IMPROVER_MODEL", "lmstudio/m")
    monkeypatch.setattr(
        C, "build_proposer", lambda bench, adapter, root: Scripted(adapter.spec.channels["proposer"])
    )
    monkeypatch.setattr(
        JobBenchAdapter, "score", lambda self, run_dir, task: {"n_passed": 3, "n_criteria": 4}
    )


def sweep(tmp_path, dataset, *extra):
    return sweep_cli.main(
        ["--bench", "jb", "--k", "2", "--dataset", str(dataset), "--output", str(tmp_path / "out"),
         *extra]
    )


def test_upstream_only_benches_are_still_refused(capsys):
    for cli in (sweep_cli, judge_cli, report_cli):
        assert cli.main(["--bench", "lab"]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_a_real_run_needs_the_flag_and_writes_nothing(tmp_path, dataset, fakes, capsys):
    assert sweep(tmp_path, dataset) == 2
    assert "--allow-real-run" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_dry_run_lists_the_tasks_without_the_flag(tmp_path, dataset, capsys):
    assert sweep(tmp_path, dataset, "--dry-run") == 0
    out = capsys.readouterr().out
    assert "lawyers: lawyers/task1" in out
    assert not (tmp_path / "out").exists()


def test_a_missing_dataset_is_reported(tmp_path, capsys):
    assert sweep(tmp_path, tmp_path / "nowhere", "--dry-run") == 3
    assert "no JobBench dataset" in capsys.readouterr().err


def test_judge_without_a_sweep_fails(tmp_path, dataset, capsys):
    code = judge_cli.main(
        ["--bench", "jb", "--k", "2", "--dataset", str(dataset), "--output", str(tmp_path / "x")]
    )
    assert code == 3


def test_run_judge_report_chain(tmp_path, dataset, fakes, capsys):
    assert sweep(tmp_path, dataset, "--allow-real-run") == 0
    out = tmp_path / "out"
    assert (out / "runs" / "jb-oc-agg2").is_dir()
    args = ["--bench", "jb", "--k", "2", "--dataset", str(dataset), "--output", str(out)]
    assert judge_cli.main(args) == 0
    rows = json.loads((out / "runs/jb-oc-agg2/judged.json").read_text(encoding="utf-8"))
    assert [(r["n_passed"], r["n_criteria"]) for r in rows] == [(3, 4)]
    assert report_cli.main(["--bench", "jb", "--k", "2", "--output", str(out)]) == 0
    assert "JobBench sweep" in capsys.readouterr().out


def test_judge_with_no_score_is_an_error_row(tmp_path, dataset, fakes, monkeypatch):
    assert sweep(tmp_path, dataset, "--allow-real-run") == 0
    monkeypatch.setattr(JobBenchAdapter, "score", lambda self, run_dir, task: None)
    out = tmp_path / "out"
    code = judge_cli.main(
        ["--bench", "jb", "--k", "2", "--dataset", str(dataset), "--output", str(out)]
    )
    assert code == 1
    rows = json.loads((out / "runs/jb-oc-agg2/judged.json").read_text(encoding="utf-8"))
    assert rows[0]["error"] and rows[0]["n_passed"] is None


def test_sqlite_path_with_uri_characters_is_rendered(tmp_path):
    folder = tmp_path / "a?b#c%d"
    folder.mkdir()
    path = folder / "x.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t (v TEXT)")
    con.execute("INSERT INTO t VALUES ('hello')")
    con.commit()
    con.close()
    assert "hello" in jb_judge.sqlite_text(path)


def test_renderer_that_cannot_start_is_not_a_verdict_on_the_file(tmp_path, monkeypatch):
    path = tmp_path / "x.db"
    sqlite3.connect(path).close()

    def refuse(*args, **kwargs):
        raise OSError(24, "Too many open files")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    with pytest.raises(OSError):
        jb_judge.sqlite_text(path)


def test_sqlite_text_python_executable_runtime_error_raises_oserror(
    tmp_path, monkeypatch
):
    """When python_executable raises RuntimeError, sqlite_text raises OSError."""
    from harness2.platform.pyexec import python_executable

    path = tmp_path / "x.db"
    sqlite3.connect(path).close()

    monkeypatch.setattr(
        python_executable, "cache_clear", lambda: None
    )  # avoid clearing during monkeypatch
    monkeypatch.setattr(
        "harness2.platform.pyexec.python_executable",
        lambda: (_ for _ in ()).throw(RuntimeError("no python")),
    )

    with pytest.raises(OSError, match="no python"):
        jb_judge.sqlite_text(path)


def test_report_takes_no_dataset(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        report_cli.main(["--bench", "jb", "--dataset", str(tmp_path), "--output", str(tmp_path)])
    assert stop.value.code == 2

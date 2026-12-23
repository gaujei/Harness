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

"""CLI-A: `harness2.cli.run_sweep` runs the demo bench through core.schedule.run_sweep."""

import json

from harness2.cli.run_sweep import main
from harness2.config import JSON_SCHEMA_VERSION


def test_upstream_bench_is_refused(capsys):
    assert main(["--bench", "wb", "--subset", "web"]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_missing_split_file_is_reported(tmp_path, capsys):
    assert main(["--bench", "demo", "--split-file", str(tmp_path / "x.json"), "--dry-run"]) == 3
    assert "x.json" in capsys.readouterr().err


def test_dry_run_prints_stream_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / "sweep"
    assert main(["--bench", "demo", "--dry-run", "--output", str(out)]) == 0
    text = capsys.readouterr().out
    assert "accounting: ledger-1, ledger-2" in text
    assert "nothing written" in text
    assert not out.exists()


def test_demo_sweep_runs_all_tasks(tmp_path, capsys):
    out = tmp_path / "sweep"
    rc = main(["--bench", "demo", "--k", "1", "--modes", "parallel", "--output", str(out)])
    assert rc == 0
    report = json.loads((out / "sweep.json").read_text(encoding="utf-8"))
    assert report["schema_version"] == JSON_SCHEMA_VERSION
    assert report["benchmark"] == "demo"
    assert report["modes"] == ["agg"]
    assert report["n_domains"] == 1
    domain = report["domains"][0]
    assert domain["domain"] == "accounting"
    assert domain["done"] == 2
    assert domain["failed"] == 0
    summaries = list(out.glob("runs/*/*/summary.json"))
    assert summaries, "sweep wrote no per-task summary.json"
    for path in summaries:
        assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == JSON_SCHEMA_VERSION
    assert report["execution_count"] > 0
    assert "Local sweep: 2 tasks completed; 0 failed" in capsys.readouterr().out


def test_unsupported_cell_options_are_rejected_before_running(tmp_path, capsys):
    out = tmp_path / "out"
    for bench in ("demo", "jb"):
        for option in (["--substrate", "cx"], ["--subset", "office"]):
            assert main(["--bench", bench, "--dry-run", "--output", str(out), *option]) == 2
            assert "not supported" in capsys.readouterr().err
    assert not out.exists()

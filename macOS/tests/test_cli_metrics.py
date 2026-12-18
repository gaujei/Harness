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

"""harness2.cli.metrics on the demo bench, chained after run_sweep and judge."""

import json

import pytest

from harness2.cli import judge as judge_cli
from harness2.cli import metrics as metrics_cli
from harness2.cli import run_sweep as sweep_cli

MODES = ["--modes", "parallel,sequential"]


@pytest.fixture
def judged(tmp_path):
    out = tmp_path / "sweep"
    assert sweep_cli.main(["--bench", "demo", "--k", "2", *MODES, "--output", str(out)]) == 0
    assert judge_cli.main(["--bench", "demo", "--k", "2", *MODES, "--output", str(out)]) == 0
    return out


def _args(judged, tmp_path, *extra):
    return [
        "--bench", "demo", "--k", "2", *MODES,
        "--output", str(judged),
        "--metrics-dir", str(tmp_path / "metrics"),
        *extra,
    ]


def test_writes_one_file_with_aggregates(judged, tmp_path, capsys):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1", "--judge-model", "judge-x")) == 0
    path = tmp_path / "metrics" / "harness2.t1.metrics.json"
    assert capsys.readouterr().out.strip() == str(path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    m = {x["name"]: x for x in doc["metrics"]}
    assert doc["conditions"]["k"] == 2 and doc["conditions"]["benchmark"] == "demo"
    assert doc["conditions"]["judge_model"] == "judge-x"
    assert doc["conditions"]["proposer_model"] == "unknown"
    assert doc["parameter_set"]["mode"] == "both"
    assert m["pass_num"]["sample_size"] == 4  # 2 tasks x 2 modes, all judged
    assert m["pass_num"]["points"][0]["value"] == 4
    assert m["rollouts_r"]["points"][0]["value"] > 0  # ledgers were read from summary.json
    assert "wall_ms" in m


def test_a_second_run_with_the_same_id_is_refused(judged, tmp_path, capsys):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 1
    assert "already exists" in capsys.readouterr().err
    assert len(list((tmp_path / "metrics").iterdir())) == 1


def test_default_run_id_names_bench_and_k(judged, tmp_path):
    assert metrics_cli.main(_args(judged, tmp_path)) == 0
    (name,) = [p.name for p in (tmp_path / "metrics").iterdir()]
    assert name.startswith("harness2.demo-k2-") and name.endswith(".metrics.json")


def test_without_judged_rows_nothing_is_written(tmp_path, capsys):
    rc = metrics_cli.main(
        ["--bench", "demo", "--k", "2", "--output", str(tmp_path / "none"),
         "--metrics-dir", str(tmp_path / "metrics")]
    )
    assert rc == 1
    assert "run harness2.cli.judge first" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def test_metrics_dir_is_required():
    with pytest.raises(SystemExit):
        metrics_cli.main(["--bench", "demo"])


def test_upstream_bench_is_refused(tmp_path, capsys):
    assert metrics_cli.main(["--bench", "lab", "--metrics-dir", str(tmp_path / "m")]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_forwarded_from_the_main_command(judged, tmp_path):
    from harness2.cli import main

    assert main(["metrics", *_args(judged, tmp_path, "--run-id", "t2")]) == 0
    assert (tmp_path / "metrics" / "harness2.t2.metrics.json").is_file()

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


def _load(tmp_path, name):
    return json.loads((tmp_path / "metrics" / name).read_text(encoding="utf-8"))


def test_writes_one_file_per_mode_counting_tasks(judged, tmp_path, capsys):
    args = _args(judged, tmp_path, "--run-id", "t1", "--judge-model", "judge-x")
    assert metrics_cli.main(args) == 0
    lines = capsys.readouterr().out.split()
    assert [p.rsplit("/", 1)[-1] for p in lines] == [
        "harness2.t1-agg.metrics.json",
        "harness2.t1-seq.metrics.json",
    ]
    for mode in ("agg", "seq"):
        doc = _load(tmp_path, f"harness2.t1-{mode}.metrics.json")
        m = {x["name"]: x for x in doc["metrics"]}
        assert doc["parameter_set"]["mode"] == mode
        assert doc["conditions"]["k"] == 2 and doc["conditions"]["benchmark"] == "demo"
        assert doc["conditions"]["judge_model"] == "judge-x"
        assert doc["conditions"]["proposer_model"] == "unknown"
        assert doc["conditions"]["domain"] != "unknown"  # read from the summaries
        # 2 tasks in this mode: the number of tasks, not of rows across modes
        assert m["pass_num"]["sample_size"] == 2
        assert m["pass_num"]["points"][0]["value"] == 2
        assert m["cost_usd_micro"]["sample_size"] == 2
        assert m["rollouts_r"]["points"][0]["value"] > 0
        assert "wall_ms" in m


def test_one_mode_gives_one_file_named_by_the_run_id(judged, tmp_path):
    args = ["--bench", "demo", "--k", "2", "--modes", "parallel", "--output", str(judged),
            "--metrics-dir", str(tmp_path / "metrics"), "--run-id", "solo"]
    assert metrics_cli.main(args) == 0
    assert [p.name for p in (tmp_path / "metrics").iterdir()] == ["harness2.solo.metrics.json"]


def test_cost_includes_the_selector_spend(judged, tmp_path):
    for path in judged.glob("runs/*/*/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        summary["selections"]["agg"]["usd"] = 0.5
        path.write_text(json.dumps(summary), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    m = {x["name"]: x for x in _load(tmp_path, "harness2.t1-agg.metrics.json")["metrics"]}
    # 2 tasks x 0.5 selector spend, on top of the ledger (zero for the demo)
    assert m["cost_usd_micro"]["points"][0]["value"] >= 1_000_000


def test_a_sweep_file_of_another_k_is_not_used(judged, tmp_path):
    sweep = json.loads((judged / "sweep.json").read_text(encoding="utf-8"))
    sweep["k"] = 9
    (judged / "sweep.json").write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    m = {x["name"] for x in _load(tmp_path, "harness2.t1-agg.metrics.json")["metrics"]}
    assert "wall_ms" not in m


def test_a_second_run_with_the_same_id_is_refused(judged, tmp_path, capsys):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 1
    assert "already exists" in capsys.readouterr().err
    assert len(list((tmp_path / "metrics").iterdir())) == 2


def test_a_run_id_with_path_characters_writes_nothing(judged, tmp_path, capsys):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "../evil")) == 1
    assert "run_id" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()
    assert not (tmp_path / "evil").exists()


def test_default_run_id_names_bench_and_k(judged, tmp_path):
    assert metrics_cli.main(_args(judged, tmp_path)) == 0
    names = sorted(p.name for p in (tmp_path / "metrics").iterdir())
    assert len(names) == 2
    assert all(n.startswith("harness2.demo-k2-") and n.endswith(".metrics.json") for n in names)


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
    assert (tmp_path / "metrics" / "harness2.t2-agg.metrics.json").is_file()

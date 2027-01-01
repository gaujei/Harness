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

"""CLI-B: judge and report on the demo bench, chained after run_sweep."""

import json

import pytest

from harness2.cli import judge as judge_cli
from harness2.cli import report as report_cli
from harness2.cli import run_sweep as sweep_cli


@pytest.fixture
def swept(tmp_path):
    out = tmp_path / "sweep"
    assert sweep_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                           "--output", str(out)]) == 0
    return out


def test_judge_and_report_refuse_upstream_bench(capsys):
    assert judge_cli.main(["--bench", "lab"]) == 2
    assert report_cli.main(["--bench", "lab"]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_judge_without_sweep_fails(tmp_path, capsys):
    # 3 = no sweep namespace (distinct from 1 = judged row error), see docs/子行程介面.md
    assert judge_cli.main(["--bench", "demo", "--k", "2", "--output", str(tmp_path / "none")]) == 3
    assert "run `harness2 run` first" in capsys.readouterr().err


def test_report_without_judged_rows_points_to_judge(swept, capsys):
    assert report_cli.main(["--bench", "demo", "--k", "2", "--output", str(swept)]) == 1
    assert "run `harness2 judge` first" in capsys.readouterr().err


def test_judge_selected_rows(swept):
    assert judge_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                           "--output", str(swept)]) == 0
    rows = json.loads((swept / "runs/demo-oc-agg2/judged.json").read_text(encoding="utf-8"))
    assert len(rows) == 4  # 2 tasks x 2 modes
    assert {r["mode"] for r in rows} == {"agg", "seq"}
    assert all(r["graded"] and r["n_passed"] == 1 for r in rows)


def test_judge_bases_score_positive_only_reference(swept):
    assert judge_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                           "--bases", "--output", str(swept)]) == 0
    rows = json.loads((swept / "runs/demo-oc-agg2/base_judged.json").read_text(encoding="utf-8"))
    assert len(rows) == 4  # 2 tasks x 2 base labels
    assert all(r["mode"] == "base" and r["chosen_is_base"] and r["n_passed"] == 0 for r in rows)


def test_judge_merges_per_mode(swept):
    args = ["--bench", "demo", "--k", "2", "--output", str(swept)]
    assert judge_cli.main(args + ["--modes", "parallel"]) == 0
    assert judge_cli.main(args + ["--modes", "sequential"]) == 0
    rows = json.loads((swept / "runs/demo-oc-agg2/judged.json").read_text(encoding="utf-8"))
    assert sorted({r["mode"] for r in rows}) == ["agg", "seq"]
    assert len(rows) == 4


def test_report_writes_text_and_returns_zero(swept, capsys):
    judge_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                    "--output", str(swept)])
    rc = report_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                          "--output", str(swept)])
    assert rc == 0
    text = (swept / "report.txt").read_text(encoding="utf-8")
    assert "parallel k=2: n=  2 | score 100.00%" in text
    assert "sequential k=2: n=  2 | score 100.00%" in text
    assert "NOISE FLOOR" not in text  # only at k=1 with both modes present


def test_report_missing_k_is_reported(swept, capsys):
    judge_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                    "--output", str(swept)])
    rc = report_cli.main(["--bench", "demo", "--k", "2,3", "--modes", "parallel,sequential",
                          "--output", str(swept)])
    assert rc == 1
    assert "missing judged rows for k=3" in capsys.readouterr().err


@pytest.mark.parametrize("cli", [judge_cli, report_cli])
@pytest.mark.parametrize("option", [["--substrate", "cx"], ["--subset", "office"]])
def test_judge_and_report_reject_unsupported_cell_before_reading(cli, option, tmp_path, capsys):
    out = tmp_path / "missing"
    assert cli.main(["--bench", "demo", "--output", str(out), *option]) == 2
    assert "not supported" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("cached", ["{", "{}", "[42]"])
def test_judge_preserves_invalid_cache(swept, cached, capsys):
    path = swept / "runs" / "demo-oc-agg2" / "judged.json"
    path.write_text(cached, encoding="utf-8")
    assert judge_cli.main(["--bench", "demo", "--k", "2", "--output", str(swept)]) == 2
    assert "judge data" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == cached


@pytest.mark.parametrize("cached", ["{", "{}", "[42]", '[{"mode":"agg"}]'])
def test_report_preserves_output_on_invalid_cache(swept, cached, capsys):
    judged = swept / "runs" / "demo-oc-agg2" / "judged.json"
    judged.write_text(cached, encoding="utf-8")
    output = swept / "report.txt"
    output.write_text("previous report", encoding="utf-8")
    assert report_cli.main(["--bench", "demo", "--k", "2", "--output", str(swept)]) == 2
    assert "data" in capsys.readouterr().err
    assert output.read_text(encoding="utf-8") == "previous report"


def test_report_rejects_duplicate_scales_before_reading(tmp_path, capsys):
    out = tmp_path / "missing"
    assert report_cli.main(["--bench", "demo", "--k", "1,01", "--output", str(out)]) == 2
    assert "--k must not contain duplicate values" in capsys.readouterr().err
    assert not out.exists()

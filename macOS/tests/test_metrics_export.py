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

"""core.metrics_export: the sweep metrics file (integers only, aggregates only, add-only)."""

import json

import pytest

from harness2.core import metrics_export as M
from harness2.core.judge import Scored


def _row(task, passed, total, *, label="agg1", base=False, all_pass=False, k=1, mode="agg"):
    return Scored(
        task_id=task,
        mode=mode,
        k=k,
        label=label,
        run_id="r-" + task,
        chosen_is_base=base,
        n_passed=passed,
        n_criteria=total,
        all_pass=all_pass,
    )


ROWS = [
    _row("secret/task-one", 3, 4, all_pass=False),
    _row("secret/task-two", 2, 2, all_pass=True),
    _row("secret/task-three", 0, 3, label="base", base=True),
]
LEDGERS = [{"R": 4, "P": 3, "usd": 0.5}, {"R": 4, "P": 3, "usd": 0.25}]
SWEEP = {
    "domain_order": ["accounting"],
    "started_at": "2026-12-19T01:00:00+00:00",
    "finished_at": "2026-12-19T01:00:02.500000+00:00",
}


def _doc(**kw):
    args = dict(
        run_id="demo-k1-0001",
        module_version="abc1234",
        rows=ROWS,
        k=1,
        mode="agg",
        benchmark="demo",
        sweep=SWEEP,
        ledgers=LEDGERS,
        fell_back=1,
        models={"proposer": "m-a", "selector": "m-a", "judge": "m-j"},
        seed=7,
        now=1_800_000_000,
        platform="macOS",
    )
    args.update(kw)
    return M.build(**args)


def _by_name(doc):
    return {m["name"]: m for m in doc["metrics"]}


def test_values_are_exact_integers():
    m = _by_name(_doc())
    assert m["pass_num"]["points"][0]["value"] == 5
    assert m["pass_den"]["points"][0]["value"] == 9
    # 5/9 rounded down at 1e6
    assert m["pass_rate"]["points"][0]["value"] == 555555
    assert m["pass_rate"]["scale"] == 1_000_000 and m["pass_rate"]["source"] == "derived"
    assert m["all_pass_tasks"]["points"][0]["value"] == 1
    assert m["kept_base"]["points"][0]["value"] == 1
    assert m["cost_usd_micro"]["points"][0]["value"] == 750_000
    assert m["rollouts_r"]["points"][0]["value"] == 8
    assert m["sessions_p"]["points"][0]["value"] == 6
    assert m["fell_back"]["points"][0]["value"] == 1
    assert m["wall_ms"]["points"][0]["value"] == 2500
    assert m["pass_num"]["sample_size"] == 3
    assert m["cost_usd_micro"]["sample_size"] == 2


def test_directions_and_header():
    doc = _doc()
    m = _by_name(doc)
    assert m["pass_rate"]["direction"] == "higher_better"
    assert m["cost_usd_micro"]["direction"] == "lower_better"
    assert m["fell_back"]["direction"] == "lower_better"
    assert m["pass_den"]["direction"] == "none"
    assert doc["schema_version"] == "1" and doc["module_id"] == "harness2"
    assert doc["created_at"] == doc["updated_at"] == 1_800_000_000
    assert doc["conditions"]["k"] == 1 and doc["conditions"]["domain"] == "accounting"
    assert doc["parameter_set"]["seed"] == 7
    assert "baseline_run_id" not in doc


def test_no_floats_and_no_task_content():
    text = json.dumps(_doc())

    def no_float(v):
        if isinstance(v, float):
            raise AssertionError("float in document")
        if isinstance(v, dict):
            for x in v.values():
                no_float(x)
        if isinstance(v, list):
            for x in v:
                no_float(x)

    no_float(json.loads(text))
    assert "secret" not in text and "task-one" not in text and "/Users" not in text


def test_unmeasured_values_are_left_out_not_zero():
    doc = _doc(rows=[], ledgers=(), fell_back=None, sweep=None)
    assert doc["metrics"] == []
    only_rows = _doc(ledgers=(), fell_back=None, sweep=None)
    names = set(_by_name(only_rows))
    assert "cost_usd_micro" not in names and "fell_back" not in names and "wall_ms" not in names
    assert "pass_num" in names


def test_ungraded_rows_do_not_count():
    bad = Scored(task_id="x", mode="agg", k=1, label="agg1", run_id="r", chosen_is_base=False)
    m = _by_name(_doc(rows=[*ROWS, bad]))
    assert m["pass_num"]["sample_size"] == 3
    assert M.task_set_fp(["a"]) != M.task_set_fp(["a", "b"])


def test_zero_denominator_has_no_rate():
    zero = [_row("t", 0, 0)]
    m = _by_name(_doc(rows=zero))
    assert "pass_rate" not in m


def test_task_set_fp_ignores_order_and_hides_ids():
    a = M.task_set_fp(["b", "a", "c"])
    assert a == M.task_set_fp(["c", "a", "b"])
    assert len(a) == 32 and set(a) <= set("0123456789abcdef")
    assert a != M.task_set_fp(["a", "b"])


def test_mixed_k_is_refused():
    with pytest.raises(ValueError, match="different k"):
        _doc(rows=[*ROWS, _row("t4", 1, 1, k=2)])


def test_bad_run_id_and_status_refused():
    for run_id in ("Upper", "has space", "", "x" * 65, "../x"):
        with pytest.raises(ValueError):
            _doc(run_id=run_id)
    with pytest.raises(ValueError, match="status"):
        _doc(status="finished")


def test_validate_rejects_floats_and_wrong_types():
    doc = _doc()
    doc["metrics"][0]["points"][0]["value"] = 1.5
    with pytest.raises(ValueError, match="floating"):
        M.validate(doc)
    doc = _doc()
    doc["conditions"]["k"] = 1.0
    with pytest.raises(ValueError):
        M.validate(doc)
    doc = _doc()
    doc["conditions"]["bad"] = ["list"]
    with pytest.raises(ValueError, match="only bool, int and str"):
        M.validate(doc)


def test_models_default_to_unknown_not_blank():
    doc = _doc(models=None)
    assert doc["conditions"]["proposer_model"] == "unknown"


def test_write_adds_file_atomically_and_never_overwrites(tmp_path):
    doc = _doc()
    out = tmp_path / "metrics"
    path = M.write(out, doc)
    assert path.name == "harness2.demo-k1-0001.metrics.json"
    assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == "demo-k1-0001"
    assert [p.name for p in out.iterdir()] == [path.name]  # no temp file left
    with pytest.raises(FileExistsError):
        M.write(out, doc)
    assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == "demo-k1-0001"


def test_write_refuses_inside_a_git_checkout(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    with pytest.raises(ValueError, match="git checkout"):
        M.write(tmp_path / "repo" / "metrics", _doc())
    assert not (tmp_path / "repo" / "metrics").exists()

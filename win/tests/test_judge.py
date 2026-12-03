# Copyright 2026 Harness² Windows Adaptation Contributors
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

"""TEST-A: core.judge — grading one run, judging selections, and caching the rows."""

import json

from harness2.core.judge import Scored, has_grade, judge_one, judge_selections, write


class _Scorer:
    """A stand-in adapter: scores by a fixed table keyed on the run directory name."""

    def __init__(self, table):
        self.table = table

    def score(self, run_dir, task_id):
        out = self.table[run_dir.name]
        if isinstance(out, Exception):
            raise out
        return out


def _sel(task_id="t1", label="agg1", run_dir="r1", ok=True, mode="agg", k=1):
    return {
        "task_id": task_id,
        "mode": mode,
        "k": k,
        "ok": ok,
        "chosen_label": label,
        "chosen_run_id": f"ns/{task_id}/{label}",
        "chosen_run_dir": f"/tmp/{run_dir}" if ok else "",
        "chosen_is_base": label.startswith("base"),
        "selected_at": "2026-12-03T00:00:00+00:00",
    }


def test_zero_passes_is_a_valid_grade():
    assert has_grade(0, 3)
    assert not has_grade(None, 3)
    assert not has_grade(1, 0)


def test_frac_and_graded_follow_the_grade():
    s = Scored(task_id="t", mode="agg", k=1, label="agg1", run_id="r",
               chosen_is_base=False, n_passed=1, n_criteria=4)
    assert s.graded and s.frac == 0.25
    ungraded = Scored(task_id="t", mode="agg", k=1, label="agg1", run_id="r",
                      chosen_is_base=False)
    assert not ungraded.graded and ungraded.frac is None


def test_judge_one_records_grade_and_all_pass_default():
    from pathlib import Path

    adapter = _Scorer({"r1": {"n_passed": 3, "n_criteria": 3}})
    s = judge_one(adapter, "t1", "agg", 1, "agg1", "ns/t1/agg1", Path("/x/r1"))
    assert (s.n_passed, s.n_criteria, s.all_pass, s.error) == (3, 3, True, "")


def test_judge_one_none_is_an_error_not_a_zero():
    from pathlib import Path

    adapter = _Scorer({"r1": None})
    s = judge_one(adapter, "t1", "agg", 1, "agg1", "ns/t1/agg1", Path("/x/r1"))
    assert s.error == "judge returned nothing"
    assert not s.graded


def test_judge_one_exception_is_recorded():
    from pathlib import Path

    adapter = _Scorer({"r1": RuntimeError("grader down")})
    s = judge_one(adapter, "t1", "agg", 1, "agg1", "ns/t1/agg1", Path("/x/r1"))
    assert s.error == "RuntimeError: grader down"


def test_judge_selections_handles_failed_and_good_selections():
    adapter = _Scorer({"r1": {"n_passed": 1, "n_criteria": 2}})
    rows = judge_selections(
        adapter,
        [_sel(label="agg1", run_dir="r1"), _sel(task_id="t2", ok=False)],
    )
    by_task = {r.task_id: r for r in rows}
    assert by_task["t1"].graded and by_task["t1"].frac == 0.5
    assert by_task["t2"].error == "selection did not complete successfully"


def test_judge_selections_empty_input():
    assert judge_selections(_Scorer({}), []) == []


def test_write_serialises_rows_with_derived_fields(tmp_path):
    rows = [Scored(task_id="t1", mode="agg", k=1, label="agg1", run_id="r",
                   chosen_is_base=False, n_passed=1, n_criteria=2)]
    path = write(rows, tmp_path / "nested" / "judged.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data[0]["frac"] == 0.5 and data[0]["graded"] is True
    assert data[0]["task_id"] == "t1"

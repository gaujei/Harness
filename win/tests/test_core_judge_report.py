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

"""Tests for core/judge.py (scoring and writing) and core/report.py (summaries and warnings).

Only temporary directories (tmp_path) are used. The adapter is a fake with a single `score`
method; nothing calls claude/opencode/bun.
"""

import json
from pathlib import Path

import pytest

from harness2.core.judge import Scored, has_grade, judge_one, judge_selections, write
from harness2.core.report import Summary, _kind, render, summarise


class FakeScorer:
    """Stands in for BenchmarkAdapter: only `score(run_dir, task_id)` is used by judge."""

    def __init__(self, reply=None, *, error=None):
        self.reply = reply  # a dict, a callable(run_dir_name) -> dict, or None
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def score(self, run_dir, task_id):
        self.calls.append((Path(run_dir).name, task_id))
        if self.error is not None:
            raise self.error
        if callable(self.reply):
            return self.reply(Path(run_dir).name)
        return self.reply


def _sel(tmp_path: Path, name: str, **overrides) -> dict:
    """One completed selection record, Selection.to_dict()-shaped."""
    rec = {
        "task_id": "t1",
        "mode": "agg",
        "k": 1,
        "ok": True,
        "chosen_label": name,
        "chosen_run_id": f"run-{name}",
        "chosen_run_dir": str(tmp_path / name),
        "chosen_is_base": False,
        "selected_at": "2026-01-01T00:00:00Z",
    }
    rec.update(overrides)
    return rec


def _row(mode, k, label, *, passed=1, criteria=2, base=False, metric=None, task="t1"):
    """A judged row; passed/criteria None makes it ungraded."""
    graded = passed is not None and criteria is not None and criteria > 0
    return Scored(
        task_id=task,
        mode=mode,
        k=k,
        label=label,
        run_id=f"{mode}{k}-{label}-{task}",
        chosen_is_base=base,
        n_passed=passed,
        n_criteria=criteria,
        all_pass=graded and passed == criteria,
        raw={"metric": metric} if metric is not None else {},
    )


# ---------------------------------------------------------------- judge


def test_has_grade_and_frac():
    assert has_grade(0, 5) is True  # zero passes is still a valid grade
    assert has_grade(None, 5) is False
    assert has_grade(3, 0) is False
    assert has_grade(3, None) is False
    assert Scored("t", "agg", 1, "agg1", "r", False, n_passed=3, n_criteria=4).frac == 0.75
    assert Scored("t", "agg", 1, "agg1", "r", False).frac is None


def test_judge_one_scores():
    fake = FakeScorer({"n_passed": 4, "n_criteria": 4})
    s = judge_one(fake, "t1", "agg", 1, "agg1", "run-1", Path("r1"))
    assert s.all_pass is True
    assert s.raw == {"n_passed": 4, "n_criteria": 4}
    assert s.error == ""

    fake = FakeScorer({"n_passed": 3, "n_criteria": 4})
    s = judge_one(fake, "t1", "agg", 1, "agg1", "run-1", Path("r1"))
    assert s.all_pass is False
    assert s.graded is True

    fake = FakeScorer({"n_passed": 3, "n_criteria": 4, "all_pass": True})
    s = judge_one(fake, "t1", "agg", 1, "agg1", "run-1", Path("r1"))
    assert s.all_pass is True  # an explicit value from the judge wins
    assert s.raw == {"n_passed": 3, "n_criteria": 4, "all_pass": True}


def test_judge_one_failure_and_empty():
    s = judge_one(FakeScorer(error=RuntimeError("boom")), "t1", "agg", 1, "agg1", "r", Path("r1"))
    assert s.error == "RuntimeError: boom"
    assert s.graded is False
    assert s.frac is None

    s = judge_one(FakeScorer({}), "t1", "agg", 1, "agg1", "r", Path("r1"))
    assert s.error == "judge returned nothing"
    assert s.graded is False


def test_judge_selections_parallel(tmp_path):
    fake = FakeScorer(lambda name: {"n_passed": int(name[-1]), "n_criteria": 4})
    sels = [_sel(tmp_path, f"r{i}", chosen_run_id=f"run-{i}") for i in (1, 2, 3)]
    out = judge_selections(fake, sels, parallel=2)
    assert len(out) == 3
    assert all(isinstance(s, Scored) for s in out)
    # Order is not guaranteed under concurrency, so compare by label.
    by_label = {s.label: (s.run_id, s.n_passed, s.error) for s in out}
    assert by_label == {
        "r1": ("run-1", 1, ""),
        "r2": ("run-2", 2, ""),
        "r3": ("run-3", 3, ""),
    }
    assert sorted(fake.calls) == [("r1", "t1"), ("r2", "t1"), ("r3", "t1")]


def test_judge_selections_incomplete_skipped(tmp_path):
    msg = "selection did not complete successfully"
    fake = FakeScorer({"n_passed": 1, "n_criteria": 1})
    sels = [
        _sel(tmp_path, "r1", ok=False),
        _sel(tmp_path, "r2", chosen_run_dir=None),
        _sel(tmp_path, "r3", chosen_label=""),
    ]
    out = judge_selections(fake, sels, parallel=2)
    assert len(out) == 3
    assert [s.error for s in out] == [msg, msg, msg]
    assert fake.calls == []  # the adapter is never asked about an incomplete selection


def test_judge_selections_legacy_arm_key(tmp_path):
    sel = _sel(tmp_path, "c1", k=2)
    del sel["mode"]
    sel["arm"] = "seq"
    fake = FakeScorer({"n_passed": 1, "n_criteria": 2})
    (s,) = judge_selections(fake, [sel], parallel=1)
    assert s.mode == "seq"
    assert s.graded is True


def test_judge_selections_empty():
    assert judge_selections(FakeScorer({}), []) == []


def test_write_creates_dirs_and_serialises(tmp_path):
    rows = [
        Scored(
            task_id="t1",
            mode="agg",
            k=1,
            label="agg1",
            run_id="run-1",
            chosen_is_base=False,
            n_passed=1,
            n_criteria=2,
            raw={"where": Path("x") / "y"},
        ),
        Scored(task_id="t2", mode="agg", k=1, label="agg1", run_id="run-2", chosen_is_base=False),
    ]
    target = tmp_path / "missing" / "nested" / "judged.json"
    assert not target.parent.exists()

    written = write(rows, target)

    assert written == target
    assert target.exists()
    data = json.loads(target.read_text(encoding="utf-8"))
    assert len(data) == 2
    assert data[0]["frac"] == 0.5
    assert data[0]["graded"] is True
    assert data[1]["frac"] is None
    assert data[1]["graded"] is False
    assert data[0]["raw"]["where"] == str(Path("x") / "y")  # Path written as a string


# ---------------------------------------------------------------- report


def test_summarise_groups_and_scores():
    rows = [
        _row("agg", 1, "agg1", passed=4, criteria=4),  # frac 1.0, all pass
        _row("agg", 1, "agg1", passed=2, criteria=4),  # frac 0.5, not all pass
        _row("agg", 1, "agg1", passed=None, criteria=None),  # ungraded
        _row("seq", 1, "c1", passed=4, criteria=4),
    ]
    out = summarise(
        rows,
        fell_back={("agg", 1): 2},
        usd={("agg", 1): 0.123456},
    )
    by_mode = {s.mode: s for s in out}
    assert len(out) == 2
    assert set(by_mode) == {"agg", "seq"}

    agg = by_mode["agg"]
    assert agg.n == 2
    assert agg.n_ungraded == 1
    assert agg.score == round(100 * ((1.0 + 0.5) / 2), 2)  # 75.0
    assert agg.all_pass == 50.0  # 1 of the 2 graded rows
    assert agg.fell_back == 2
    assert agg.usd == 0.12  # injected, rounded to cents

    seq = by_mode["seq"]
    assert seq.n == 1
    assert seq.n_ungraded == 0
    assert seq.score == 100.0
    assert seq.all_pass == 100.0
    assert seq.fell_back == 0
    assert seq.usd == 0.0


def test_summary_kind_classification():
    assert _kind(_row("agg", 1, "agg1")) == "final"
    assert _kind(_row("agg", 1, "c1")) == "candidate"
    assert _kind(_row("agg", 1, "base0", base=True)) == "base"
    assert _kind(_row("seq", 2, "c1")) == "final"
    assert _kind(_row("seq", 2, "c3")) == "candidate"


def test_summary_line_variants():
    empty = Summary(mode="agg", k=1)
    assert "no graded task" in empty.line(bench="lab")

    lab = Summary(
        mode="agg",
        k=1,
        n=2,
        n_ungraded=1,
        score=50.0,
        all_pass=50.0,
        fell_back=2,
    )
    line = lab.line(bench="lab")
    assert "partial" in line
    assert "| pass" in line
    assert "ungraded 1" in line
    assert "fell back 2" in line

    plain = Summary(mode="seq", k=2, n=2, score=50.0, all_pass=0.0)
    plain_line = plain.line()
    assert "score" in plain_line
    assert "partial" not in plain_line


def test_render_notes_and_warnings():
    rows = [
        # parallel k=1: every pick is the reference output and the mode's own final never wins.
        *[
            _row("agg", 1, "base0", passed=1, criteria=2, base=True, metric="weighted")
            for _ in range(4)
        ],
        # sequential k=1: picks its final, but graded rows carry two scoring units.
        *[
            _row(
                "seq",
                1,
                "c1",
                passed=2,
                criteria=4,
                metric="weighted" if i % 2 == 0 else "unweighted",
            )
            for i in range(4)
        ],
        # parallel k=2: only here to check ordering by (k, mode).
        _row("agg", 2, "agg1", passed=1, criteria=2, metric="weighted"),
    ]
    summaries = summarise(rows, fell_back={("agg", 1): 2})
    out = render(summaries, title="Bench")

    # Title with an "=" underline.
    lines = out.splitlines()
    assert lines[0] == "Bench"
    assert lines[1] == "=" * 40

    # The k=1 agg/seq pair is a noise floor note.
    assert "NOISE FLOOR" in out

    # Warnings: final, reference output, fell back, mixed units.
    assert "WARNING  parallel k=1: the mode's own final was chosen on only 0/4 tasks" in out
    assert "WARNING  parallel k=1: selection chose a reference output on 4/4 tasks" in out
    assert "WARNING  parallel k=1: 2 stage(s) fell back to the inherited harness" in out
    assert "WARNING  sequential k=1: graded rows carry MIXED scoring units" in out

    # Rows are ordered by (k, mode).
    i_agg1 = out.index("parallel k=1: n=")
    i_seq1 = out.index("sequential k=1: n=")
    i_agg2 = out.index("parallel k=2: n=")
    assert i_agg1 < i_seq1 < i_agg2


def test_render_unknown_mode_at_k1():
    # Two modes at k=1 that are not both agg/seq: render should not raise.
    summaries = [
        Summary(mode="agg", k=1, n=1, score=1.0, all_pass=100.0),
        Summary(mode="foo", k=1, n=1, score=2.0, all_pass=100.0),
    ]
    out = render(summaries)
    assert isinstance(out, str)
    assert "NOTE" not in out


def test_render_three_modes_at_k1_no_note():
    summaries = [
        Summary(mode="agg", k=1, n=1, score=1.0, all_pass=100.0),
        Summary(mode="seq", k=1, n=1, score=2.0, all_pass=100.0),
        Summary(mode="foo", k=1, n=1, score=3.0, all_pass=100.0),
    ]
    out = render(summaries)
    assert isinstance(out, str)
    assert "NOTE  at k=1" not in out


def test_summarise_non_dict_raw():
    row = Scored(
        task_id="t1",
        mode="agg",
        k=1,
        label="agg1",
        run_id="run-1",
        chosen_is_base=False,
        n_passed=1,
        n_criteria=2,
        raw="not a dict",
    )
    (s,) = summarise([row])
    assert s.n == 1
    assert s.metrics == ()


def test_summarise_render_empty():
    assert summarise([]) == []
    assert render([]) == ""

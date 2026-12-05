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

"""TEST-A: core.report — per-(mode, k) summaries, picked-output counts, and the warnings."""

from harness2.core.judge import Scored
from harness2.core.report import _kind, render, summarise


def _row(mode="agg", k=1, label="agg1", passed=1, criteria=1, base=False, metric="accuracy",
         all_pass=None):
    return Scored(
        task_id=f"t-{label}",
        mode=mode,
        k=k,
        label=label,
        run_id=f"ns/{label}",
        chosen_is_base=base,
        n_passed=passed,
        n_criteria=criteria,
        all_pass=bool(passed == criteria) if all_pass is None else all_pass,
        raw={"metric": metric},
    )


def test_kind_classifies_outputs_by_mode():
    assert _kind(_row(label="base1", base=True)) == "base"
    assert _kind(_row(mode="agg", label="agg2")) == "final"
    assert _kind(_row(mode="agg", label="inv1")) == "candidate"
    assert _kind(_row(mode="seq", k=2, label="c2")) == "final"
    assert _kind(_row(mode="seq", k=2, label="c3")) == "candidate"


def test_summarise_groups_by_mode_and_k_and_scores_mean():
    rows = [
        _row(label="agg1", passed=1, criteria=1),
        _row(label="agg1", passed=0, criteria=1),
        _row(mode="seq", label="c1", passed=1, criteria=2, all_pass=False),
    ]
    by = {(s.mode, s.k): s for s in summarise(rows)}
    agg = by[("agg", 1)]
    assert agg.n == 2 and agg.score == 50.0 and agg.all_pass == 50.0
    seq = by[("seq", 1)]
    assert seq.n == 1 and seq.score == 50.0 and seq.all_pass == 0.0


def test_ungraded_rows_are_counted_then_excluded():
    rows = [_row(passed=1, criteria=1), _row(label="agg2", passed=None, criteria=None)]
    s = summarise(rows)[0]
    assert s.n == 1 and s.n_ungraded == 1 and s.score == 100.0


def test_fell_back_and_usd_are_attached_per_group():
    rows = [_row()]
    s = summarise(rows, fell_back={("agg", 1): 2}, usd={("agg", 1): 0.456})[0]
    assert s.fell_back == 2
    assert s.usd == 0.46


def test_line_formats_lab_partial_and_pass():
    s = summarise([_row(passed=1, criteria=2)])[0]
    assert "score  50.00%" in s.line()
    assert "partial  50.00% | pass   0.0%" in s.line(bench="lab")


def test_render_notes_noise_floor_when_both_modes_at_k1():
    rows = [_row(mode="agg", label="agg1", passed=1), _row(mode="seq", label="c1", passed=0)]
    text = render(summarise(rows), title="T", bench="demo")
    assert text.startswith("T\n")
    assert "NOISE FLOOR" in text


def test_render_warns_when_base_was_chosen_most_of_the_time():
    rows = [_row(label="base1", base=True, passed=1) for _ in range(5)]
    text = render(summarise(rows))
    assert "selection chose a reference output on 5/5 tasks" in text


def test_render_warns_on_mixed_units():
    rows = [_row(metric="points", passed=1), _row(metric="criteria", passed=1, label="agg2")]
    text = render(summarise(rows))
    assert "MIXED scoring units" in text


def test_render_warns_on_fallbacks():
    text = render(summarise([_row()], fell_back={("agg", 1): 1}))
    assert "fell back to the inherited harness" in text

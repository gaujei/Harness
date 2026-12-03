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

"""TEST-A: core.context — the evidence layout shown to a model and the leak tripwires.

`build()` needs a full benchmark adapter and is covered by the demo sweep tests; this file
covers the pure parts that decide what a model may see.
"""

import pytest

from harness2.core import context


def _tree(**kw) -> context.ContextTree:
    base = dict(
        root=None,
        task_id="t1",
        rollouts=[],
        deliverables=[],
        harness_files=0,
        library=False,
        pool=[],
    )
    base.update(kw)
    return context.ContextTree(**base)


def test_layout_always_lists_the_task_only():
    layout = _tree().layout
    assert "context/task.md" in layout
    assert "context/rollouts/" not in layout
    assert "context/library/" not in layout


def test_layout_mentions_only_what_exists():
    layout = _tree(
        source_files=2,
        decisions=1,
        rollouts=["base1", "cand1"],
        deliverables=["base1"],
        harness_files=5,
        pool=["c1"],
        library=True,
    ).layout
    for needle in (
        "context/source/",
        "context/decisions/",
        "context/rollouts/",
        "base1.md, cand1.md",
        "context/deliverables/<label>/",
        "(5 files)",
        "context/pool/",
        "1 candidates",
        "context/library/",
    ):
        assert needle in layout, needle


def test_layout_truncates_long_rollout_lists():
    names = [f"r{i}" for i in range(8)]
    layout = _tree(rollouts=names).layout
    assert "(+2 more)" in layout
    assert "r5.md" in layout and "r6.md" not in layout.split("(+2 more)")[0]


def test_layout_names_only_deliverables_say_so():
    layout = _tree(deliverables=["base1"], deliverables_mode="names").layout
    assert "names only" in layout
    assert "deliberately" in layout


def test_mission_points_at_evidence_and_keeps_the_job():
    m = context.mission(_tree(rollouts=["base1"]), job="  Improve the ledger harness.  ")
    assert m.startswith("Improve the ledger harness.")
    assert "# YOUR EVIDENCE" in m
    assert "context/rollouts/" in m
    assert "Do not diagnose it as a solver failure" in m


def test_leak_check_passes_on_clean_tree(tmp_path):
    (tmp_path / "answer.txt").write_text("Total: 20.25\n")
    context.assert_no_leak_paths(tmp_path, ["reference_answer.txt"])  # no raise


def test_leak_check_rejects_answer_key_by_name(tmp_path):
    sub = tmp_path / "task"
    sub.mkdir()
    (sub / "reference_answer.txt").write_text("42")
    with pytest.raises(ValueError, match="answer-key path"):
        context.assert_no_leak_paths(tmp_path, ["reference_answer.txt"])


def test_leak_check_is_noop_without_patterns_or_dir(tmp_path):
    context.assert_no_leak_paths(tmp_path, [])
    context.assert_no_leak_paths(tmp_path / "missing", ["x"])


def test_grader_verdict_in_file_name_is_refused(tmp_path):
    (tmp_path / "deterministic_eval_summary.md").write_text("ok")
    with pytest.raises(ValueError, match="in its NAME"):
        context.assert_no_grader_verdicts(tmp_path)


def test_grader_verdict_in_content_is_refused(tmp_path):
    (tmp_path / "notes.md").write_text('blob {"pass_rate": 0.9}')
    with pytest.raises(ValueError, match="contains marker"):
        context.assert_no_grader_verdicts(tmp_path)


def test_grader_verdict_in_binary_suffix_is_not_scanned(tmp_path):
    (tmp_path / "chart.png").write_bytes(b'"pass_rate"')
    context.assert_no_grader_verdicts(tmp_path)  # .png is outside the scanned suffixes


def test_harness_tree_with_marker_is_refused():
    with pytest.raises(ValueError, match="grader-verdict marker"):
        context.assert_tree_has_no_grader_verdicts({"scripts/a.py": '{"passed_count": 3}'})


def test_harness_tree_with_marker_in_name_is_refused():
    with pytest.raises(ValueError, match="in its NAME"):
        context.assert_tree_has_no_grader_verdicts({"deterministic_eval_result.txt": "fine"})


def test_clean_harness_tree_is_accepted():
    context.assert_tree_has_no_grader_verdicts({"systemprompt.md": "Reconcile the ledger.\n"})

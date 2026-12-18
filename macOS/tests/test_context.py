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

"""TEST-A: core.context — the evidence layout shown to a model and the leak tripwires.

`build()` needs a full benchmark adapter and is covered by the demo sweep tests; this file
covers the pure parts that decide what a model may see.
"""

from pathlib import Path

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


# --- D-12 (ported from win/docs WIN-FIX-D12): never rmtree a dangerous destination ---------


def _guard_rmtree(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("rmtree must not run for an unsafe destination")

    monkeypatch.setattr(context.shutil, "rmtree", fail)


def test_build_rejects_empty_and_dot_dest(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    keep = tmp_path / "keep.txt"
    keep.write_text("keep", encoding="utf-8")
    _guard_rmtree(monkeypatch)
    for dest in ("", ".", "  "):
        with pytest.raises(ValueError, match="unsafe context destination"):
            context.build(dest, None, "t1")
    assert keep.read_text(encoding="utf-8") == "keep"


def test_build_rejects_parent_reference_dest(tmp_path, monkeypatch):
    # "..", "x/.." and "../.." resolve to a directory above the intended tree; deleting them
    # would remove the parent. A ".." in the middle (a/../b) is still an ordinary path.
    work = tmp_path / "work"
    (work / "sub").mkdir(parents=True)
    keep = work / "keep.txt"
    keep.write_text("keep", encoding="utf-8")
    monkeypatch.chdir(work / "sub")
    _guard_rmtree(monkeypatch)
    for dest in ("..", "sub/..", "../..", "../", Path(".."), str(work / "sub" / "..")):
        with pytest.raises(ValueError, match="unsafe context destination"):
            context.build(dest, None, "t1")
    assert keep.read_text(encoding="utf-8") == "keep"


def test_build_rejects_cwd_and_its_ancestors(tmp_path, monkeypatch):
    # The working directory and every directory above it must never be rebuilt: deleting
    # them removes the project the process is running in.
    work = tmp_path / "work"
    inner = work / "inner"
    inner.mkdir(parents=True)
    keep = work / "keep.txt"
    keep.write_text("keep", encoding="utf-8")
    monkeypatch.chdir(inner)
    _guard_rmtree(monkeypatch)
    for dest in (inner, str(inner), work, str(work), tmp_path, Path(tmp_path.anchor)):
        with pytest.raises(ValueError, match="unsafe context destination"):
            context.build(dest, None, "t1")
    assert keep.read_text(encoding="utf-8") == "keep"


def test_check_dest_rejects_cwd_with_different_letter_case(tmp_path, monkeypatch):
    # On a case-insensitive filesystem the same directory can be spelled in other cases;
    # resolve() does not restore the on-disk case, so the check compares by identity.
    work = tmp_path / "Work"
    inner = work / "Inner"
    inner.mkdir(parents=True)
    swapped = Path(str(inner).swapcase())
    if not swapped.exists():
        pytest.skip("filesystem is case-sensitive")
    monkeypatch.chdir(inner)
    for dest in (swapped, Path(str(work).swapcase()), Path(str(work).lower())):
        with pytest.raises(ValueError, match="unsafe context destination"):
            context._check_dest(dest)


def test_check_dest_refuses_when_cwd_is_gone(tmp_path, monkeypatch):
    # Without a working directory the check cannot tell what is safe, so it refuses.
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    with pytest.raises(ValueError, match="unsafe context destination"):
        context._check_dest(tmp_path / "anything")


def test_check_dest_accepts_children_and_siblings_of_cwd(tmp_path, monkeypatch):
    work = tmp_path / "work"
    inner = work / "inner"
    inner.mkdir(parents=True)
    monkeypatch.chdir(inner)
    for dest in (inner / "evidence", work / "sibling", tmp_path / "other"):
        assert context._check_dest(dest) == dest


def test_build_rejects_symlink_dest(tmp_path, monkeypatch):
    target = tmp_path / "target"
    target.mkdir()
    keep = target / "keep.txt"
    keep.write_text("keep", encoding="utf-8")
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"cannot create symlink: {exc}")
    _guard_rmtree(monkeypatch)
    with pytest.raises(ValueError, match="unsafe context destination"):
        context.build(link, None, "t1")
    assert keep.read_text(encoding="utf-8") == "keep"


def test_build_rejects_filesystem_root(tmp_path, monkeypatch):
    _guard_rmtree(monkeypatch)
    with pytest.raises(ValueError, match="unsafe context destination"):
        context.build(Path(tmp_path.anchor), None, "t1")


def test_check_dest_accepts_ordinary_destinations(tmp_path):
    existing = tmp_path / "evidence"
    existing.mkdir()
    (existing / "old.txt").write_text("old", encoding="utf-8")
    assert context._check_dest(existing) == existing
    assert context._check_dest(str(tmp_path / "not-yet-created")) == tmp_path / "not-yet-created"
    assert context._check_dest(tmp_path / "a" / ".." / "b") == tmp_path / "a" / ".." / "b"


# Failure cleanup (ported from the Windows port's D-6 fix): a build that raises must not leave
# a half-written tree behind, because a leftover could hold the very file that was refused.
class _MinimalAdapter:
    """Just enough adapter for `build` with no rollouts, pool or library."""

    def __init__(self, spec, prompt_error=None):
        self.spec = spec
        self._prompt_error = prompt_error

    def task_prompt(self, task_id):
        if self._prompt_error is not None:
            raise self._prompt_error
        return f"prompt for {task_id}"


def test_build_failure_leaves_no_refused_file(tmp_path, make_bench_spec):
    harness = tmp_path / "harness"
    harness.mkdir()
    (harness / "SKILL.md").write_text(f"# skill\nread {context.GRADER_VERDICT_MARKERS[0]}", encoding="utf-8")
    dest = tmp_path / "dest"
    with pytest.raises(ValueError):
        context.build(dest, _MinimalAdapter(make_bench_spec()), "t1", harness_dir=harness)
    assert not (dest / "harness" / "SKILL.md").exists()


def test_build_failure_removes_dest_on_other_error(tmp_path, make_bench_spec):
    adapter = _MinimalAdapter(make_bench_spec(), prompt_error=RuntimeError("forced build failure"))
    dest = tmp_path / "dest"
    with pytest.raises(RuntimeError, match="forced build failure"):
        context.build(dest, adapter, "t1")
    assert not dest.exists()


def test_build_success_keeps_dest_and_clears_stale(tmp_path, make_bench_spec):
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "stale.txt").write_text("stale", encoding="utf-8")
    tree = context.build(dest, _MinimalAdapter(make_bench_spec()), "t1")
    assert tree.root == dest
    assert (dest / "task.md").read_text(encoding="utf-8") == "prompt for t1"
    assert not (dest / "stale.txt").exists()

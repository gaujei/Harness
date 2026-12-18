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

"""Tests for core/context.py (the evidence tree and its leak tripwires).

Only temporary directories (tmp_path) are used. No real claude/opencode/bun is called;
the benchmark adapter is the fake in tests/fixtures/fake_adapter.py.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from harness2.core.context import (
    GRADER_VERDICT_MARKERS,
    ContextTree,
    assert_no_grader_verdicts,
    assert_no_leak_paths,
    assert_tree_has_no_grader_verdicts,
    build,
    mission,
)
from harness2.core.spec import RunView
from tests.fixtures.fake_adapter import FakeAdapter

MARKER = GRADER_VERDICT_MARKERS[0]  # "deterministic_eval_summary"
LEAK = ("answers/*",)


def _write(path: Path, body: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _rollout(root: Path, label: str) -> RunView:
    run_dir = root / "runs" / label
    run_dir.mkdir(parents=True, exist_ok=True)
    return RunView(label=label, run_id=label, run_dir=run_dir, ok=True, delivered=True)


def test_build_rejects_empty_and_dot_dest(tmp_path, make_bench_spec, monkeypatch):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    monkeypatch.chdir(tmp_path)
    keep = _write(tmp_path / "keep.txt", "keep")
    file_count = len(list(tmp_path.iterdir()))

    for dest in ("", ".", "  "):
        with pytest.raises(ValueError, match="unsafe context destination"):
            build(dest, adapter, "t1")

    assert keep.exists()
    assert len(list(tmp_path.iterdir())) == file_count


def test_build_rejects_symlink_dest(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    target = tmp_path / "target"
    target.mkdir()
    keep = _write(target / "keep.txt", "keep")
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"cannot create symlink: {exc}")

    with pytest.raises(ValueError, match="unsafe context destination"):
        build(link, adapter, "t1")

    assert keep.exists()


def test_build_rejects_root_dest(tmp_path, make_bench_spec, monkeypatch):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")

    def fail_rmtree(*args, **kwargs):
        raise AssertionError("rmtree must not run for a root destination")

    monkeypatch.setattr(shutil, "rmtree", fail_rmtree)
    with pytest.raises(ValueError, match="unsafe context destination"):
        build(Path(tmp_path.anchor), adapter, "t1")


def test_build_rejects_junction_dest(tmp_path, make_bench_spec):
    if os.name != "nt":
        pytest.skip("junctions require Windows")

    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    target = tmp_path / "target"
    target.mkdir()
    keep = _write(target / "keep.txt", "keep")
    junction = tmp_path / "junction"
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(target)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip(f"cannot create junction: {result.stderr or result.stdout}")

    with pytest.raises(ValueError, match="unsafe context destination"):
        build(junction, adapter, "t1")

    assert keep.exists()


def test_build_normal_dest_unchanged(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    dest = tmp_path / "dest"
    _write(dest / "stale.txt", "stale")

    tree = build(dest, adapter, "t1")

    assert tree.root == dest
    assert (dest / "task.md").exists()
    assert not (dest / "stale.txt").exists()


def test_build_rejects_dotdot_tail_dest(tmp_path, make_bench_spec, monkeypatch):
    # The destination resolves to tmp_path/w2, which is outside the cwd, so only the ".." check catches it.
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    work = tmp_path / "w"
    work.mkdir()
    monkeypatch.chdir(work)
    w2 = tmp_path / "w2"
    sub = w2 / "sub"
    sub.mkdir(parents=True)
    keep = _write(w2 / "keep.txt", "keep")

    for dest in (str(sub / ".."), str(tmp_path / "w2" / ".." / "w2" / "sub" / "..")):
        with pytest.raises(ValueError, match="unsafe context destination"):
            build(dest, adapter, "t1")

    assert keep.exists()
    assert sub.exists()


def test_build_keeps_inner_dotdot_dest(tmp_path, make_bench_spec, monkeypatch):
    # Control: ".." in the middle of a path is an ordinary path and still builds.
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    work = tmp_path / "w"
    work.mkdir()
    monkeypatch.chdir(work)
    (tmp_path / "w2" / "sub").mkdir(parents=True)
    dest = tmp_path / "w2" / "sub" / ".." / "out"

    build(dest, adapter, "t1")

    assert (tmp_path / "w2" / "out" / "task.md").exists()


def test_build_rejects_cwd_and_ancestor_dest(tmp_path, make_bench_spec, monkeypatch):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    work = tmp_path / "w"
    work.mkdir()
    monkeypatch.chdir(work)
    keep = _write(work / "keep.txt", "keep")

    for dest in (work, tmp_path):
        with pytest.raises(ValueError, match="unsafe context destination"):
            build(dest, adapter, "t1")

    assert keep.exists()


def test_build_allows_cwd_child_and_sibling(tmp_path, make_bench_spec, monkeypatch):
    # Control: a child of the cwd and a sibling of it are not the cwd or its ancestors.
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    work = tmp_path / "w"
    work.mkdir()
    monkeypatch.chdir(work)

    build(work / "child", adapter, "t1")
    build(tmp_path / "sibling", adapter, "t1")

    assert (work / "child" / "task.md").exists()
    assert (tmp_path / "sibling" / "task.md").exists()


@pytest.mark.skipif(os.name != "nt", reason="case-insensitive comparison is a Windows/NTFS check here")
def test_build_rejects_case_variant_cwd_dest(tmp_path, make_bench_spec, monkeypatch):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    work = tmp_path / "CaseDir"
    work.mkdir()
    monkeypatch.chdir(work)
    keep = _write(work / "keep.txt", "keep")
    variant = Path(str(work).swapcase())
    assert variant.exists()

    with pytest.raises(ValueError, match="unsafe context destination"):
        build(variant, adapter, "t1")

    assert keep.exists()


def test_build_rejects_when_cwd_is_gone(tmp_path, make_bench_spec, monkeypatch):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    keep = _write(tmp_path / "keep.txt", "keep")

    def gone(cls):
        raise FileNotFoundError("current working directory was deleted")

    monkeypatch.setattr(Path, "cwd", classmethod(gone))
    with pytest.raises(ValueError, match="unsafe context destination"):
        build(tmp_path / "dest", adapter, "t1")

    assert keep.exists()
    assert not (tmp_path / "dest").exists()


@pytest.mark.skipif(os.name != "nt", reason="junctions require Windows")
def test_build_rejects_junction_ancestor_dest(tmp_path, make_bench_spec, monkeypatch):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    work = tmp_path / "w"
    work.mkdir()
    monkeypatch.chdir(work)
    target = tmp_path / "target"
    target.mkdir()
    keep = _write(target / "keep.txt", "keep")
    junction = tmp_path / "jct"
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(target)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip(f"cannot create junction: {result.stderr or result.stdout}")

    with pytest.raises(ValueError, match="unsafe context destination"):
        build(junction / "sub", adapter, "t1")

    assert keep.exists()


# ---------------------------------------------------------------------------------------
# 4-1  assert_no_leak_paths
# ---------------------------------------------------------------------------------------
def test_assert_no_leak_paths(tmp_path):
    root = tmp_path / "tree"
    _write(root / "answers" / "key.json")
    with pytest.raises(ValueError, match=r"answers/key\.json"):
        assert_no_leak_paths(root, ["answers/*"])

    # Nested copy with the same name is caught by the "*/pattern" form.
    nested = tmp_path / "nested"
    _write(nested / "sub" / "answers" / "key.json")
    with pytest.raises(ValueError, match=r"sub/answers/key\.json"):
        assert_no_leak_paths(nested, ["answers/*"])

    # At most 8 hits are listed in the message.
    many = tmp_path / "many"
    for i in range(10):
        _write(many / "answers" / f"k{i:02d}.json")
    with pytest.raises(ValueError) as exc:
        assert_no_leak_paths(many, ["answers/*"])
    msg = str(exc.value)
    assert "answers/k00.json" in msg
    assert "answers/k07.json" in msg
    assert "answers/k08.json" not in msg

    # No pattern, or a root that does not exist: both pass silently.
    assert_no_leak_paths(root, ())
    assert_no_leak_paths(tmp_path / "does-not-exist", ["answers/*"])


# ---------------------------------------------------------------------------------------
# 4-2  assert_no_grader_verdicts: file name, .md body, non-scanned suffix, empty markers
# ---------------------------------------------------------------------------------------
def test_assert_no_grader_verdicts_name_and_body(tmp_path):
    by_name = tmp_path / "by_name"
    _write(by_name / f"{MARKER}.txt", "harmless")
    with pytest.raises(ValueError, match="in its NAME"):
        assert_no_grader_verdicts(by_name)

    by_body = tmp_path / "by_body"
    _write(by_body / "notes.md", f"prefix text {MARKER} suffix text")
    with pytest.raises(ValueError, match="at offset"):
        assert_no_grader_verdicts(by_body)

    # A .bin file is not scanned, so a marker inside it passes.
    binary = tmp_path / "binary"
    _write(binary / "blob.bin", MARKER)
    assert_no_grader_verdicts(binary)

    # Empty markers disable the check entirely.
    empty = tmp_path / "empty_markers"
    _write(empty / "notes.md", MARKER)
    assert_no_grader_verdicts(empty, markers=())


# ---------------------------------------------------------------------------------------
# 4-3  assert_tree_has_no_grader_verdicts: key, value, unscanned suffix
# ---------------------------------------------------------------------------------------
def test_assert_tree_no_grader_verdicts(tmp_path):
    with pytest.raises(ValueError, match="in its NAME"):
        assert_tree_has_no_grader_verdicts({f"notes/{MARKER}.md": "ok"})

    with pytest.raises(ValueError, match="grader-verdict marker"):
        assert_tree_has_no_grader_verdicts({"AGENTS.md": f"body with {MARKER} inside"})

    # `.bin` is outside the scan list, so the marker in its body is not reported.
    assert_tree_has_no_grader_verdicts({"data.bin": MARKER})


# ---------------------------------------------------------------------------------------
# 4-4  build: layout on a fresh destination (stale content is cleared first)
# ---------------------------------------------------------------------------------------
def test_context_build_layout(tmp_path, make_bench_spec):
    spec = make_bench_spec(leak_globs=LEAK)
    adapter = FakeAdapter(spec, tmp_path / "fake")

    src = tmp_path / "src"
    _write(src / "a.txt", "source text")
    _write(src / "answers" / "key.json", "{}")  # answer key: must not be copied
    adapter.task_files_map = {"t1": src}
    adapter.prompts = {"t1": "TASK PROMPT"}

    harness = tmp_path / "harness"
    _write(harness / "AGENTS.md", "# agents")
    library = tmp_path / "library"
    _write(library / "INDEX.md", "# index")

    dest = tmp_path / "dest"
    _write(dest / "stale.txt", "left over from an earlier build")

    rollouts = [_rollout(tmp_path, "r1"), _rollout(tmp_path, "r2")]
    tree = build(
        dest,
        adapter,
        "t1",
        rollouts,
        harness_dir=harness,
        library_dir=library,
    )

    assert not (dest / "stale.txt").exists(), "existing destination must be cleared first"
    assert (dest / "task.md").read_text(encoding="utf-8") == "TASK PROMPT"
    assert (dest / "source" / "a.txt").exists()
    assert not (dest / "source" / "answers" / "key.json").exists()
    assert (dest / "rollouts" / "r1.md").exists()
    assert (dest / "rollouts" / "r2.md").exists()
    assert (dest / "deliverables" / "r1.md").exists()
    assert (dest / "deliverables" / "r2.md").exists()
    assert (dest / "harness" / "AGENTS.md").exists()
    assert (dest / "library" / "INDEX.md").exists()

    assert isinstance(tree, ContextTree)
    assert tree.rollouts == ["r1", "r2"]
    assert tree.deliverables == ["r1", "r2"]
    assert tree.harness_files == 1
    assert tree.library is True
    assert tree.source_files == 1
    assert tree.pool == []
    assert tree.failed == []


# ---------------------------------------------------------------------------------------
# 4-5  build: every trajectory unreadable -> RuntimeError
# ---------------------------------------------------------------------------------------
def test_context_build_all_rollouts_fail(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    adapter.trajectory_map = {
        "r1": RuntimeError("unreadable r1"),
        "r2": OSError("unreadable r2"),
    }
    rollouts = [_rollout(tmp_path, "r1"), _rollout(tmp_path, "r2")]

    with pytest.raises(RuntimeError, match="no trajectory could be rendered"):
        build(tmp_path / "dest", adapter, "t1", rollouts)


# ---------------------------------------------------------------------------------------
# 4-6  build: a leak_globs file in harness_dir is refused before it is copied
# ---------------------------------------------------------------------------------------
def test_context_build_blocks_leak_globs_before_copy(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(leak_globs=LEAK), tmp_path / "fake")
    harness = tmp_path / "harness"
    _write(harness / "AGENTS.md", "# agents")
    _write(harness / "answers" / "key.json", "{}")

    dest = tmp_path / "dest"
    with pytest.raises(ValueError, match="answer-key path"):
        build(dest, adapter, "t1", harness_dir=harness)

    assert not (dest / "harness" / "answers" / "key.json").exists()


# ---------------------------------------------------------------------------------------
# 4-7  build: a harness file whose body carries a grader marker
# ---------------------------------------------------------------------------------------
def test_context_build_marker_in_harness_raises(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    harness = tmp_path / "harness"
    _write(harness / "SKILL.md", f"# skill\nread {MARKER} before editing")

    with pytest.raises(ValueError, match="grader verdict would enter model context"):
        build(tmp_path / "dest", adapter, "t1", harness_dir=harness)


def test_context_build_marker_leaves_no_copy(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")
    harness = tmp_path / "harness"
    _write(harness / "SKILL.md", f"# skill\nread {MARKER} before editing")

    dest = tmp_path / "dest"
    with pytest.raises(ValueError):
        build(dest, adapter, "t1", harness_dir=harness)

    # Correct behaviour: the refused file must not be left behind in dest.
    assert not (dest / "harness" / "SKILL.md").exists()


def test_context_build_cleans_dest_on_other_error(tmp_path, make_bench_spec):
    adapter = FakeAdapter(make_bench_spec(), tmp_path / "fake")

    def raise_runtime_error(task_id):
        raise RuntimeError("forced build failure")

    adapter.task_prompt = raise_runtime_error
    dest = tmp_path / "dest"
    with pytest.raises(RuntimeError, match="forced build failure"):
        build(dest, adapter, "t1")

    assert not dest.exists()


# ---------------------------------------------------------------------------------------
# 4-8  ContextTree.layout and mission()
# ---------------------------------------------------------------------------------------
def test_context_layout_and_mission(tmp_path):
    bare = ContextTree(
        root=tmp_path,
        task_id="t1",
        rollouts=[],
        deliverables=[],
        harness_files=0,
        library=False,
        pool=[],
    )
    assert "context/task.md" in bare.layout
    for absent in (
        "context/source/",
        "context/decisions/",
        "context/rollouts/",
        "context/deliverables/",
        "context/harness/",
        "context/pool/",
        "context/library/",
    ):
        assert absent not in bare.layout, f"layout mentions {absent} although it does not exist"

    eight = [f"r{i}" for i in range(1, 9)]
    full = ContextTree(
        root=tmp_path,
        task_id="t1",
        rollouts=eight,
        deliverables=eight,
        harness_files=2,
        library=False,
        pool=[],
        deliverables_mode="names",
    )
    layout = full.layout
    assert "r6.md" in layout
    assert "r7.md" not in layout
    assert "(+2 more)" in layout
    assert "names only" in layout

    text = mission(full, job="  JOB TEXT  ")
    assert text.startswith("JOB TEXT")
    assert "# YOUR EVIDENCE" in text
    assert full.layout in text

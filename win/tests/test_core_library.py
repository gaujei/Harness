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

"""Tests for core/library.py (the per-domain experience library).

Only temporary directories (tmp_path) are used. No real claude/opencode/bun is called.
"""

import sys
from pathlib import Path

import pytest

from harness2.core.library import (
    Library,
    domain_dir,
    has_experience,
    root_for,
    slug,
)
from harness2.core.spec import SurfaceSpec


def _surface() -> SurfaceSpec:
    """A minimal editable surface: AGENTS.md always on, skills under skills/."""
    return SurfaceSpec(
        name="test",
        always_on=("AGENTS.md",),
        always_on_max=8000,
        always_on_cap_reason="test",
        skill_dir="skills",
        skill_name_rule="overrides_dir",
        trigger_hint="test",
        autotrigger_file="AGENTS.md",
        trigger_line="- When test, read skills/{name}/SKILL.md and follow it.\n",
        subagent_requires_mode=False,
        plugin_dir=None,
        hooks_file=None,
        hook_events=frozenset(),
        compile_skill_scripts=False,
        reject_empty_always_on=False,
        stubs=(),
    )


def _tree(body: str = "be careful") -> dict[str, str]:
    return {
        "AGENTS.md": "# agents\n",
        "skills/x/SKILL.md": f"# skill x\n{body}\n",
    }


def _experience(**overrides) -> dict:
    exp = {
        "cue": "when the input has spaces",
        "lesson": "trim before parsing",
        "evidence": "rollout 2 failed without trim",
        "confidence": "high",
        "edits": "added trim to skill x",
    }
    exp.update(overrides)
    return exp


def test_library_name_helpers(tmp_path: Path):
    assert slug("a/b") == "a__b"
    assert domain_dir("Foo / Bar") == "Foo__Bar"
    assert domain_dir("a\\b") == "a__b"
    assert domain_dir("") == "unknown"

    base = tmp_path / "base"
    assert root_for(base, benchmark="bench", k=3, tag="shared") == base / "bench" / "shared"
    assert root_for(base, benchmark="bench", k=3) == base / "bench" / "k3"
    assert root_for(base, benchmark="bench", k=3, variant="v2") == base / "bench" / "k3-v2"


def test_has_experience():
    assert has_experience(_experience()) is True
    assert has_experience({"cue": "c", "lesson": "l"}) is False  # evidence missing
    assert has_experience(_experience(lesson="   ")) is False  # whitespace only
    assert has_experience(None) is False
    assert has_experience("cue lesson evidence") is False  # not a dict


def test_library_add_and_index(tmp_path: Path):
    lib = Library(tmp_path / "lib", "Foo / Bar", _surface())
    tree = _tree()

    d = lib.add("task-b", tree, why="fit the spec", label="c1", run_id="r9", experience=_experience())
    assert d == lib.entry_dir("task-b")
    assert (d / "harness" / "skills" / "x" / "SKILL.md").is_file()
    exp_text = (d / "EXPERIENCE.md").read_text(encoding="utf-8")
    assert exp_text.startswith("# task-b")
    assert "adopted" in exp_text
    assert "Transferable lesson" in exp_text
    assert "when the input has spaces" in exp_text  # cue

    lib.add("task-a", _tree("second"), label="c2", experience=_experience(cue="cue-a"))
    assert lib.entries() == ["task-a", "task-b"]  # sorted

    index = (lib.dir / "INDEX.md").read_text(encoding="utf-8")
    assert "## `harnesses/task-a/`" in index
    assert "## `harnesses/task-b/`" in index
    assert "cue-a" in index

    assert lib.context_dir() == lib.dir
    assert lib.tree_of("task-b") == tree


def test_library_add_without_experience_noop(tmp_path: Path):
    lib = Library(tmp_path / "lib", "dom", _surface())

    assert lib.add("t1", _tree(), experience=None) is None
    assert lib.add("t1", _tree(), experience={"cue": "c", "lesson": "l"}) is None
    assert not lib.entry_dir("t1").exists()
    assert not lib.exists()  # no INDEX.md written
    assert not lib.dir.exists()


@pytest.mark.parametrize(
    "tree_body, why, exp_overrides",
    [
        ("deterministic_eval_summary says 3/4", "", {}),  # marker in tree content
        ("clean body", "", {"evidence": 'score "pass_rate" was 0.9'}),  # marker in experience
        ("clean body", 'chosen because "pass_rate" was high', {}),  # marker in why
    ],
)
def test_library_add_rejects_grader_verdicts(tmp_path: Path, tree_body, why, exp_overrides):
    lib = Library(tmp_path / "lib", "dom", _surface())

    with pytest.raises(ValueError):
        lib.add(
            "task-x",
            _tree(tree_body),
            why=why,
            experience=_experience(**exp_overrides),
        )
    assert not lib.entry_dir("task-x").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="backslash is a path separator only on Windows")
def test_library_entry_dir_backslash_cannot_escape(tmp_path: Path):
    lib = Library(tmp_path / "lib", "dom", _surface())
    harnesses = (lib.dir / "harnesses").resolve()

    entry = lib.entry_dir("..\\evil").resolve()

    assert entry.is_relative_to(harnesses)


def test_slug_backslash_replaced():
    assert slug(r"a\b") == "a__b"


def test_entry_dir_rejects_escapes(tmp_path: Path):
    lib = Library(tmp_path / "lib", "dom", _surface())

    task_ids = ["", ".", ".."]
    if sys.platform == "win32":
        drive = tmp_path.drive.rstrip(":").upper()
        other_drive = "X" if drive != "X" else "W"
        task_ids.append(f"{other_drive}:evil")

    harnesses = lib.dir / "harnesses"
    harnesses.mkdir(parents=True)
    parent_file = lib.dir / "parent-marker.txt"
    parent_file.write_text("keep", encoding="utf-8")

    for task_id in task_ids:
        with pytest.raises(ValueError, match="task_id"):
            lib.entry_dir(task_id)

    with pytest.raises(ValueError, match="task_id"):
        lib.forget([".."])
    assert harnesses.is_dir()
    assert parent_file.is_file()


def test_library_entry_dir_slash_stays_inside(tmp_path: Path):
    lib = Library(tmp_path / "lib", "dom", _surface())
    harnesses = (lib.dir / "harnesses").resolve()

    assert slug("../evil") == "..__evil"
    entry = lib.entry_dir("../evil").resolve()
    assert entry.is_relative_to(harnesses)

    lib.add("../evil", _tree(), experience=_experience())
    assert lib.entries() == ["..__evil"]
    assert not (lib.dir / "evil").exists()


def test_library_forget_and_retain(tmp_path: Path):
    lib = Library(tmp_path / "lib", "dom", _surface())
    for tid in ("t1", "t2", "t3"):
        lib.add(tid, _tree(tid), experience=_experience(cue=f"cue-{tid}"))
    assert lib.entries() == ["t1", "t2", "t3"]

    # Unknown tasks are ignored.
    lib.forget(["no-such-task"])
    assert lib.entries() == ["t1", "t2", "t3"]

    # A removed entry disappears and INDEX.md is rebuilt without it.
    lib.forget(["t1"])
    assert lib.entries() == ["t2", "t3"]
    index = (lib.dir / "INDEX.md").read_text(encoding="utf-8")
    assert "harnesses/t1/" not in index
    assert "harnesses/t2/" in index

    # retain keeps only the named entries.
    lib.retain(["t3"])
    assert lib.entries() == ["t3"]
    index = (lib.dir / "INDEX.md").read_text(encoding="utf-8")
    assert "harnesses/t2/" not in index
    assert "harnesses/t3/" in index


def test_library_empty_domain(tmp_path: Path):
    lib = Library(tmp_path / "lib", "", _surface())

    index_path = lib.rebuild_index()

    assert "_(empty" in index_path.read_text(encoding="utf-8")
    assert lib.context_dir() is None

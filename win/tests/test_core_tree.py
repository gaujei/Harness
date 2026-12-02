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

"""Tests for core/tree.py (TEST-04).

Windows adaptation notes:
    - Tests cover Tree, SurfaceSpec classes and tree validation functions.
    - Tests verify skill/subagent name extraction and tree operations.
"""

from pathlib import Path

import pytest

from harness2.core.tree import (
    SurfaceSpec,
    Tree,
    is_allowed,
    is_tree,
    normalize_rel,
    read_tree,
    skill_names,
    subagent_names,
    validate,
    write_tree,
)


class TestSurfaceSpec:
    """Test SurfaceSpec dataclass."""

    def test_surface_spec_creation(self):
        """SurfaceSpec should create with required fields."""
        spec = SurfaceSpec(
            name="test",
            always_on=("AGENTS.md",),
            always_on_max=8000,
            always_on_cap_reason="test",
            skill_dir=".agents/skills",
            skill_name_rule="overrides_dir",
            trigger_hint="test",
            autotrigger_file="AGENTS.md",
            trigger_line="- When test, read .agents/skills/{name}/SKILL.md and follow it.\n",
            subagent_requires_mode=False,
            plugin_dir=None,
            hooks_file=".codex/hooks.json",
            hook_events=frozenset(["PostToolUse"]),
            compile_skill_scripts=True,
            reject_empty_always_on=True,
            stubs=(),
        )
        assert spec.name == "test"
        assert spec.skill_dir == ".agents/skills"


class TestTree:
    """Tree is a plain dict: rel path -> file content."""

    def test_tree_is_dict(self):
        tree: Tree = {"AGENTS.md": "content"}
        assert tree["AGENTS.md"] == "content"


SKILL = ".agents/skills/demo/SKILL.md"


class TestTreeFunctions:
    """Test tree manipulation functions."""

    def test_normalize_rel(self):
        assert normalize_rel("AGENTS.md") == "AGENTS.md"
        assert normalize_rel("./AGENTS.md") == "AGENTS.md"
        assert normalize_rel(".agents\\skills\\demo\\SKILL.md") == SKILL

    @pytest.mark.parametrize("bad", ["/etc/passwd", "../x", "a/../../x"])
    def test_normalize_rel_rejects_escapes(self, bad):
        with pytest.raises(ValueError):
            normalize_rel(bad)

    def test_is_allowed(self, sample_surface_spec):
        assert is_allowed(sample_surface_spec, "AGENTS.md")
        assert is_allowed(sample_surface_spec, SKILL)
        assert is_allowed(sample_surface_spec, "scripts/helper.py")
        assert not is_allowed(sample_surface_spec, "random.txt")
        assert not is_allowed(sample_surface_spec, "../escape")

    def test_is_tree_true(self, sample_surface_spec, tmp_tree):
        assert is_tree(sample_surface_spec, tmp_tree) is True

    def test_is_tree_false_for_invalid(self, sample_surface_spec, tmp_workspace):
        invalid_dir = tmp_workspace / "invalid"
        invalid_dir.mkdir()
        assert is_tree(sample_surface_spec, invalid_dir) is False
        assert is_tree(sample_surface_spec, tmp_workspace / "missing") is False

    def test_read_tree(self, sample_surface_spec, tmp_tree):
        (tmp_tree / "junk.txt").write_text("x", encoding="utf-8")
        rejected: list[str] = []
        tree = read_tree(sample_surface_spec, tmp_tree, rejected=rejected)
        assert tree == {"AGENTS.md": "# AGENTS.md\n"}
        assert rejected == ["junk.txt"]

    def test_read_tree_missing_dir(self, sample_surface_spec, tmp_workspace):
        assert read_tree(sample_surface_spec, tmp_workspace / "nope") == {}

    def test_write_then_read_roundtrip(self, sample_surface_spec, tmp_workspace):
        tree: Tree = {"AGENTS.md": "test content", SKILL: "# demo\n"}
        target = tmp_workspace / "output"
        write_tree(sample_surface_spec, tree, target)
        assert (target / "AGENTS.md").read_text(encoding="utf-8") == "test content"
        assert read_tree(sample_surface_spec, target) == tree

    def test_write_tree_replaces_editable_files_only(self, sample_surface_spec, tmp_workspace):
        target = tmp_workspace / "output"
        target.mkdir()
        (target / "keep.txt").write_text("keep", encoding="utf-8")
        (target / "AGENTS.md").write_text("old", encoding="utf-8")
        write_tree(sample_surface_spec, {"AGENTS.md": "new"}, target)
        assert (target / "keep.txt").read_text(encoding="utf-8") == "keep"
        assert (target / "AGENTS.md").read_text(encoding="utf-8") == "new"

    def test_write_tree_creates_empty_always_on(self, sample_surface_spec, tmp_workspace):
        target = tmp_workspace / "output"
        write_tree(sample_surface_spec, {}, target)
        assert (target / "AGENTS.md").read_text(encoding="utf-8") == ""

    def test_skill_names(self, sample_surface_spec):
        tree: Tree = {SKILL: "x", ".agents/skills/other/SKILL.md": "y", "AGENTS.md": ""}
        assert skill_names(sample_surface_spec, tree) == ["demo", "other"]

    def test_subagent_names(self, sample_surface_spec):
        tree: Tree = {"sub_agents/helper/AGENT.md": "x", "AGENTS.md": ""}
        assert subagent_names(sample_surface_spec, tree) == ["helper"]

    def test_validate_returns_census(self, sample_surface_spec):
        tree = {
            "AGENTS.md": "- When demo, read .agents/skills/demo/SKILL.md and follow it.\n",
            SKILL: "---\nname: demo\ndescription: demo skill\n---\n# demo\n",
        }
        census = validate(sample_surface_spec, tree)
        assert census["n_files"] == 2
        assert census["skills"] == 1
        assert census["always_on_chars"] == len(tree["AGENTS.md"])

    def test_validate_rejects_empty_always_on(self, sample_surface_spec):
        with pytest.raises(ValueError, match="empty"):
            validate(sample_surface_spec, {"AGENTS.md": "  \n"})

    def test_validate_rejects_over_cap(self, sample_surface_spec):
        with pytest.raises(ValueError, match="cap"):
            validate(sample_surface_spec, {"AGENTS.md": "x" * 9000})

    def test_validate_rejects_broken_script(self, sample_surface_spec):
        with pytest.raises(ValueError):
            validate(
                sample_surface_spec,
                {"AGENTS.md": "# ok\n", "scripts/bad.py": "def (:\n"},
            )

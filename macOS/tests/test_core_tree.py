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

"""Tests for core/tree.py (TEST-04).

macOS adaptation notes:
    - Tests cover Tree, SurfaceSpec classes and tree validation functions.
    - Tests verify skill/subagent name extraction and tree operations.
"""

from pathlib import Path

from harness2.core.tree import (
    SurfaceSpec,
    Tree,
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
    """Test Tree dataclass."""

    def test_tree_creation(self):
        """Tree should create with required fields."""
        tree = Tree(surface_name="test", files={})
        assert tree.surface_name == "test"

    def test_tree_with_files(self):
        """Tree should store files dictionary."""
        tree = Tree(surface_name="test", files={"AGENTS.md": "content"})
        assert tree.files["AGENTS.md"] == "content"


class TestTreeFunctions:
    """Test tree manipulation functions."""

    def test_normalize_rel(self):
        """normalize_rel should normalize relative paths."""
        assert normalize_rel("AGENTS.md") == "AGENTS.md"
        assert normalize_rel("./AGENTS.md") == "AGENTS.md"

    def test_is_tree_returns_boolean(self, tmp_tree):
        """is_tree should return True for valid tree."""
        assert is_tree(sample_surface_spec(), tmp_tree) is True

    def test_is_tree_returns_false_for_invalid(self, tmp_workspace):
        """is_tree should return False for invalid tree."""
        invalid_dir = tmp_workspace / "invalid"
        invalid_dir.mkdir()
        assert is_tree(sample_surface_spec(), invalid_dir) is False

    def test_read_tree_returns_tree(self, tmp_tree):
        """read_tree should return a Tree object."""
        tree = read_tree(sample_surface_spec(), tmp_tree)
        assert isinstance(tree, Tree)

    def test_write_tree_creates_files(self, tmp_workspace: Path):
        """write_tree should create files in directory."""
        tree = Tree(surface_name="test", files={"AGENTS.md": "test content"})
        target_dir = tmp_workspace / "output"
        target_dir.mkdir()
        write_tree(sample_surface_spec(), tree, target_dir)
        assert (target_dir / "AGENTS.md").is_file()

    def test_skill_names_returns_list(self, tmp_tree):
        """skill_names should return list of skill names."""
        skills = skill_names(sample_surface_spec(), tmp_tree)
        assert isinstance(skills, list)

    def test_subagent_names_returns_list(self, tmp_tree):
        """subagent_names should return list of subagent names."""
        subagents = subagent_names(sample_surface_spec(), tmp_tree)
        assert isinstance(subagents, list)

    def test_validate_returns_list(self, tmp_tree):
        """validate should return list of errors (empty for valid tree)."""
        errors = validate(sample_surface_spec(), tmp_tree)
        assert isinstance(errors, list)


# Import fixtures and pytest
import pytest
from tests.conftest import sample_surface_spec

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

"""Shared fixtures for Harness² macOS tests.

macOS adaptation notes:
    - Fixtures provide temporary directories and mock substrate instances for testing.
    - All fixtures use pathlib.Path for cross-platform compatibility.
"""

import json
import os
import shlex
import shutil
import stat
import sys
import tempfile
from pathlib import Path

import pytest

from harness2 import config

# The interpreter itself, not a virtualenv link: the proposer sandbox cannot read a venv kept
# under a home folder.
_PYTHON = os.path.realpath(sys.executable)
_FAKE_OPENCODE_PATH = str(Path(__file__).parent / "fixtures" / "fake_opencode.py")


@pytest.fixture(autouse=True)
def _fake_opencode_settings_pass(monkeypatch):
    """The proposer passes only allow-listed variables; the fake OpenCode is steered by its own."""
    from harness2.core import sandbox

    monkeypatch.setattr(sandbox, "SOLVER_ENV_ALLOW_PREFIX", (*sandbox.SOLVER_ENV_ALLOW_PREFIX, "FAKE_"))


@pytest.fixture(autouse=True)
def _own_home(monkeypatch, tmp_path_factory):
    """Exports move old files to `~/.Trash`: no test may reach the developer's real one.

    GIT_DIR and GIT_WORK_TREE make the metrics writer refuse; a run from a git hook must not.
    """
    monkeypatch.delenv("GIT_DIR", raising=False)
    monkeypatch.delenv("GIT_WORK_TREE", raising=False)
    home = tmp_path_factory.mktemp("home")
    (home / ".Trash").mkdir()
    monkeypatch.setenv("HOME", str(home))


@pytest.fixture(autouse=True)
def _remove_staged_trees(monkeypatch):
    """materialise() hands its staging folder to the caller, so here the tests remove it."""
    import shutil

    from harness2.substrate.codex import CodexSubstrate
    from harness2.substrate.opencode import OpencodeSubstrate

    staged = []
    for cls in (CodexSubstrate, OpencodeSubstrate):

        def recording(self, *args, _real=cls.materialise, **kwargs):
            install = _real(self, *args, **kwargs)
            staged.append(install.staging_dir)
            return install

        monkeypatch.setattr(cls, "materialise", recording)
    yield
    for path in staged:
        shutil.rmtree(path, ignore_errors=True)


def _fake_copy(folder: Path) -> str:
    """The fake OpenCode outside the home folder, where the proposer's sandbox can read it."""
    return str(shutil.copy(_FAKE_OPENCODE_PATH, folder / "fake_opencode.py"))


@pytest.fixture
def fake_opencode_bin(tmp_path: Path) -> str:
    """Create a shell wrapper that invokes fake_opencode.py.

    Returns the absolute path to the wrapper script, ready to be executed
    as ``subprocess.run(["<wrapper>", "run", ...])``.
    """
    wrapper = tmp_path / "fake_oc"
    wrapper.write_text(
        f"#!/bin/sh\nexec {shlex.quote(_PYTHON)} "
        f"{shlex.quote(_fake_copy(tmp_path))} \"$@\"\n",
        encoding="utf-8",
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(wrapper)


@pytest.fixture
def make_fake_opencode(tmp_path: Path):
    """Factory for a fake opencode wrapper with its FAKE_OC_* settings baked in.

    The settings live in the script itself because solver launches scrub the environment.
    """

    def _make(mode: str, **settings: str) -> str:
        wrapper = tmp_path / f"fake_oc_{mode}"
        env = {"FAKE_OC_MODE": mode, **settings}
        # The solver sandbox hides home directories, where this checkout may live.
        script = tmp_path / "fake_opencode.py"
        shutil.copyfile(_FAKE_OPENCODE_PATH, script)
        exports = "".join(f"export {k}={shlex.quote(v)}\n" for k, v in env.items())
        wrapper.write_text(
            f"#!/bin/sh\n{exports}exec {shlex.quote(_PYTHON)} "
            f"{shlex.quote(str(script))} \"$@\"\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        return str(wrapper)

    return _make


@pytest.fixture
def tmp_workspace(tmp_path: Path) -> Path:
    """Create a temporary workspace directory for testing."""
    return tmp_path


@pytest.fixture
def tmp_tree(tmp_workspace: Path) -> Path:
    """Create a temporary harness tree with minimal structure."""
    tree_dir = tmp_workspace / "tree"
    tree_dir.mkdir()
    (tree_dir / "AGENTS.md").write_text("# AGENTS.md\n", encoding="utf-8")
    (tree_dir / ".agents").mkdir()
    (tree_dir / "scripts").mkdir()
    (tree_dir / ".codex").mkdir()
    return tree_dir


@pytest.fixture
def tmp_oc_tree(tmp_workspace: Path) -> Path:
    """A minimal OpenCode harness tree (its always-on files differ from codex's AGENTS.md)."""
    tree_dir = tmp_workspace / "oc_tree"
    tree_dir.mkdir()
    (tree_dir / "systemprompt.md").write_text("# system prompt\n", encoding="utf-8")
    return tree_dir


@pytest.fixture
def tmp_staged(tmp_workspace: Path) -> Path:
    """Create a temporary staged directory for substrate materialise()."""
    staged_dir = tmp_workspace / "staged"
    staged_dir.mkdir()
    return staged_dir


@pytest.fixture
def tmp_runs(tmp_workspace: Path) -> Path:
    """Create a temporary runs directory for schedule testing."""
    runs_dir = tmp_workspace / "runs"
    runs_dir.mkdir()
    return runs_dir


@pytest.fixture
def tmp_library(tmp_workspace: Path) -> Path:
    """Create a temporary library directory for improver testing."""
    lib_dir = tmp_workspace / "library"
    lib_dir.mkdir()
    return lib_dir


@pytest.fixture
def sample_surface_spec():
    """Create a minimal SurfaceSpec for testing."""
    from harness2.core.tree import SurfaceSpec

    return SurfaceSpec(
        name="test",
        always_on=("AGENTS.md",),
        always_on_max=8000,
        always_on_cap_reason="test reason",
        skill_dir=".agents/skills",
        skill_name_rule="overrides_dir",
        trigger_hint="test trigger",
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


@pytest.fixture
def sample_channel_spec():
    """Create a minimal ChannelSpec for testing."""
    from harness2.core.spec import ChannelSpec

    return ChannelSpec(kind="opencode", model="lmstudio-community/qwen3.6-35b-a3b-mlx")


@pytest.fixture
def make_bench_spec(tmp_path: Path):
    """Factory for a valid BenchSpec; override any field via keyword arguments."""
    from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec

    def _make(**kw):
        ch = ChannelSpec(kind="opencode", model="test-model")
        kw.setdefault("name", "test_bench")
        kw.setdefault("runs_root", tmp_path / "runs")
        kw.setdefault("install_mode", "workspace_agents_md")
        kw.setdefault("prompts", BenchPrompts(work="drafting"))
        kw.setdefault("channels", {"proposer": ch, "selector": ch})
        return BenchSpec(**kw)

    return _make


@pytest.fixture
def sample_bench_spec(make_bench_spec):
    """Create a minimal valid BenchSpec for testing."""
    return make_bench_spec()


@pytest.fixture
def sample_runmark(tmp_path: Path):
    """Write a completion marker under tmp_path and return it as read back."""
    from harness2.core.runmark import mark_complete, read_mark

    mark_complete(tmp_path, run_id="run-001")
    return read_mark(tmp_path)


@pytest.fixture
def sample_ledger_entry():
    """Create a sample Ledger entry for testing."""
    from harness2.core.ledger import Entry

    return Entry("rollout", "base", 0.0, False, 1)


@pytest.fixture
def mock_substrate():
    """Create a mock substrate for testing."""
    from harness2.substrate.base import Substrate

    class MockSubstrate(Substrate):
        name = "mock"

        def surface(self):
            from harness2.core.tree import SurfaceSpec

            return SurfaceSpec(
                name="mock",
                always_on=(),
                always_on_max=0,
                always_on_cap_reason="mock",
                skill_dir="",
                skill_name_rule="",
                trigger_hint="",
                autotrigger_file="",
                trigger_line="",
                subagent_requires_mode=False,
                plugin_dir=None,
                hooks_file="",
                hook_events=frozenset(),
                compile_skill_scripts=False,
                reject_empty_always_on=False,
                stubs=(),
            )

        def materialise(self, tree_dir, spec, ctx):
            from harness2.substrate.base import Install

            return Install(
                staging_dir=Path(tree_dir),
                fingerprint="mock-fingerprint",
                extras={},
            )

        def execute(self, task_ref, install, run_ids, timeout):
            return []

        def read_trajectory(self, stream_path, *, obs_trunc, max_chars, args_trunc=400):
            return "(mock trajectory)"

        def preflight(self, **kwargs):
            pass

    return MockSubstrate()


@pytest.fixture
def sample_judged_row():
    """Create a sample judged row for testing."""
    from harness2.core.judge import Scored

    return Scored(
        task_id="test-task-001",
        mode="agg",
        k=1,
        label="agg1",
        run_id="run-001",
        chosen_is_base=False,
        n_passed=1,
        n_criteria=1,
        all_pass=True,
    )


@pytest.fixture
def sample_selection_record():
    """Create a sample selection record for testing."""
    return {
        "task_id": "test-task-001",
        "run_id": "run-001",
        "selected_at": "2026-01-01T00:00:00Z",
        "score": 1.0,
    }


@pytest.fixture
def sample_summary():
    """Create a sample per-mode report summary for testing."""
    from harness2.core.report import Summary

    return Summary(mode="agg", k=1, n=1, score=100.0, all_pass=100.0, usd=0.3)


@pytest.fixture(autouse=True)
def _no_solver_venv(monkeypatch, tmp_path):
    """A developer's dependencies/jb-solver-venv must not change what the tests run."""
    monkeypatch.setattr(config, "jb_solver_venv", lambda: tmp_path / "no-solver-venv")

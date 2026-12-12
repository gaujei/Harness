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

"""The virtualenv of document libraries opened to the JobBench solver."""

import shlex
import subprocess
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jb_opencode_runner as runner
from harness2.core import sandbox

needs_sandbox = pytest.mark.skipif(
    not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec"
)


def make_venv(at: Path) -> Path:
    (at / "bin").mkdir(parents=True)
    (at / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    return at.resolve()


def use(monkeypatch, root: Path, path: Path) -> None:
    """Make `root` the project and put the virtualenv's place at `path` inside it."""
    monkeypatch.setattr(config, "ROOT", root)
    monkeypatch.setattr(config, "jb_solver_venv", lambda: path)


def test_without_a_virtualenv_there_is_none(tmp_path, monkeypatch):
    use(monkeypatch, tmp_path, tmp_path)  # a directory, but no pyvenv.cfg
    assert runner._solver_venv([]) is None


def test_a_virtualenv_is_found(tmp_path, monkeypatch):
    venv = make_venv(tmp_path / "venv")
    use(monkeypatch, tmp_path, venv)
    assert runner._solver_venv([tmp_path / "dataset"]) == venv


@pytest.mark.parametrize("layout", ["contains", "inside", "is_home"])
def test_a_virtualenv_that_would_open_something_private_is_refused(tmp_path, monkeypatch, layout):
    if layout == "contains":
        venv = make_venv(tmp_path / "venv")
        private = venv / "dataset"
    elif layout == "inside":
        private = tmp_path / "dataset"
        venv = make_venv(private / "venv")
    else:
        venv = make_venv(tmp_path / "home")
        monkeypatch.setattr(sandbox, "private_roots", lambda: [venv])
        private = tmp_path / "dataset"
    use(monkeypatch, tmp_path, venv)
    with pytest.raises(ValueError, match="virtualenv"):
        runner._solver_venv([private])


def test_the_place_cannot_be_redirected(monkeypatch, tmp_path):
    monkeypatch.undo()  # the real location, not the suite's stand-in
    monkeypatch.setenv("HARNESS2_JB_SOLVER_VENV", str(tmp_path))
    assert config.jb_solver_venv() == config.DEPENDENCIES / "jb-solver-venv"


@pytest.mark.parametrize("linked", ["itself", "parent"])
def test_a_linked_virtualenv_is_refused(tmp_path, monkeypatch, linked):
    make_venv(tmp_path / "elsewhere" / "venv")
    project = tmp_path / "project"
    project.mkdir()
    if linked == "itself":
        (project / "dependencies").mkdir()
        (project / "dependencies" / "venv").symlink_to(tmp_path / "elsewhere" / "venv")
    else:
        (project / "dependencies").symlink_to(tmp_path / "elsewhere")
    use(monkeypatch, project, project / "dependencies" / "venv")
    with pytest.raises(ValueError, match="symbolic link"):
        runner._solver_venv([])


def test_a_project_reached_through_a_link_is_fine(tmp_path, monkeypatch):
    venv = make_venv(tmp_path / "project" / "dependencies" / "venv")
    (tmp_path / "alias").symlink_to(tmp_path / "project")
    use(monkeypatch, tmp_path / "alias", tmp_path / "alias" / "dependencies" / "venv")
    assert runner._solver_venv([]) == venv


@pytest.mark.parametrize("layout", ["contains", "inside"])
def test_overlap_is_seen_through_another_spelling(tmp_path, monkeypatch, layout):
    if layout == "contains":
        venv = make_venv(tmp_path / "venv")
        (venv / "dataset").mkdir()
        private = tmp_path / "VENV" / "Dataset"
    else:
        venv = make_venv(tmp_path / "dataset" / "venv")
        private = tmp_path / "DATASET"
    if not private.exists():
        pytest.skip("this filesystem tells the two spellings apart")
    use(monkeypatch, tmp_path, venv)
    with pytest.raises(ValueError, match="virtualenv"):
        runner._solver_venv([private])


@needs_sandbox
def test_solver_reads_but_cannot_change_the_readable_directory(tmp_path):
    hidden = tmp_path / "hidden"
    venv = make_venv(hidden / "venv")
    (venv / "lib.txt").write_text("library", encoding="utf-8")
    (hidden / "secret.txt").write_text("secret", encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    script = (
        f"cat {shlex.quote(str(venv / 'lib.txt'))}; "
        f"cat {shlex.quote(str(hidden / 'secret.txt'))}; "
        f"echo x > {shlex.quote(str(venv / 'new.txt'))}"
    )
    argv, env = sandbox.wrap_solver(
        ["/bin/sh", "-c", script], work, private=[hidden], readable=[venv]
    )
    done = subprocess.run(argv, env=env, cwd=work, capture_output=True, text=True, timeout=30)
    assert done.stdout == "library"
    assert not (venv / "new.txt").exists()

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

"""JobBench discovery uses upstream's <profession>/<taskN> layout."""

from __future__ import annotations

from pathlib import Path

from harness2 import config
from harness2.benchmarks import tasks


def _make(root: Path, rel: str, *, folder: bool = True) -> None:
    d = root / rel
    d.mkdir(parents=True, exist_ok=True)
    if folder:
        (d / "task_folder").mkdir(exist_ok=True)


def test_discover_jb_lists_profession_task_ids(tmp_path, monkeypatch):
    root = tmp_path / "job-bench-eval"
    _make(root, "dataset/main/civil_engineers/task1")
    _make(root, "dataset/main/civil_engineers/task2")
    _make(root, "dataset/main/biostatisticians/task1")
    _make(root, "dataset/main/biostatisticians/task9", folder=False)  # no task_folder: skipped
    _make(root, "dataset/main/biostatisticians/notes", folder=False)  # not a task dir
    monkeypatch.setattr(config, "jb_repo", lambda: root)
    found = tasks.discover("jb")
    assert found == {
        "biostatisticians/task1": "biostatisticians",
        "civil_engineers/task1": "civil_engineers",
        "civil_engineers/task2": "civil_engineers",
    }

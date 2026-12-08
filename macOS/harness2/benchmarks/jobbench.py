# Copyright 2026 Google LLC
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

"""JobBench adapter: tasks, splits, prompts, launcher bodies, deliverables and scores.

Rollouts are addressed by LABEL, not by run directory: the run store is dataset-addressed
and shared by every setting, so the run_id becomes the label.

macOS simplified port (BENCH-B): upstream-only. Needs the upstream `dataset/` tree, which
is not in this repo, and is not run by `harness2` on macOS. The supported benchmark path is
`demo.DemoAdapter`. Kept importable so the upstream code stays readable.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .. import config
from ..substrate.base import Install, Launcher, RunRequest
from .tasks import discover_jb



class JobBenchAdapter:
    """Adapter for JobBench benchmark tasks."""

    # BenchSpec is not constructed here: the upstream `label=`/`repo=` form no longer matches
    # core.spec.BenchSpec. The macOS spec is decided in BENCH-B (§3.1.1).

    def __init__(self, dataset_root: Path | None = None) -> None:
        self._dataset_root = dataset_root or (config.jb_repo() / "dataset" / "main")

    def tasks(self, split: str = "all") -> list[str]:
        """Task ids as "<profession>/<taskN>" (upstream format), from the dataset on disk."""
        return list(discover_jb(self._dataset_root))

    def domain_of(self, task_id: str) -> str:
        """The profession directory is the domain."""
        return task_id.split("/", 1)[0]

    def task_prompt(self, task_id: str) -> str:
        """The upstream prompt is the task folder's TASK_INSTRUCTIONS.txt."""
        path = self._task_folder(task_id) / "TASK_INSTRUCTIONS.txt"
        return path.read_text(encoding="utf-8")

    def task_files(self, task_id: str) -> Path:
        """The task's input directory (copied into each rollout workspace)."""
        return self._task_folder(task_id)

    def _task_folder(self, task_id: str) -> Path:
        prof, _, task = task_id.partition("/")
        if not prof or not task or "/" in task or ".." in (prof, task):
            raise ValueError(f"not a JobBench task id: {task_id!r}")
        folder = self._dataset_root / prof / task / "task_folder"
        if not folder.is_dir():
            raise FileNotFoundError(f"no task_folder for {task_id!r} under {self._dataset_root}")
        return folder

    def create_launcher(self, install: Install) -> Launcher:
        """Create a launcher for JobBench."""
        return _JobBenchLauncher(install, self._dataset_root)

    def compute_score(
        self, task_id: str, result: Mapping[str, Any]
    ) -> float:
        """Compute a score for a task result."""
        # Default scoring: based on completion status
        status = result.get("status", "unknown")
        if status == "success":
            return 1.0
        elif status == "timeout":
            return 0.5
        return 0.0


class _JobBenchLauncher:
    _MODULE = "harness2.benchmarks.jb_opencode_runner"

    """Internal launcher for JobBench rollouts."""

    def __init__(self, install: Install, dataset_root: Path) -> None:
        self._install = install
        self._dataset_root = dataset_root

    def __call__(self, request: RunRequest, install: Install) -> list[Path]:
        """Launcher entry point. Not implemented yet: the runner module has no entry point and
        `run_task.py` is not in this repository. Fail loudly instead of reporting success."""
        raise RuntimeError(
            f"{self.__class__.__name__}: solver runner is not implemented "
            f"({self._MODULE} has no entry point; task {request.task_ref!r} not run)"
        )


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

"""WorkBuddy-Bench adapter: one (subset, substrate) cell per `WbAdapter` instance.

Execution is a Harbor batch, not a single run: one label is one rollout-store namespace
and one batch is one generated job YAML with n_attempts=k. Everything a model sees of a
deliverable comes through wb_render.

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
import tempfile
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .. import config
from ..substrate.base import Install, Launcher, RunRequest


class WorkBuddyAdapter:
    """Adapter for WorkBench (WB) benchmark tasks."""

    # BenchSpec is not constructed here: the upstream `label=`/`repo=` form no longer matches
    # core.spec.BenchSpec. The macOS spec is decided in BENCH-B (§3.1.1).

    def __init__(self, dataset_root: Path | None = None) -> None:
        self._dataset_root = dataset_root or (config.wb_repo() / "dataset" / "main")

    def get_task(self, task_id: str, *, subset: str | None = None) -> dict[str, Any] | None:
        """Load a task by ID."""
        if subset:
            task_file = self._dataset_root / subset / f"{task_id}.json"
        else:
            task_file = self._dataset_root / f"{task_id}.json"
        if task_file.is_file():
            with task_file.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        return None

    def list_tasks(self, subset: str | None = None) -> dict[str, str]:
        """List all tasks (only actual files), optionally filtered by subset."""
        tasks: dict[str, str] = {}
        if subset:
            subset_dir = self._dataset_root / subset
            if subset_dir.is_dir():
                for p in sorted(subset_dir.glob("*.json")):
                    if p.is_file():
                        tasks[p.stem] = "wb"
        else:
            for p in sorted(self._dataset_root.glob("*.json")):
                if p.is_file():
                    tasks[p.stem] = "wb"
        return tasks

    def create_launcher(self, install: Install) -> Launcher:
        """Create a launcher for WorkBench."""
        return _WorkBuddyLauncher(install, self._dataset_root)

    def compute_score(
        self, task_id: str, result: Mapping[str, Any]
    ) -> float:
        """Compute a score for a task result."""
        status = result.get("status", "unknown")
        if status == "success":
            return 1.0
        elif status == "timeout":
            return 0.5
        return 0.0


class _WorkBuddyLauncher:
    _MODULE = "harness2.benchmarks.jb_opencode_runner"

    """Internal launcher for WorkBench rollouts."""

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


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

"""LAB (harvey-labs) adapter: one class for both substrate cells.

Upstream tools run in subprocesses under `config.LAB_PYTHON`.
`_task_json` strips grading criteria before exposing task data to the improver.

macOS simplified port (BENCH-B): upstream-only. Needs the upstream `dataset/` tree, which
is not in this repo, and is not run by `harness2` on macOS. The supported benchmark path is
`demo.DemoAdapter`. Kept importable so the upstream code stays readable.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
import threading
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any, Mapping

from ..core import sandbox
from ..substrate.base import Install, Launcher, RunRequest


class LabAdapter:
    """Adapter for LAB (harvey-labs) benchmark tasks."""

    # BenchSpec is not constructed here: the upstream `label=`/`repo=` form no longer matches
    # core.spec.BenchSpec. The macOS spec is decided in BENCH-B (§3.1.1).

    def __init__(self, dataset_root: Path | None = None) -> None:
        self._dataset_root = dataset_root or (
            Path(__file__).resolve().parents[2] / "dataset" / "main"
        )

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Load a task by ID."""
        task_file = self._dataset_root / f"{task_id}.json"
        if task_file.is_file():
            with task_file.open("r", encoding="utf-8") as fh:
                return self._task_json(json.load(fh))
        return None

    def list_tasks(self, subset: str | None = None) -> dict[str, str]:
        """List all tasks, optionally filtered by subset."""
        tasks: dict[str, str] = {}
        if subset:
            subset_dir = self._dataset_root / subset
            if subset_dir.is_dir():
                for p in sorted(subset_dir.glob("*.json")):
                    tasks[p.stem] = "lab"
        else:
            for p in sorted(self._dataset_root.glob("*.json")):
                tasks[p.stem] = "lab"
        return tasks

    def create_launcher(self, install: Install) -> Launcher:
        """Create a launcher for LAB."""
        return _LabLauncher(install, self._dataset_root)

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

    def _task_json(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Strip grading criteria before exposing to improver."""
        return {k: v for k, v in raw.items() if k != "grading_criteria"}


class _LabLauncher:
    """Internal launcher for LAB rollouts."""

    def __init__(self, install: Install, dataset_root: Path) -> None:
        self._install = install
        self._dataset_root = dataset_root

    def launch(self, request: RunRequest) -> Mapping[str, Any]:
        """Execute a LAB rollout."""
        task_file = self._dataset_root / f"{request.task_id}.json"
        if not task_file.is_file():
            return {"status": "error", "error": f"Task not found: {request.task_id}"}

        with task_file.open("r", encoding="utf-8") as fh:
            task_data = json.load(fh)

        # Stage workspace
        ws_dir = request.install.staging_dir / request.task_id
        ws_dir.mkdir(parents=True, exist_ok=True)

        # Copy task data
        shutil.copy2(task_file, ws_dir / "task.json")

        # Run the solver
        start_time = datetime.now()
        try:
            argv, env = sandbox.wrap_solver(
                [sys.executable, "-m", "harness2.benchmarks.lab",
                 request.task_id, request.model],
                ws_dir,
            )
            result = subprocess.run(
                argv,
                env=env,
                cwd=ws_dir,
                capture_output=True,
                text=True,
                timeout=request.timeout_seconds,
            )
            duration = (datetime.now() - start_time).total_seconds()

            return {
                "status": "success" if result.returncode == 0 else "failure",
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "duration_seconds": duration,
                "timestamp": datetime.now().isoformat(),
            }

        except subprocess.TimeoutExpired:
            duration = (datetime.now() - start_time).total_seconds()
            return {
                "status": "timeout",
                "duration_seconds": duration,
                "timestamp": datetime.now().isoformat(),
            }

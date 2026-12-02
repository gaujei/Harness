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

"""JobBench OpenCode launcher: stage a task workspace, run OpenCode in it, keep the artifacts."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

JOBBENCH = Path(__file__).resolve().parents[1]
TEMP_BASE = Path("/tmp/hevo_ws")
TRAJ_DIR_NAME = "model_traj"


@dataclass
class RunResult:
    """Result of a single JobBench rollout."""

    label: str
    status: str  # "success", "failure", "timeout"
    score: float | None
    duration_seconds: float
    artifacts_dir: Path


def run_task(
    task_id: str,
    model: str,
    workspace_base: Path | None = None,
) -> RunResult:
    """Run a single JobBench task.

    *task_id*: task identifier.
    *model*: model name for the solver.
    *workspace_base*: base directory for workspaces (default: /tmp/hevo_ws).
    """
    if workspace_base is None:
        workspace_base = TEMP_BASE

    ws_dir = workspace_base / task_id
    ws_dir.mkdir(parents=True, exist_ok=True)

    # Stage task files
    dataset_dir = JOBBENCH / "dataset" / "main"
    task_file = dataset_dir / f"{task_id}.json"

    if not task_file.is_file():
        return RunResult(
            label=task_id,
            status="failure",
            score=None,
            duration_seconds=0.0,
            artifacts_dir=ws_dir,
        )

    # Copy task data to workspace
    shutil.copy2(task_file, ws_dir / "task.json")

    # Run the solver
    start_time = datetime.now()
    try:
        result = subprocess.run(
            [sys.executable, str(JOBBENCH / "run_task.py"), task_id, model],
            cwd=ws_dir,
            capture_output=True,
            text=True,
            timeout=300,
        )
        duration = (datetime.now() - start_time).total_seconds()

        if result.returncode == 0:
            return RunResult(
                label=task_id,
                status="success",
                score=None,  # Score computed separately
                duration_seconds=duration,
                artifacts_dir=ws_dir,
            )
        else:
            return RunResult(
                label=task_id,
                status="failure",
                score=None,
                duration_seconds=duration,
                artifacts_dir=ws_dir,
            )

    except subprocess.TimeoutExpired:
        duration = (datetime.now() - start_time).total_seconds()
        return RunResult(
            label=task_id,
            status="timeout",
            score=None,
            duration_seconds=duration,
            artifacts_dir=ws_dir,
        )


def save_trajectory(
    task_id: str,
    result: RunResult,
    traj_dir: Path | None = None,
) -> Path:
    """Save trajectory artifacts to *traj_dir*."""
    if traj_dir is None:
        traj_dir = JOBBENCH / TRAJ_DIR_NAME

    traj_path = traj_dir / task_id
    traj_path.mkdir(parents=True, exist_ok=True)

    # Copy artifacts
    if result.artifacts_dir.is_dir():
        for item in result.artifacts_dir.iterdir():
            shutil.copy2(item, traj_path / item.name)

    # Save metadata
    meta = {
        "label": result.label,
        "status": result.status,
        "score": result.score,
        "duration_seconds": result.duration_seconds,
        "timestamp": datetime.now().isoformat(),
    }
    (traj_path / "metadata.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )

    return traj_path

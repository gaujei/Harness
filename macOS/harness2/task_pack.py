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

"""External task packs: a caller-supplied task list scored by deterministic check scripts.

A pack is a directory the caller owns:

    <pack>/
      manifest.json        {"schema": "task-pack/1", "name": ..., "tasks": [...]}
                           each task: {"id", "domain", "prompt"}
      base/                the base harness (the starting point the improver edits)
      tasks/<task_id>/     the task's input files
      check/<task_id>.py   the deterministic judge for that task

The judge is `python check/<task_id>.py <deliverable_dir> <inputs_dir>`. It must print one JSON
object as its last stdout line: {"n_passed": int, "n_criteria": int, "all_pass": bool}.

This module loads and validates a pack and runs its judge. It does not run a model and does not
yet drive a sweep; the proposer for packs is a separate, undecided piece.

Security: judge scripts and prompts come from the caller and are untrusted. `run_check` runs a
judge with a scrubbed environment, a private working directory and a timeout. That is NOT a
sandbox: it does not stop filesystem or network access by the script. Do not point a pack at
untrusted code until a real sandbox is in place.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import config

SCHEMA = "task-pack/1"
TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
CHECK_TIMEOUT_S = 30


class PackError(ValueError):
    """The pack is malformed or a judge did not produce a valid result."""


@dataclass(frozen=True)
class TaskSpec:
    id: str
    domain: str
    prompt: str


@dataclass(frozen=True)
class Pack:
    root: Path
    name: str
    tasks: tuple[TaskSpec, ...]

    @property
    def base_dir(self) -> Path:
        return self.root / "base"

    def inputs_dir(self, task_id: str) -> Path:
        return self.root / "tasks" / task_id

    def check_script(self, task_id: str) -> Path:
        return self.root / "check" / f"{task_id}.py"

    def task(self, task_id: str) -> TaskSpec:
        for t in self.tasks:
            if t.id == task_id:
                return t
        raise PackError(f"unknown task {task_id!r}")


def _require_str(obj: dict, key: str, where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise PackError(f"{where}: {key!r} must be a non-empty string")
    return value


def load_pack(root: Path) -> Pack:
    """Load and validate a pack. Raises PackError on anything malformed."""
    root = Path(root).expanduser().resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise PackError(f"no manifest.json under {root}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PackError(f"manifest.json is not valid JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise PackError("manifest.json must be a JSON object")
    if manifest.get("schema") != SCHEMA:
        raise PackError(f"manifest schema must be {SCHEMA!r}, got {manifest.get('schema')!r}")
    name = _require_str(manifest, "name", "manifest")
    raw_tasks = manifest.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise PackError("manifest 'tasks' must be a non-empty list")
    if not (root / "base").is_dir():
        raise PackError("pack has no base/ directory")

    tasks: list[TaskSpec] = []
    seen: set[str] = set()
    for i, raw in enumerate(raw_tasks):
        where = f"tasks[{i}]"
        if not isinstance(raw, dict):
            raise PackError(f"{where} must be an object")
        task_id = _require_str(raw, "id", where)
        if not TASK_ID_RE.match(task_id):
            raise PackError(f"{where}: id {task_id!r} must match {TASK_ID_RE.pattern}")
        if task_id in seen:
            raise PackError(f"duplicate task id {task_id!r}")
        seen.add(task_id)
        domain = _require_str(raw, "domain", where)
        prompt = _require_str(raw, "prompt", where)
        if not (root / "tasks" / task_id).is_dir():
            raise PackError(f"{where}: missing inputs directory tasks/{task_id}/")
        if not (root / "check" / f"{task_id}.py").is_file():
            raise PackError(f"{where}: missing judge check/{task_id}.py")
        tasks.append(TaskSpec(id=task_id, domain=domain, prompt=prompt))
    return Pack(root=root, name=name, tasks=tuple(tasks))


def _parse_result(stdout: str) -> dict:
    lines = [line for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise PackError("judge printed nothing")
    try:
        result = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise PackError(f"judge's last line is not JSON: {exc}") from exc
    if not isinstance(result, dict):
        raise PackError("judge result must be a JSON object")
    n_passed, n_criteria = result.get("n_passed"), result.get("n_criteria")
    if not (isinstance(n_passed, int) and isinstance(n_criteria, int)):
        raise PackError("judge result needs integer n_passed and n_criteria")
    if not (0 <= n_passed <= n_criteria and n_criteria >= 1):
        raise PackError(f"judge counts out of range: {n_passed}/{n_criteria}")
    all_pass = n_passed == n_criteria
    if result.get("all_pass") is not None and bool(result["all_pass"]) != all_pass:
        raise PackError("judge all_pass disagrees with its counts")
    return {"n_passed": n_passed, "n_criteria": n_criteria, "all_pass": all_pass,
            "metric": "criteria"}


def run_check(pack: Pack, task_id: str, deliverable_dir: Path) -> dict | None:
    """Run the task's deterministic judge. Returns None when there is no deliverable."""
    deliverable_dir = Path(deliverable_dir)
    if not deliverable_dir.is_dir():
        return None
    script = pack.check_script(task_id).resolve()
    with tempfile.TemporaryDirectory(prefix="harness2-judge-") as cwd:
        try:
            from .platform.pyexec import python_executable

            proc = subprocess.run(
                [
                    python_executable(),
                    "-I",
                    str(script),
                    str(deliverable_dir.resolve()),
                    str(pack.inputs_dir(task_id).resolve()),
                ],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=CHECK_TIMEOUT_S,
                env=config.scrub_env(),
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise PackError(f"judge for {task_id!r} timed out after {CHECK_TIMEOUT_S}s") from exc
    if proc.returncode != 0:
        raise PackError(f"judge for {task_id!r} exited {proc.returncode}: {proc.stderr[-300:]}")
    return _parse_result(proc.stdout)

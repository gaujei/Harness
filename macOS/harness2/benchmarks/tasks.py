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

"""Task discovery and optional user-created partitions; no bundled task lists."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from .. import config


def select(tasks: dict[str, str], split: str, path: Path | None, *, benchmark: str) -> list[str]:
    """Select a validated, user-supplied partition of the available task IDs."""
    if split not in ("all", "train", "test"):
        raise ValueError(f"unknown split {split!r}")
    if path is None:
        if split != "all":
            raise ValueError("--split train/test requires --split-file")
        return sorted(tasks)
    return load_splits(tasks, path, benchmark=benchmark)[split]


def load_splits(tasks: dict[str, str], path: Path, *, benchmark: str) -> dict[str, list[str]]:
    """Read and validate one snapshot of the partition for all split requests."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("benchmark") != benchmark:
        raise ValueError(f"{path}: expected a split for {benchmark}")
    halves = {}
    for name in ("train", "test"):
        ids = data.get(name)
        if not isinstance(ids, list) or any(not isinstance(t, str) for t in ids):
            raise ValueError(f"{path}: {name} must be a list of task IDs")
        if len(set(ids)) != len(ids):
            raise ValueError(f"{path}: duplicate task IDs in {name}")
        halves[name] = set(ids)
    if halves["train"] & halves["test"]:
        raise ValueError(f"{path}: train and test overlap")
    unknown = (halves["train"] | halves["test"]) - tasks.keys()
    if unknown:
        raise ValueError(f"{path}: unknown task IDs: {sorted(unknown)[:5]}")
    return {"all": sorted(halves["train"] | halves["test"]),
            "train": sorted(halves["train"]), "test": sorted(halves["test"])}


def discover_jb(root: Path) -> dict[str, str]:
    """JobBench tasks under `root`: upstream's <profession>/<taskN> layout, keyed by that id.

    A task is a <taskN> directory that contains a task_folder; the domain is the profession.
    """
    return {
        f"{prof.name}/{task.name}": prof.name
        for prof in sorted(root.iterdir())
        if prof.is_dir()
        for task in sorted(prof.iterdir())
        if task.is_dir() and task.name.startswith("task") and (task / "task_folder").is_dir()
    }


def discover(bench: str, subset: str | None = None) -> dict[str, str]:
    """Return sorted task IDs mapped to their dataset-provided domain."""
    if bench == "jb":
        tasks = discover_jb(config.jb_repo() / "dataset" / "main")
    elif bench == "lab":
        root = config.lab_repo() / "dataset" / "main"
        if subset:
            root = root / subset
        tasks = {
            p.stem: "lab"
            for p in sorted(root.glob("*.json"))
            if p.is_file()
        }
    elif bench == "wb":
        root = config.wb_repo() / "dataset" / "main"
        if subset:
            root = root / subset
        tasks = {
            p.stem: "wb"
            for p in sorted(root.glob("*.json"))
            if p.is_file()
        }
    else:
        tasks = {}

    if subset and bench == "jb":
        tasks = {k: v for k, v in tasks.items() if k.startswith(subset)}

    return dict(sorted(tasks.items()))

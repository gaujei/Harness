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

"""Judge the SELECTED run of each finished task in one namespace, and cache the rows.

macOS adaptation notes (CLI-B, simplified port per BENCH-B):
    - Supported: `--bench demo` and `--bench jb`. Reads `runs/<ns>/<task>/summary.json` written
      by `run_sweep`, judges each selected run with the adapter's `score` (for jb, the official
      JobBench judge: see README, HARNESS2_JUDGE_MODEL), and caches the rows in
      `runs/<ns>/judged.json` (merged per mode, so a later `--mode` run keeps the others).
    - `--bases` judges the reference executions instead and writes `base_judged.json`.
    - `--bench wb|lab` are upstream-only and exit with status 2.
    - Exit status 1 when any judged row carries an error.
    - Exit status 3 when no sweep namespace exists under the output root.

    python3 -m harness2.cli.judge --bench demo --k 2 --modes parallel,sequential
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..core import judge as judge_core
from ..core.schedule import ns
from . import _common as C

JUDGED = "judged.json"
BASE_JUDGED = "base_judged.json"


def namespace_dir(root: Path, k: int, seed: int | None, bench: str = "demo") -> Path:
    """`run_sweep` keeps every summary under the agg namespace of its (bench, k, seed)."""
    return Path(root) / "runs" / ns(bench, "oc", "agg", k, seed=seed)


def _row(s: judge_core.Scored) -> dict:
    return s.__dict__ | {"frac": s.frac, "graded": s.graded}


def _read_rows(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("JSON root must be a list")
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"Item at index {idx} is not a dictionary")
    return data


def _write_merged(path: Path, rows: list[dict], modes: tuple[str, ...]) -> None:
    """Keep rows of modes not being judged now; replace the rest."""
    kept: list[dict] = []
    if path.is_file():
        previous = _read_rows(path)
        kept = [r for r in previous if r.get("mode") not in modes]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kept + rows, indent=2, default=str) + "\n", encoding="utf-8")


def _load_summaries(adapter, ns_dir: Path) -> tuple[list[tuple[str, dict]], list[str]]:
    found, missing = [], []
    for task_id in adapter.tasks():
        path = ns_dir / task_id.replace("/", "__") / "summary.json"
        if not path.is_file():
            missing.append(task_id)
            continue
        found.append((task_id, json.loads(path.read_text(encoding="utf-8"))))
    return found, missing


def judge_selected(
    adapter, ns_dir: Path, modes: tuple[str, ...]
) -> tuple[list[judge_core.Scored], list[str]]:
    selections = []
    found, missing = _load_summaries(adapter, ns_dir)
    for _task_id, summary in found:
        for mode, sel in (summary.get("selections") or {}).items():
            if mode in modes and isinstance(sel, dict):
                selections.append(sel)
    rows = judge_core.judge_selections(adapter, selections)
    return rows, missing


def judge_bases(
    adapter, ns_dir: Path
) -> tuple[list[judge_core.Scored], list[str]]:
    rows: list[judge_core.Scored] = []
    found, missing = _load_summaries(adapter, ns_dir)
    for task_id, summary in found:
        for base in summary.get("base") or []:
            rows.append(
                judge_core.judge_one(
                    adapter,
                    task_id,
                    "base",
                    int(summary.get("k") or 0),
                    base["label"],
                    base.get("run_id", ""),
                    Path(base["run_dir"]),
                    chosen_is_base=True,
                )
            )
    return rows, missing


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="harness2.cli.judge", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    C.add_dataset_arg(p)
    C.add_run_identity_args(p.add_argument_group("run identity (names the sweep)"))
    p.add_argument(
        "--bases",
        action="store_true",
        help="score this namespace's reference executions into base_judged.json "
        "instead of the selected runs",
    )
    p.add_argument(
        "--output", type=Path, default=Path("runs/sweep"), help="the sweep root run_sweep wrote"
    )
    args = p.parse_args(argv)

    refusal = C.not_supported(args.bench)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    cell_error = C.cell_error(args.bench, args.substrate, args.subset)
    if cell_error:
        print(cell_error, file=sys.stderr)
        return 2
    try:
        modes = C.parse_modes(args.modes)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.k < 1:
        print("--k must be positive", file=sys.stderr)
        return 2

    root = args.output.expanduser().resolve()
    ns_dir = namespace_dir(root, args.k, args.seed, args.bench)
    if not ns_dir.is_dir():
        print(f"no sweep found at {ns_dir}; run harness2.cli.run_sweep first", file=sys.stderr)
        return 3

    try:
        adapter = C.build_adapter(args.bench, root, args.dataset)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    try:
        if args.bases:
            rows, missing = judge_bases(adapter, ns_dir)
            out = ns_dir / BASE_JUDGED
            _write_merged(out, [_row(r) for r in rows], ("base",))
        else:
            rows, missing = judge_selected(adapter, ns_dir, modes)
            out = ns_dir / JUDGED
            _write_merged(out, [_row(r) for r in rows], modes)

    except (OSError, ValueError, RecursionError) as exc:
        print(f"cannot read or write judge data: {exc}", file=sys.stderr)
        return 2

    errors = [r for r in rows if r.error]
    graded = sum(1 for r in rows if r.graded)
    print(
        f"Judged {len(rows)} rows ({graded} graded, {len(errors)} errors); "
        f"{len(missing)} task(s) without a summary. {out}"
    )
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

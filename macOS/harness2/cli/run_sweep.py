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

"""Run one adaptation sweep: every task of a split, domains parallel, tasks in stream order.

macOS adaptation notes (CLI-A, simplified port per BENCH-B):
    - Supported: `--bench demo` and `--bench jb`. Runs `core.schedule.run_sweep` over the
      bench's adapter. The demo uses the scripted `DemoProposer`, so no model service is needed.
    - `--bench jb` runs the OpenCode solver in its sandbox and the proposer on the local model,
      so a run that is not a `--dry-run` also needs `--allow-real-run`: say, by passing it, that
      the machine is set up for it (network blocked, the boss agreed). Rollouts that die are
      recorded and the sweep goes on.
    - `--bench wb|lab` support read-only previews with `--dry-run --dataset PATH`.
      Actual execution remains unavailable on macOS.
    - `--split-file` selects a user-supplied partition.
    - Writes `<output>/sweep.json` and prints a one-line summary. Exit status 1 when any domain
      or task failed.

    harness2 run --bench demo --k 2 --output runs/sweep
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from ..core.schedule import run_sweep, task_stream
from . import _common as C
from .coverage_format import format_coverage


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="harness2.cli.run_sweep", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    C.add_dataset_arg(p)
    C.add_run_identity_args(p.add_argument_group("run identity (enters the namespace)"))
    g = p.add_argument_group("run control")
    g.add_argument("--split", choices=("all", "train", "test"), default="all")
    g.add_argument("--split-file", type=Path, help="JSON partition of task IDs")
    g.add_argument("--workers", type=int, default=1, help="domains to run concurrently")
    g.add_argument(
        "--only-domains", default="", help="comma list restricting the sweep to these domains"
    )
    g.add_argument(
        "--max-tasks",
        type=int,
        default=None,
        help="per-domain cap on the stream (the first N tasks of every domain); "
        "drop it for the full run",
    )
    g.add_argument(
        "--dry-run",
        action="store_true",
        help="print the stream order and the split's domains, then exit — no rollouts, "
        "nothing written",
    )
    g.add_argument(
        "--allow-real-run",
        action="store_true",
        help="jb only: confirm this machine is ready for real solver runs",
    )
    g.add_argument(
        "--output", type=Path, default=Path("runs/sweep"), help="directory for sweep.json"
    )
    return p


def _csv(raw: str) -> tuple[str, ...]:
    return tuple(s.strip() for s in raw.split(",") if s.strip())


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    refusal = C.not_supported(args.bench)
    json_preview = args.dry_run and args.bench in ("wb", "lab")
    if refusal and not json_preview:
        return C.usage_error(refusal)
    if json_preview and (args.dataset is None or args.substrate != "oc"):
        return C.usage_error("wb/lab preview requires --dataset and --substrate oc")
    cell_error = C.cell_error(args.bench, args.substrate, args.subset)
    if cell_error:
        return C.usage_error(cell_error)
    try:
        modes = C.parse_modes(args.modes)
    except ValueError as exc:
        return C.usage_error(exc)
    if args.split != "all" and args.split_file is None:
        return C.usage_error("--split train/test requires --split-file")
    if args.k < 1:
        return C.usage_error("--k must be positive")
    if args.workers < 1:
        return C.usage_error("--workers must be positive")
    if args.max_tasks is not None and args.max_tasks < 1:
        return C.usage_error("--max-tasks must be positive")

    only_domains = _csv(args.only_domains)

    if args.dry_run:
        # DemoAdapter writes its fixtures on construction, so the preview uses a scratch root.
        with tempfile.TemporaryDirectory(prefix="harness2-sweep-dry-") as scratch:
            try:
                if json_preview:
                    from ..platform.json_preview import JsonPreview

                    preview = JsonPreview(args.dataset, args.bench, args.subset, args.split_file)
                else:
                    preview = C.build_adapter(args.bench, Path(scratch), args.dataset)
                    if args.split_file is not None:
                        preview = C.with_split(preview, args.bench, args.split_file)
                try:
                    stream = task_stream(
                        preview,
                        split=args.split,
                        seed=args.seed,
                        only_domains=only_domains,
                        max_tasks=args.max_tasks,
                    )
                except ValueError as exc:
                    return C.usage_error(exc)
            except (OSError, ValueError) as exc:
                print(str(exc), file=sys.stderr)
                return 3
        for domain, tasks in stream.items():
            print(f"{domain}: {', '.join(tasks)}")
        print(f"dry run: {sum(len(t) for t in stream.values())} tasks; nothing written")
        return 0

    if args.bench == "jb" and not args.allow_real_run:
        return C.usage_error(
            "--bench jb starts real solver runs on the local model; check the machine "
            "(network blocked, consent given), then add --allow-real-run. "
            "--dry-run shows the plan without running anything."
        )
    root = args.output.expanduser().resolve()
    try:
        adapter = C.build_adapter(args.bench, root, args.dataset)
        if args.split_file is not None:
            adapter = C.with_split(adapter, args.bench, args.split_file)
        try:
            task_stream(
                adapter,
                split=args.split,
                seed=args.seed,
                only_domains=only_domains,
                max_tasks=args.max_tasks,
            )
        except ValueError as exc:
            return C.usage_error(exc)
        prop = C.build_proposer(args.bench, adapter, root)
    except OSError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except ValueError as exc:  # e.g. no proposer model configured
        print(str(exc), file=sys.stderr)
        return 2
    result = run_sweep(
        args.k,
        adapter=adapter,
        prop=prop,
        runs_root=adapter.spec.runs_root,
        library_root=root / "library" / f"k{args.k}",
        split=args.split,
        modes=modes,
        seed=args.seed,
        domain_parallel=args.workers,
        only_domains=only_domains,
        max_tasks=args.max_tasks,
    )
    result["execution_count"] = getattr(adapter, "execution_count", None)
    report = root / "sweep.json"
    report.write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")

    done = sum(d.get("done", 0) for d in result["domains"])
    failed = sum(d.get("failed", 0) for d in result["domains"])
    errors = sum(1 for d in result["domains"] if "error" in d)
    print(
        f"Local sweep: {done} tasks completed; {failed} failed; {errors} domain errors. "
        f"{report}"
    )
    coverage = format_coverage(result)
    if coverage:
        print(coverage)
    return int(failed > 0 or errors > 0)


if __name__ == "__main__":
    sys.exit(main())

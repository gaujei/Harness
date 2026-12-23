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

"""Check the local dependencies the macOS port needs: Python, OpenCode, sandbox-exec, LM Studio.

macOS adaptation notes (CLI-C):
    - `--bench demo` runs the dependency checks and exits 0 only when every required check
      passes. A configured model (`--model` or HARNESS2_IMPROVER_MODEL) must also be served.
    - `--bench jb` checks an existing JobBench dataset.
    - `--bench lab|wb --dataset PATH` checks top-level JSON files only, without running tasks.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..platform import deps

SUPPORTED_BENCH = "demo"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--bench", choices=("demo", "jb", "lab", "wb"), required=True)
    p.add_argument("--subset", choices=("office", "web", "code"))
    p.add_argument("--dataset", type=Path, help="existing dataset directory (required for wb/lab JSON checks)")
    p.add_argument("--judge", action="store_true", help="also check JobBench judge prerequisites")
    p.add_argument("--substrate", choices=("oc", "cx"), default="oc")
    p.add_argument(
        "--model", default=None, help="model ID to verify (default: HARNESS2_IMPROVER_MODEL)"
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="print the checks as JSON facts (name, state ok/absent/failed, required, detail)",
    )
    args = p.parse_args(argv)

    if args.substrate == "cx":
        print('--substrate cx is not supported by local checks.', file=sys.stderr)
        return 2

    if args.judge and args.bench == "demo":
        print("--judge is only supported for jb.", file=sys.stderr)
        return 2

    if args.subset and args.bench not in ("wb", "lab"):
        print(f"--subset office/web/code is not supported for {args.bench}", file=sys.stderr)
        return 2

    if args.bench in ("wb", "lab"):
        if args.dataset is None or args.judge:
            print("wb/lab checks require --dataset and do not support --judge", file=sys.stderr)
            return 2
        from ..platform.task_json_checks import inspect_task_json

        dataset = args.dataset / args.subset if args.subset else args.dataset
        facts = inspect_task_json(dataset)
        checks = [deps.Check(f"{args.bench}-dataset",
                            facts["present"] and facts["task_count"] > 0
                            and facts["invalid_count"] == 0,
                            f'{facts["task_count"]} JSON files, {facts["invalid_count"]} invalid')]
        if args.json:
            print(json.dumps(deps.report_json(checks), ensure_ascii=False, indent=1, sort_keys=True))
            return deps.exit_code(checks)
        return deps.print_report(checks)
    if args.bench not in ("demo", "jb"):
        print(
            f"--bench {args.bench} is upstream-only on macOS (needs the upstream dataset/ tree); "
            f"use --bench {SUPPORTED_BENCH}.",
            file=sys.stderr,
        )
        return 2
    checks = deps.local_checks(model=args.model)
    if args.bench == "jb":
        from ..platform.jobbench_checks import jobbench_checks

        checks.extend(jobbench_checks(args.dataset, judge=args.judge))
    if args.json:
        print(json.dumps(deps.report_json(checks), ensure_ascii=False, indent=1, sort_keys=True))
        return deps.exit_code(checks)
    print("== local dependencies ==")
    return deps.print_report(checks)


if __name__ == "__main__":
    sys.exit(main())

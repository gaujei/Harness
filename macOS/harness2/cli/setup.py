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

"""Prepare a benchmark for local runs. On macOS this checks local dependencies; it installs nothing.

macOS adaptation notes (CLI-C):
    - `demo` needs no installation. The command runs the same dependency checks as
      `harness2 check --bench demo` and reports what is missing, with the fix for each.
    - `jb|lab|wb` installs are upstream-only (they need the upstream dataset/ tree and the
      upstream tool pins). They print a message and exit with status 2.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..platform import deps
from . import _common as C

SUPPORTED_BENCH = "demo"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("benchmark", choices=("demo", "jb", "lab", "wb"))
    p.add_argument("--dataset", type=Path, help="existing JobBench dataset directory")
    p.add_argument("--judge", action="store_true", help="also check JobBench judge prerequisites")
    p.add_argument(
        "--subset",
        choices=("office", "web", "code"),
        default=None,
        help="wb only: one subset to install; omitted installs office, web, and code",
    )
    p.add_argument("--substrate", choices=("oc", "cx"), default="oc")
    p.add_argument(
        "--model", default=None, help="model ID to verify (default: HARNESS2_IMPROVER_MODEL)"
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="accepted for compatibility; nothing is installed",
    )
    args = p.parse_args(argv)
    if args.subset and args.benchmark != "wb":
        p.error("--subset only applies to wb")

    if args.benchmark not in ("demo", "jb"):
        print(
            f"{args.benchmark} setup is upstream-only on macOS (needs the upstream dataset/ "
            f"tree and tool pins); use --bench {SUPPORTED_BENCH}.",
            file=sys.stderr,
        )
        return 2
    cell_error = C.cell_error(args.benchmark, args.substrate, args.subset)
    if cell_error:
        print(cell_error, file=sys.stderr)
        return 2
    if args.judge and args.benchmark == "demo":
        print("--judge is only supported for jb.", file=sys.stderr)
        return 2
    checks = deps.local_checks(model=args.model)
    if args.benchmark == "jb":
        from ..platform.jobbench_checks import jobbench_checks

        checks.extend(jobbench_checks(args.dataset, judge=args.judge))
    print("== local dependencies ==")
    return deps.print_report(checks)


if __name__ == "__main__":
    raise SystemExit(main())

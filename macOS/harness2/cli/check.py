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
    - `--bench jb|lab|wb` checks upstream benchmark installs, which are upstream-only on macOS
      (BENCH-B). They print a message and exit with status 2.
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
    p.add_argument("--dataset", type=Path, help="existing JobBench dataset directory")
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

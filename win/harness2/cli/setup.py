# Copyright 2026 Harness² Windows Adaptation Contributors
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

"""Prepare a benchmark for local runs. On Windows this checks dependencies; it installs nothing.

Windows adaptation notes (demo path ported from macOS CLI-C):
    - `demo` needs no installation. The command runs the Python version check that
      `harness2.cli.check --bench demo` runs and reports the result.
    - `jb|lab|wb` installs are upstream-only (they need the upstream dataset/ tree and the
      upstream tool pins). They print a message and exit with status 2.
    - Windows has no `platform.deps` module yet, so OpenCode and LM Studio are not checked here.

    python -m harness2.cli.setup demo
"""

from __future__ import annotations

import argparse
import sys

from . import check

SUPPORTED_BENCH = "demo"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("benchmark", choices=("demo", "jb", "lab", "wb"))
    p.add_argument(
        "--subset",
        choices=("office", "web", "code"),
        default=None,
        help="wb only: one subset to install; omitted installs office, web, and code",
    )
    p.add_argument("--substrate", choices=("oc", "cx"), default="oc")
    p.add_argument(
        "--model", default=None, help="accepted for compatibility; no model is checked on Windows"
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="accepted for compatibility; nothing is installed",
    )
    args = p.parse_args(argv)
    if args.subset and args.benchmark != "wb":
        p.error("--subset only applies to wb")

    if args.benchmark != SUPPORTED_BENCH:
        print(
            f"{args.benchmark} setup is upstream-only on Windows (needs the upstream dataset/ "
            f"tree and tool pins); use --bench {SUPPORTED_BENCH}.",
            file=sys.stderr,
        )
        return 2
    print("== local dependencies (demo needs nothing to install) ==")
    return 0 if check._python_check() else 1


if __name__ == "__main__":
    raise SystemExit(main())

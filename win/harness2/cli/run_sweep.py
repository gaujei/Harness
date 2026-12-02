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

"""Run one adaptation sweep: every task of a split, domains parallel, tasks in stream order.

Windows adaptation notes:
    - Stub module: full sweep integration requires benchmark modules and substrate
      adapters (jobbench, workbuddy, lab).
    - CLI argument parsing is preserved; actual sweep execution raises NotImplementedError.

    python3 -m harness2.cli.run_sweep --bench jb --substrate oc --k 2 --split all
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import _common as C


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="harness2.cli.run_sweep", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    C.add_run_identity_args(p.add_argument_group("run identity (enters the namespace)"))
    g = p.add_argument_group("run control")
    g.add_argument("--split", choices=("all", "train", "test"), default="all")
    g.add_argument("--split-file", type=Path, help="optional partition from scripts/split_tasks.py")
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
        help="print the stream order, the namespaces and the split's domains, then "
        "exit — no rollouts, no sessions, nothing written",
    )
    return p


def _csv(raw: str) -> tuple[str, ...]:
    return tuple(s.strip() for s in raw.split(",") if s.strip())


def main(argv: list[str] | None = None) -> int:
    """Parse, then print stub message (full sweep requires benchmark modules)."""
    args = _build_parser().parse_args(argv)
    print(
        "Stub: sweep execution not yet portable on Windows; full integration requires "
        "benchmark modules (jobbench, workbuddy, lab) and substrate adapters."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())

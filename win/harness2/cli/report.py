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

"""Render the score report for one cell from cached judged.json rows — read-only.

Windows adaptation notes:
    - Stub module: full report generation requires benchmark modules and
      substrate adapters (jobbench, workbuddy, lab).
    - CLI argument parsing is preserved; actual reporting raises NotImplementedError.

    python3 -m harness2.cli.report --bench jb --substrate oc --k 1,2
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import _common as C


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="harness2.cli.report", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    g = p.add_argument_group("run identity (names the sweeps)")
    g.add_argument("--k", default="1", help="comma list of scales to report, e.g. 1,2,3")
    g.add_argument(
        "--seed",
        type=int,
        default=None,
        help="stream-order seed of the sweep; omit for the seedless namespace",
    )
    C.add_modes_arg(g)
    args = p.parse_args(argv)
    print(
        "Stub: report generation not yet portable on Windows; full integration requires "
        "benchmark modules (jobbench, workbuddy, lab) and substrate adapters."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())

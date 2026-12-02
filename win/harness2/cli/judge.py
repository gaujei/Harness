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

"""Judge the SELECTED run of each finished task in one namespace, and cache the rows.

Windows adaptation notes:
    - Stub module: full judging requires benchmark modules and substrate adapters.
    - CLI argument parsing is preserved; actual judging raises NotImplementedError.

    python3 -m harness2.cli.judge --bench jb --substrate oc --k 2 --modes parallel
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import _common as C


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="harness2.cli.judge", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    C.add_run_identity_args(p.add_argument_group("run identity (names the sweep)"))
    p.add_argument(
        "--bases",
        action="store_true",
        help="score this namespace's reference executions into base_judged.json "
        "instead of the selected runs",
    )
    args = p.parse_args(argv)
    print(
        "Stub: judging not yet portable on Windows; full integration requires benchmark "
        "modules (jobbench, workbuddy, lab) and substrate adapters."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())

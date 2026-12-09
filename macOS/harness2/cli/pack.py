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

"""Inspect a task pack without running anything.

    python -m harness2.cli.pack validate DIR

`validate` checks the manifest, the base/ directory, every task's inputs/ directory and judge
script. It runs no model and no judge, and writes nothing.

Exit status: 0 the pack is valid; 2 the pack is missing or malformed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..task_pack import PackError, load_pack


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="harness2.cli.pack", description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("validate", help="check a task pack's structure; runs nothing")
    v.add_argument("pack", type=Path, help="the pack directory")
    args = p.parse_args(argv)

    try:
        pack = load_pack(args.pack)
    except PackError as exc:
        print(f"invalid pack: {exc}", file=sys.stderr)
        return 2
    domains = sorted({t.domain for t in pack.tasks})
    print(
        f"[ok] pack {pack.name!r}: {len(pack.tasks)} task(s) in {len(domains)} domain(s) "
        f"({', '.join(domains)})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

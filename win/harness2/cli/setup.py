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

"""Install a benchmark's pinned tools, runner overlays, dependencies, and data.

Windows adaptation notes:
    - Stub module: full setup requires benchmark-specific installation scripts
      (jobbench, workbuddy, harvey-labs) and substrate adapters.
    - CLI argument parsing is preserved; actual installation raises NotImplementedError.
"""

from __future__ import annotations

import argparse


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("benchmark", choices=("jb", "lab", "wb"))
    p.add_argument(
        "--subset",
        choices=("office", "web", "code"),
        default=None,
        help="wb only: one subset to install; omitted installs office, web, and code",
    )
    p.add_argument("--substrate", choices=("oc", "cx"), default="oc")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    if args.subset and args.benchmark != "wb":
        p.error("--subset only applies to wb")
    print(
        f"Stub: setup for benchmark={args.benchmark!r} not yet portable on Windows; "
        f"full integration requires benchmark modules and substrate adapters."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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

"""Check the local setup before running the demo sweep on Windows.

Windows adaptation notes (minimal port, option A):
    - `--bench demo` checks the Python version (3.12 or 3.13, as pyproject.toml requires),
      then runs one demo sweep into a temporary directory as a smoke test. It exits 0 only
      when both pass. The demo uses no model service, so no OpenCode or LM Studio check.
    - `--bench jb|wb|lab` are upstream-only on Windows and exit with status 2.
    - The macOS sandbox and model-server checks are not ported.

    python -m harness2.cli.check --bench demo
"""

from __future__ import annotations

import argparse
import sys
import tempfile

from . import run_sweep

SUPPORTED_BENCH = "demo"
PYTHON_MIN = (3, 12)
PYTHON_MAX_EXCLUSIVE = (3, 14)


def _python_check() -> bool:
    v = sys.version_info
    ok = PYTHON_MIN <= (v.major, v.minor) < PYTHON_MAX_EXCLUSIVE
    print(f"[{'ok' if ok else 'FAIL'}] Python {v.major}.{v.minor}.{v.micro} (needs 3.12 or 3.13)")
    return ok


def _smoke_check() -> bool:
    with tempfile.TemporaryDirectory(prefix="harness2-check-") as scratch:
        rc = run_sweep.main(
            ["--bench", SUPPORTED_BENCH, "--k", "1", "--modes", "parallel", "--output", scratch]
        )
    ok = rc == 0
    print(f"[{'ok' if ok else 'FAIL'}] demo sweep smoke test (exit {rc})")
    return ok


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--bench", choices=("demo", "jb", "lab", "wb"), required=True)
    p.add_argument("--subset", choices=("office", "web", "code"))
    p.add_argument("--substrate", choices=("oc", "cx"), default="oc")
    args = p.parse_args(argv)

    if args.bench != SUPPORTED_BENCH:
        print(
            f"--bench {args.bench} is upstream-only on Windows (needs the upstream dataset/ tree); "
            f"use --bench {SUPPORTED_BENCH}.",
            file=sys.stderr,
        )
        return 2
    print("== local checks (demo) ==")
    results = [_python_check(), _smoke_check()]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

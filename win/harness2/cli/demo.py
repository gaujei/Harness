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

"""Run the real recursion and library workflow with local, deterministic editors.

Windows adaptation notes:
    - Stub module: full demo integration requires substrate adapters and
      benchmark modules (jobbench, workbuddy, lab).
    - CLI argument parsing is preserved; actual execution raises NotImplementedError.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("runs/demo"))
    parser.add_argument("--k", type=int, default=2)
    parser.add_argument("--mode", choices=("parallel", "sequential", "both"), default="both")
    args = parser.parse_args(argv)
    if args.k < 1:
        parser.error("--k must be positive")
    print(
        "Stub: demo mode not yet portable on Windows; full integration requires substrate "
        "adapters (OpencodeSubstrate, CodexSubstrate) and benchmark modules."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

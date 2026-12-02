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

"""Check one installed benchmark before running adaptation and judging.

Windows adaptation notes:
    - Stub module: full benchmark integration requires substrate adapters and
      benchmark modules (jobbench, workbuddy, lab).
    - CLI argument parsing is preserved; actual checking raises NotImplementedError.
"""

from __future__ import annotations

import argparse

from ._common import make_adapter


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bench", choices=("jb", "lab", "wb"), required=True)
    p.add_argument("--subset", choices=("office", "web", "code"))
    p.add_argument("--substrate", choices=("oc", "cx"), default="oc")
    args = p.parse_args(argv)
    try:
        make_adapter(args.bench, args.subset, args.substrate)
        print(
            f"Stub: {args.bench}/{args.substrate}; full benchmark integration not yet "
            f"portable on Windows."
        )
        return 1
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

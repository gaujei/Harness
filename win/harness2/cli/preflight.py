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

"""Read-only readiness check before a run (WIN-SYNC-05c, Windows).

Checks what is installed and where. It starts no process, makes no network
call, and changes no file. Exit status is 0 when every required item is
present, otherwise 1.

    python -m harness2.cli.preflight
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from ..platform import model_manager
from ..substrate import opencode as _opencode

# (label, present, detail, required)
Item = Tuple[str, bool, str, bool]


def _bun_item(bun: Path) -> Item:
    ok = bun.is_file()
    return ("bun", ok, str(bun) if ok else f"not found at {bun} (install bun or set HARNESS2_BUN_PATH)", True)


def _opencode_item(oc: Path) -> Item:
    src = oc / "packages" / "opencode" / "src" / "index.ts"
    ok = src.is_file()
    return (
        "OpenCode checkout",
        ok,
        str(oc) if ok else f"missing at {oc} (set HARNESS2_OPENCODE_DIR)",
        True,
    )


def _lms_item(lms: Optional[Path]) -> Item:
    ok = lms is not None and Path(lms).is_file()
    return ("LM Studio lms.exe", ok, str(lms) if ok else "not found (install LM Studio)", False)


def _ollama_item(ollama: Optional[Path]) -> Item:
    ok = ollama is not None and Path(ollama).is_file()
    return ("Ollama ollama.exe", ok, str(ollama) if ok else "not found (optional)", False)


def _claude_item(which: Callable[[str], Optional[str]]) -> Item:
    found = which("claude")
    return (
        "claude CLI",
        bool(found),
        found or "not on PATH (needed only for the claude_cli channel)",
        False,
    )


def collect(
    *,
    bun: Optional[Path] = None,
    opencode_dir: Optional[Path] = None,
    lms: Optional[Path] = None,
    ollama: Optional[Path] = None,
    which: Callable[[str], Optional[str]] = shutil.which,
) -> List[Item]:
    """Build the readiness list. Arguments default to the configured locations."""
    return [
        _bun_item(bun if bun is not None else _opencode._BUN_DEFAULT),
        _opencode_item(opencode_dir if opencode_dir is not None else _opencode._OPENCODE_DIR_DEFAULT),
        _lms_item(lms if lms is not None else model_manager.LMS_PATH),
        _ollama_item(ollama if ollama is not None else model_manager.OLLAMA_PATH),
        _claude_item(which),
    ]


def report(items: List[Item]) -> Tuple[str, int]:
    """Render the list; returns (text, exit_code). Exit 1 if any required item is missing."""
    lines = []
    failed = False
    for label, ok, detail, required in items:
        mark = "OK     " if ok else ("MISSING" if required else "absent ")
        lines.append(f"{mark}  {label}: {detail}")
        if required and not ok:
            failed = True
    lines.append("RESULT: " + ("NOT READY (required item missing)" if failed else "READY"))
    return "\n".join(lines), (1 if failed else 0)


def main(argv: Optional[List[str]] = None) -> int:
    if argv:
        print("usage: python -m harness2.cli.preflight  (takes no arguments)", file=sys.stderr)
        return 2
    text, code = report(collect())
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

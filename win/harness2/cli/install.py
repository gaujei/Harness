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

"""Windows install prerequisites (WIN-SYNC-05b). Checks only; installs nothing.

Checks the tools a Windows install needs: winget, git, and Visual Studio Build
Tools (C++ toolchain). Each one is reported as present or missing, with the
command a person can run to get it. This module never runs an installer.

    python -m harness2.cli.install
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

# (label, present, detail, required)
Item = Tuple[str, bool, str, bool]

VSWHERE_REL = Path("Microsoft Visual Studio") / "Installer" / "vswhere.exe"
BUILD_TOOLS_COMPONENT = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"


def _vswhere_path() -> Optional[Path]:
    base = os.environ.get("ProgramFiles(x86)") or os.environ.get("ProgramFiles")
    if not base:
        return None
    return Path(base) / VSWHERE_REL


def _build_tools_item(
    vswhere: Optional[Path],
    run: Callable[[List[str]], str],
) -> Item:
    """Ask vswhere (read-only) whether a VC++ toolchain is installed."""
    label = "VS Build Tools (C++)"
    hint = "winget install Microsoft.VisualStudio.2022.BuildTools --override \"--add Microsoft.VisualStudio.Workload.VCTools\""
    if vswhere is None or not vswhere.is_file():
        return (label, False, f"vswhere not found; install with: {hint}", True)
    try:
        out = run(
            [
                str(vswhere),
                "-latest",
                "-products", "*",
                "-requires", BUILD_TOOLS_COMPONENT,
                "-property", "installationPath",
            ]
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return (label, False, "vswhere failed to run; cannot confirm", True)
    if out:
        return (label, True, out.splitlines()[0], True)
    return (label, False, f"C++ toolchain not found; install with: {hint}", True)


def _winget_item(which: Callable[[str], Optional[str]]) -> Item:
    found = which("winget")
    return (
        "winget",
        bool(found),
        found or "not on PATH; it ships with Windows 11 App Installer (Microsoft Store)",
        True,
    )


def _git_item(which: Callable[[str], Optional[str]]) -> Item:
    found = which("git")
    return (
        "git",
        bool(found),
        found or "not on PATH; install with: winget install Git.Git",
        True,
    )


def _default_run(cmd: List[str]) -> str:
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=30, check=True
    ).stdout


def collect(
    *,
    which: Callable[[str], Optional[str]] = shutil.which,
    vswhere: Optional[Path] = None,
    run: Callable[[List[str]], str] = _default_run,
) -> List[Item]:
    """Build the prerequisite list. Nothing is installed or changed."""
    vs = vswhere if vswhere is not None else _vswhere_path()
    return [
        _winget_item(which),
        _git_item(which),
        _build_tools_item(vs, run),
    ]


def report(items: List[Item]) -> Tuple[str, int]:
    """Render the list; returns (text, exit_code). Exit 1 if any required item is missing."""
    lines = []
    failed = False
    for label, ok, detail, required in items:
        mark = "OK     " if ok else "MISSING"
        lines.append(f"{mark}  {label}: {detail}")
        if required and not ok:
            failed = True
    lines.append("RESULT: " + ("NOT READY (install the missing items)" if failed else "READY"))
    return "\n".join(lines), (1 if failed else 0)


def main(argv: Optional[List[str]] = None) -> int:
    if argv:
        print("usage: python -m harness2.cli.install  (takes no arguments; installs nothing)", file=sys.stderr)
        return 2
    text, code = report(collect())
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

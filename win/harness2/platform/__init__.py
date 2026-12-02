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

"""Windows platform detection, environment setup, and native integration."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional


def is_windows() -> bool:
    """Check if running on Windows."""
    return platform.system() == "Windows"


def get_windows_version() -> tuple[int, int, int]:
    """Return Windows version as (major, minor, build), e.g. (10, 0, 22631)."""
    if not is_windows():
        return (0, 0, 0)
    parts = platform.version().split(".")
    try:
        return (
            int(parts[0]),
            int(parts[1]) if len(parts) > 1 else 0,
            int(parts[2]) if len(parts) > 2 else 0,
        )
    except ValueError:
        return (0, 0, 0)


def get_package_manager() -> Optional[Path]:
    """Return the path of winget, choco or scoop (first found), or None."""
    for name in ("winget", "choco", "scoop"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def get_build_tools_path() -> Optional[Path]:
    """Return the Visual Studio Build Tools install path (via vswhere), or None."""
    vswhere = shutil.which("vswhere")
    if not vswhere:
        pf86 = os.environ.get("ProgramFiles(x86)")
        if pf86:
            candidate = (
                Path(pf86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
            )
            if candidate.exists():
                vswhere = str(candidate)
    if not vswhere:
        return None
    try:
        result = subprocess.run(
            [vswhere, "-latest", "-products", "*", "-property", "installationPath"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = result.stdout.strip()
    return Path(out) if out else None


def check_development_environment() -> dict[str, str]:
    """Check and report the Windows development environment status."""
    status: dict[str, str] = {}

    status["python_version"] = platform.python_version()
    status["python_path"] = str(Path(sys.executable).resolve())

    status["platform"] = platform.platform()
    status["windows_version"] = ".".join(str(v) for v in get_windows_version())

    pm = get_package_manager()
    status["package_manager_installed"] = str(pm is not None)
    if pm:
        status["package_manager_path"] = str(pm)

    bt = get_build_tools_path()
    status["build_tools_installed"] = str(bt is not None)
    if bt:
        status["build_tools_path"] = str(bt)

    shell = shutil.which("pwsh") or shutil.which("powershell")
    status["powershell"] = shell or "not installed"

    try:
        result = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        status["git_version"] = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        status["git_version"] = "not installed"

    return status

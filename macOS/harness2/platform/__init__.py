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

"""macOS platform detection, environment setup, and native integration."""

from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path
from typing import Optional


def is_macos() -> bool:
    """Check if running on macOS."""
    return platform.system() == "Darwin"


def get_macos_version() -> tuple[int, int, int]:
    """Return macOS version as (major, minor, patch)."""
    if not is_macos():
        return (0, 0, 0)
    version_str = platform.mac_ver()[0]
    if not version_str:
        return (0, 0, 0)
    parts = version_str.split(".")
    return (
        int(parts[0]),
        int(parts[1]) if len(parts) > 1 else 0,
        int(parts[2]) if len(parts) > 2 else 0,
    )


def get_homebrew_prefix() -> Optional[Path]:
    """Return Homebrew prefix path, or None if not installed."""
    try:
        result = subprocess.run(
            ["brew", "--prefix"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return Path(result.stdout.strip())
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def get_xcode_clt_version() -> Optional[str]:
    """Return Xcode Command Line Tools version, or None if not installed."""
    try:
        result = subprocess.run(
            ["xcode-select", "-p"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return result.stdout.strip()
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def check_development_environment() -> dict[str, str]:
    """Check and report the macOS development environment status."""
    status: dict[str, str] = {}

    # Python version
    status["python_version"] = platform.python_version()
    status["python_path"] = str(Path(sys.executable).resolve())

    # Platform info
    status["platform"] = platform.platform()
    status["macos_version"] = ".".join(str(v) for v in get_macos_version())

    # Homebrew
    brew_prefix = get_homebrew_prefix()
    status["homebrew_installed"] = str(brew_prefix is not None)
    if brew_prefix:
        status["homebrew_path"] = str(brew_prefix)

    # Xcode CLT
    xcode_ver = get_xcode_clt_version()
    status["xcode_clt_installed"] = str(xcode_ver is not None)

    # Git
    try:
        result = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        status["git_version"] = result.stdout.strip()
    except (FileNotFoundError, subprocess.SubprocessError):
        status["git_version"] = "not installed"

    return status


# Import sys at module level for check_development_environment
import sys  # noqa: E402

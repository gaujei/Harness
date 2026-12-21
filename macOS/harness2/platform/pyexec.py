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

"""Return a real Python interpreter suitable for subprocess calls.

When harness2 is frozen into a single executable by PyInstaller,
``sys.executable`` points at the frozen binary itself, so passing it as
the first element of ``[sys.executable, …]`` fails.  This module finds a
real CPython interpreter in a fixed set of macOS directories instead.

When not frozen the function returns ``sys.executable`` unchanged.
"""

from __future__ import annotations

import functools
import os
import subprocess
import sys

_SEARCH_DIRS: list[str] = [
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "/usr/bin",
]

_CANDIDATES = ["python3.13", "python3.12", "python3"]
_ACCEPTABLE_VERSIONS: set[tuple[int, int]] = {(3, 12), (3, 13)}
_TIMEOUT_S = 10


def _frozen_executable_realpath() -> str:
    """Return the realpath of the (possibly frozen) Python executable."""
    return os.path.realpath(sys.executable)


def _probe_version(candidate: str) -> tuple[int, int] | None:
    """Probe *candidate*, requiring sqlite3 (needed by JobBench rendering).

    Returns ``(major, minor)`` on success, ``None`` otherwise.  A candidate
    that exits non-zero (e.g. *ModuleNotFoundError* for ``sqlite3``) is
    simply rejected so the next candidate is tried.
    """
    try:
        result = subprocess.run(
            [candidate, "-I", "-S", "-c",
             "import sys, sqlite3;print(sys.version_info[0], sys.version_info[1])"],
            capture_output=True,
            timeout=_TIMEOUT_S,
            env={"PATH": "/usr/bin:/bin"},
        )
    except (subprocess.SubprocessError, OSError):
        return None
    if result.returncode != 0:
        return None
    try:
        parts = result.stdout.decode("ascii", errors="replace").split()
        major, minor = int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return None
    return (major, minor)


@functools.lru_cache(maxsize=1)
def _find_python() -> str:
    """Search _SEARCH_DIRS (and HARNESS2_PYTHON) for a suitable Python interpreter.

    Called only when *sys.frozen* is True; result is cached via lru_cache.
    """
    frozen_rp = _frozen_executable_realpath()

    # Allow explicit override via environment variable.
    harness_py = os.environ.get("HARNESS2_PYTHON")
    if harness_py is not None:
        if os.path.isabs(harness_py) and \
           os.path.isfile(harness_py) and os.access(harness_py, os.X_OK):
            try:
                if os.path.samefile(harness_py, sys.executable):
                    raise RuntimeError(
                        f"HARNESS2_PYTHON={harness_py!r} resolves to the frozen executable "
                        f"({frozen_rp}); use a real interpreter instead"
                    )
            except OSError:
                pass  # treat as "not the same"
            if os.path.realpath(harness_py) == frozen_rp:
                raise RuntimeError(
                    f"HARNESS2_PYTHON={harness_py!r} resolves to the frozen executable "
                    f"({frozen_rp}); use a real interpreter instead"
                )
            if _probe_version(harness_py) in _ACCEPTABLE_VERSIONS:
                return harness_py
        raise RuntimeError(
            f"HARNESS2_PYTHON={harness_py!r} is not a valid executable path "
            f"or does not report Python 3.12 / 3.13"
        )

    for directory in _SEARCH_DIRS:
        for name in _CANDIDATES:
            candidate = os.path.join(directory, name)
            if not (os.path.isfile(candidate) and os.access(candidate, os.X_OK)):
                continue
            try:
                if os.path.samefile(candidate, sys.executable):
                    continue
            except OSError:
                pass  # treat as "not the same"
            if os.path.realpath(candidate) == frozen_rp:
                continue
            ver = _probe_version(candidate)
            if ver in _ACCEPTABLE_VERSIONS:
                return candidate

    raise RuntimeError(
        "this single-file build needs Python 3.12 or 3.13 "
        "on the platform (check /opt/homebrew/bin, /usr/local/bin, /usr/bin)"
    )


def python_executable() -> str:
    """Return the path to a real Python 3.12 or 3.13 interpreter.

    * Not frozen: returns ``sys.executable`` unchanged (no caching).
    * Frozen: searches fixed directories, probes for compatibility, caches.
    """
    if not getattr(sys, "frozen", False):
        return sys.executable

    return _find_python()


python_executable.cache_clear = _find_python.cache_clear

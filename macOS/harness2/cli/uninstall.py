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

"""List what Harness2 leaves on disk, so a removal can be done by hand. Nothing is deleted.

`harness2 uninstall --list` prints each place with its size, or `absent`. Deleting is never done
here: removing a folder is the owner's own decision. Folders chosen by the caller (`--output`,
`--metrics-dir`, mesh sockets, lock files and the cancel log) are not known to this command.
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
import tempfile
from pathlib import Path

from ..platform import deps
from . import _common as C

# Folder-name prefixes this package creates in the system temporary folder.
TEMP_PREFIXES = (
    "harness2-prop-",
    "harness2-harvest-",
    "harness2-judge-",
    "harness2-sweep-dry-",
    "adapt-cx-root-",
    "adapt-oc-",
)
_MAX_ENTRIES = 200_000


def _show(path: Path) -> str:
    return deps.scrub_home(str(path))


def _size(path: Path, budget: list[int], seen_files: set[tuple[int, int]]) -> tuple[int, bool]:
    """Bytes under `path`, links not followed, hard links counted once.

    `budget` is the number of entries still allowed for the whole run (shared by all folders);
    the flag is True when the figure is incomplete (budget spent or something unreadable).
    """
    total, incomplete = 0, False

    def unreadable(_error: OSError) -> None:
        nonlocal incomplete
        incomplete = True

    if path.is_symlink():
        return 0, False
    for root, dirs, files in os.walk(path, followlinks=False, onerror=unreadable):
        for name in [*dirs, *files]:
            if budget[0] <= 0:
                return total, True
            budget[0] -= 1
            try:
                info = os.lstat(os.path.join(root, name))
            except OSError:
                incomplete = True
                continue
            if stat.S_ISDIR(info.st_mode):
                continue
            if info.st_nlink > 1:
                key = (info.st_dev, info.st_ino)
                if key in seen_files:
                    continue
                seen_files.add(key)
            total += info.st_size
    return total, incomplete


def places() -> list[tuple[str, Path]]:
    """(what it is, where) for each default folder this command knows about."""
    base = Path.home() / ".local" / "share" / "harness2"
    return [
        ("scan results (default)", base / "runs"),
        ("experience library (default)", base / "library"),
    ]


def _mine(path: Path) -> bool:
    """Only folders of the current user: a shared temporary folder may hold other people's."""
    try:
        return path.lstat().st_uid == os.getuid()
    except OSError:
        return False


def leftovers() -> dict[str, list[Path]]:
    """Folders in the system temporary folder, grouped by the prefix this package gives them."""
    scratch = Path(tempfile.gettempdir())
    try:
        entries = sorted(scratch.iterdir())
    except OSError:
        entries = []
    groups: dict[str, list[Path]] = {}
    for entry in entries:
        for prefix in TEMP_PREFIXES:
            if (
                entry.name.startswith(prefix)
                and entry.is_dir()
                and not entry.is_symlink()
                and _mine(entry)
            ):
                groups.setdefault(prefix, []).append(entry)
                break
    return groups


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="harness2 uninstall", description=__doc__)
    p.add_argument("--list", action="store_true", help="list the places and their sizes (required)")
    args = p.parse_args(argv)
    if not args.list:
        return C.usage_error("only --list is available: this command never deletes anything")
    budget, seen = [_MAX_ENTRIES], set()
    for what, path in places():
        if not path.exists():
            print(f"  {_show(path)}  [{what}]  absent")
            continue
        size, cut = _size(path, budget, seen)
        print(f"  {_show(path)}  [{what}]  {size} bytes{' (incomplete)' if cut else ''}")
    for prefix, folders in leftovers().items():
        total, cut = 0, False
        for folder in folders:
            size, was_cut = _size(folder, budget, seen)
            total += size
            cut = cut or was_cut
        print(
            f"  <system temporary folder>/{prefix}*  [leftover]  "
            f"{len(folders)} folder(s), {total} bytes{' (incomplete)' if cut else ''}"
        )
    print("nothing was deleted; remove a folder yourself once you have decided to")
    return 0


if __name__ == "__main__":
    sys.exit(main())

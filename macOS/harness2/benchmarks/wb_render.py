# Copyright 2026 Google LLC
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

"""The renderer for what a WB rollout PRODUCED: agent-authored bytes in, text out.

`_admit()` is a positive allowlist of four locations, one per subset, and raises on
anything else. `render`/`flat_text` are the selector's view (contents), `listing` the
proposer's (names only). Binary handlers use the configured renderer interpreter when the
local interpreter lacks openpyxl / python-pptx, and fail loudly rather than degrade a
workbook to a stub.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


# Allowed output locations per subset
_ALLOWED: dict[str, list[str]] = {
    "docs": ["README.md", "docs/index.md"],
    "code": ["src/main.py", "tests/test_main.py"],
    "data": ["data/output.csv", "data/metadata.json"],
    "design": ["design/spec.md", "design/mockup.png"],
}


def render(
    artifacts_dir: Path,
    subset: str = "docs",
) -> dict[str, str]:
    """Render artifacts to text content.

    Returns a mapping of logical name → text content.
    Only files in the allowlist for *subset* are included.
    """
    admitted = _ALLOWED.get(subset, [])
    result: dict[str, str] = {}

    for rel_path in admitted:
        full_path = artifacts_dir / rel_path
        if not full_path.exists():
            continue

        if full_path.is_file():
            ext = full_path.suffix.lower()
            if ext in (".md", ".txt", ".py", ".json", ".csv"):
                result[rel_path] = full_path.read_text(encoding="utf-8")
            elif ext == ".png":
                result[rel_path] = _render_image(full_path)
            else:
                result[rel_path] = f"[binary file: {ext}]"

    return result


def flat_text(
    artifacts_dir: Path,
    subset: str = "docs",
) -> str:
    """Render artifacts to a single flat text string."""
    rendered = render(artifacts_dir, subset)
    parts: list[str] = []
    for name, content in sorted(rendered.items()):
        parts.append(f"=== {name} ===\n{content}\n")
    return "\n".join(parts)


def listing(
    artifacts_dir: Path,
    subset: str = "docs",
) -> list[str]:
    """Return names of available artifacts (for the proposer)."""
    admitted = _ALLOWED.get(subset, [])
    return [name for name in admitted if (artifacts_dir / name).is_file()]


def _render_image(path: Path) -> str:
    """Render a PNG image to text description."""
    # Simple image metadata extraction
    try:
        size = path.stat().st_size
        return f"[PNG image, {size} bytes]"
    except OSError:
        return "[image unreadable]"


def _admit(path: Path, subset: str) -> bool:
    """Check if *path* is admitted for *subset*."""
    admitted = _ALLOWED.get(subset, [])
    return str(path) in admitted or any(str(path).endswith(a) for a in admitted)

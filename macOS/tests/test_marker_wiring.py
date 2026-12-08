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

"""run_bounded is the only publisher of completion markers (design option A)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from harness2.core import run_outcome

ROOT = Path(__file__).resolve().parents[1]


def _run(tmp_path, code, *, max_bytes=1 << 20, metadata=None):
    return run_outcome.run_bounded(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        timeout=30,
        drain_grace=10,
        max_bytes=max_bytes,
        marker_metadata=metadata,
    )


def test_marker_carries_metadata_when_output_is_complete(tmp_path):
    meta = {"run_id": "r1", "harness": "abc", "inputs": "def"}
    result = _run(tmp_path, "print('hello')", metadata=meta)
    assert result["output_complete"] is True
    marker = json.loads((tmp_path / "marker.json").read_text(encoding="utf-8"))
    assert marker == {**meta, "output_complete": True}


def test_metadata_cannot_override_output_complete(tmp_path):
    _run(tmp_path, "print('hello')", metadata={"output_complete": False})
    marker = json.loads((tmp_path / "marker.json").read_text(encoding="utf-8"))
    assert marker["output_complete"] is True


def test_no_marker_when_output_is_truncated(tmp_path):
    result = _run(tmp_path, "print('x' * 500)", max_bytes=8)
    assert result["output_complete"] is False
    assert not (tmp_path / "marker.json").exists()


def test_no_marker_without_metadata_still_publishes_flag(tmp_path):
    _run(tmp_path, "print('hello')")
    marker = json.loads((tmp_path / "marker.json").read_text(encoding="utf-8"))
    assert marker == {"output_complete": True}


def test_schedule_and_recursion_no_longer_publish_markers():
    for rel in ("harness2/core/schedule.py", "harness2/core/recursion.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "mark_complete" not in text, rel


def test_demo_sweep_writes_no_markers(tmp_path):
    out = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, "-m", "harness2.cli.run_sweep", "--bench", "demo", "--k", "1",
         "--output", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        env={**__import__("os").environ, "PYTHONPATH": str(ROOT)},
    )
    assert proc.returncode == 0, proc.stderr[-500:]
    assert not list(out.rglob(".adapt_complete"))
    assert not list(out.rglob("marker.json"))

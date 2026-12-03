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

"""Tests for fake_opencode.py modes (PR-03).

Windows adaptation notes:
    - Each test uses subprocess.run directly with the fake_opencode_bin fixture,
      setting FAKE_OC_MODE (and optionally FAKE_OC_ANSWER) in the environment.
    - Verifies return codes, stdout/stderr, and file output for each mode.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def _env_with_mode(fake_opencode_bin: str, tmp_path: Path) -> dict[str, str]:
    """Base environment with FAKE_OC_MODE and the wrapper path."""
    env = os.environ.copy()
    env["FAKE_OC_MODE"] = "ok_file"
    env["FAKE_OC_ANSWER"] = "test answer"
    env["PATH"] = os.path.dirname(fake_opencode_bin)
    return env


class TestFakeOpencodeModes:
    """Verify each FAKE_OC_MODE behaves as specified."""

    def test_ok_file(self, fake_opencode_bin: str, tmp_path: Path) -> None:
        """ok_file: write output/answer.md, print text event, exit 0."""
        env = os.environ.copy()
        env["FAKE_OC_MODE"] = "ok_file"
        env["FAKE_OC_ANSWER"] = "expected answer text"

        result = subprocess.run(
            [fake_opencode_bin, "run", "test prompt"],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )

        assert result.returncode == 0
        answer_file = tmp_path / "output" / "answer.md"
        assert answer_file.exists()
        assert answer_file.read_text(encoding="utf-8") == "expected answer text"
        assert '"type":"text"' in result.stdout or '"type": "text"' in result.stdout

    def test_error_event(self, fake_opencode_bin: str, tmp_path: Path) -> None:
        """error_event: print error event, exit 0."""
        env = os.environ.copy()
        env["FAKE_OC_MODE"] = "error_event"

        result = subprocess.run(
            [fake_opencode_bin, "run", "test prompt"],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )

        assert result.returncode == 0
        assert "Boom" in result.stdout
        assert "bad" in result.stdout

    def test_empty(self, fake_opencode_bin: str, tmp_path: Path) -> None:
        """empty: no output, no files, exit 0."""
        env = os.environ.copy()
        env["FAKE_OC_MODE"] = "empty"

        result = subprocess.run(
            [fake_opencode_bin, "run", "test prompt"],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )

        assert result.returncode == 0
        assert result.stdout == ""
        assert not (tmp_path / "output" / "answer.md").exists()

    def test_crash(self, fake_opencode_bin: str, tmp_path: Path) -> None:
        """crash: print 'oops' to stderr, exit 3."""
        env = os.environ.copy()
        env["FAKE_OC_MODE"] = "crash"

        result = subprocess.run(
            [fake_opencode_bin, "run", "test prompt"],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )

        assert result.returncode == 3
        assert "oops" in result.stderr

    def test_record(self, fake_opencode_bin: str, tmp_path: Path) -> None:
        """record: write argv.json, then behave like ok_file."""
        prompt = "Create hello.txt with 'hello world'"
        env = os.environ.copy()
        env["FAKE_OC_MODE"] = "record"

        result = subprocess.run(
            [fake_opencode_bin, "run", prompt],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
        )

        assert result.returncode == 0
        argv_file = tmp_path / "argv.json"
        assert argv_file.exists()
        data = json.loads(argv_file.read_text(encoding="utf-8"))
        assert isinstance(data["argv"], list)
        assert data["argv"][-1] == prompt

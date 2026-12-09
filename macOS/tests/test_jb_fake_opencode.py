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

"""The JobBench modes of the fake opencode executable (runner plan, T1).

Every wrapper is run with an empty environment, as a scrubbed solver launch would be.
"""

import json
import subprocess

import pytest


def _run(binary, cwd, **kw):
    return subprocess.run(
        [binary, "run", "--format", "json", "the prompt"],
        cwd=cwd,
        env={"PATH": "/usr/bin:/bin"},
        text=True,
        capture_output=True,
        **kw,
    )


def _texts(stdout):
    return [json.loads(line)["part"]["text"] for line in stdout.splitlines()]


def test_fake_runner_standalone(make_fake_opencode, tmp_path):
    result = _run(make_fake_opencode("jb_ok", FAKE_OC_ANSWER="the answer"), tmp_path)
    assert result.returncode == 0
    assert _texts(result.stdout) == ["start", "done"]
    assert (tmp_path / "deliverable" / "answer.md").read_text(encoding="utf-8") == "the answer"
    record = json.loads((tmp_path / "argv.json").read_text(encoding="utf-8"))
    assert record["argv"][1:] == ["run", "--format", "json", "the prompt"]
    assert record["cwd"] == str(tmp_path.resolve())
    assert "PATH" in record["env_keys"]


def test_fake_runner_nonzero(make_fake_opencode, tmp_path):
    result = _run(make_fake_opencode("jb_nonzero"), tmp_path)
    assert result.returncode == 7
    assert _texts(result.stdout) == ["start"]
    assert "jb failure" in result.stderr


def test_fake_runner_timeout_mode(make_fake_opencode, tmp_path):
    with pytest.raises(subprocess.TimeoutExpired) as exc:
        _run(make_fake_opencode("jb_sleep"), tmp_path, timeout=2)
    assert b"start" in (exc.value.stdout or b"")


def test_fake_runner_flood_mode(make_fake_opencode, tmp_path):
    result = _run(make_fake_opencode("jb_flood", FAKE_OC_BYTES="5000"), tmp_path)
    assert result.returncode == 0
    assert len(result.stdout) >= 5000


def test_fake_runner_external_write_mode(make_fake_opencode, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    target = tmp_path / "outside.txt"
    result = _run(make_fake_opencode("jb_escape", FAKE_OC_TARGET=str(target)), work)
    assert result.returncode == 0
    assert target.read_text(encoding="utf-8") == "escaped"
    assert _texts(result.stdout) == ["write succeeded"]

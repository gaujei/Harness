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

"""`harness2.cli.check` on Windows: the demo path runs, upstream benches are refused."""

from types import SimpleNamespace

from harness2.cli import check


def test_upstream_bench_is_refused(capsys):
    assert check.main(["--bench", "jb"]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_demo_check_passes(capsys):
    assert check.main(["--bench", "demo"]) == 0
    out = capsys.readouterr().out
    assert "[ok] Python" in out
    assert "[ok] demo sweep smoke test" in out


def test_python_version_outside_range_fails(monkeypatch, capsys):
    monkeypatch.setattr(check.sys, "version_info", SimpleNamespace(major=3, minor=11, micro=9))
    assert check._python_check() is False
    assert "[FAIL] Python 3.11.9" in capsys.readouterr().out

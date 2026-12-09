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

"""`harness2.cli.setup` on Windows: the demo path checks Python, upstream benches are refused."""

from types import SimpleNamespace

import pytest

from harness2.cli import setup


def test_demo_setup_passes(capsys):
    assert setup.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "demo needs nothing to install" in out
    assert "[ok] Python" in out


def test_demo_setup_fails_on_bad_python(monkeypatch, capsys):
    fake = SimpleNamespace(major=3, minor=11, micro=9)
    monkeypatch.setattr(setup.check.sys, "version_info", fake)
    assert setup.main(["demo"]) == 1
    assert "[FAIL] Python 3.11.9" in capsys.readouterr().out


@pytest.mark.parametrize("bench", ["jb", "lab", "wb"])
def test_upstream_setup_is_refused(bench, capsys):
    assert setup.main([bench]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_subset_only_applies_to_wb():
    with pytest.raises(SystemExit):
        setup.main(["demo", "--subset", "web"])

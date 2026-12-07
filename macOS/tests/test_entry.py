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

"""Tests for the `harness2` entry point and the local demo (end-to-end, no model)."""

import json

import pytest

from harness2.cli import main
from harness2.cli.demo import main as demo_main


def test_help_returns_zero(capsys):
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert "demo" in out and "status" in out


def test_no_args_prints_help(capsys):
    assert main([]) == 0
    assert "usage" in capsys.readouterr().out


def test_unknown_command_is_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["bogus"])
    assert exc.value.code == 2


def test_forwarded_command_reaches_its_module(monkeypatch):
    import harness2.cli.report as report

    seen = {}

    def fake_main(argv=None):
        seen["argv"] = argv
        return 0

    monkeypatch.setattr(report, "main", fake_main)
    assert main(["report", "--bench", "lab"]) == 0
    assert seen["argv"] == ["--bench", "lab"]


def test_switch_is_refused_and_touches_nothing(monkeypatch, capsys):
    import harness2.platform.model_manager as mm

    called = []
    monkeypatch.setattr(mm, "switch_model", lambda alias: called.append(alias) or (True, "x"))
    assert main(["switch", "35b"]) == 2
    assert "disabled" in capsys.readouterr().err
    assert called == []


def test_unload_is_refused_and_touches_nothing(monkeypatch, capsys):
    import harness2.platform.model_manager as mm

    called = []
    monkeypatch.setattr(mm, "unload_all", lambda: called.append(1) or True)
    assert main(["unload"]) == 2
    assert "disabled" in capsys.readouterr().err
    assert called == []


class TestDemo:
    def test_demo_runs_end_to_end(self, tmp_path, capsys):
        rc = demo_main(["--output", str(tmp_path / "out"), "--k", "2", "--mode", "both"])
        assert rc == 0
        report = json.loads((tmp_path / "out" / "demo.json").read_text(encoding="utf-8"))
        assert report["done"] == 2
        assert report["failed"] == 0
        assert report["execution_count"] > 0
        assert report["editor_calls"] > 0
        assert "2 tasks completed" in capsys.readouterr().out

    def test_demo_rejects_nonpositive_k(self, tmp_path):
        with pytest.raises(SystemExit):
            demo_main(["--output", str(tmp_path), "--k", "0"])

    def test_demo_via_entry_point(self, tmp_path):
        args = ["demo", "--output", str(tmp_path / "out"), "--k", "1", "--mode", "parallel"]
        assert main(args) == 0
        assert (tmp_path / "out" / "demo.json").is_file()

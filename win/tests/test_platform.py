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

"""Tests for platform/ modules (TEST-02).

Windows adaptation notes:
    - Tests cover model_manager.py (model switching, status, unload).
    - Tests verify environment detection and model alias resolution.
"""

import subprocess
from pathlib import Path

import pytest

from harness2 import platform as hp
from harness2.core.spec import ALIAS_TO_ID, MODEL_ALIASES
from harness2.platform import model_manager as mm


@pytest.fixture
def fake_llm(tmp_path: Path, monkeypatch):
    """Point model_manager at a fake `llm` file and record the calls (never runs a real one)."""
    llm = tmp_path / "llm"
    llm.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setattr(mm, "LLM_PATH", llm)
    calls: list[list[str]] = []
    state = {"rc": 0, "out": ""}

    def fake_run(args, timeout=120):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, state["rc"], stdout=state["out"], stderr="")

    monkeypatch.setattr(mm, "_run_llm", fake_run)
    return calls, state


class TestEnvironment:
    def test_check_development_environment_returns_str_dict(self):
        env = hp.check_development_environment()
        assert isinstance(env, dict)
        assert env["python_version"]
        assert all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())

    def test_is_windows_matches_system(self):
        import platform

        assert hp.is_windows() == (platform.system() == "Windows")

    def test_windows_version_is_triple(self):
        v = hp.get_windows_version()
        assert len(v) == 3 and all(isinstance(x, int) for x in v)

    def test_non_windows_version_is_zero(self, monkeypatch):
        monkeypatch.setattr(hp, "is_windows", lambda: False)
        assert hp.get_windows_version() == (0, 0, 0)

    def test_package_manager_found_via_which(self, monkeypatch):
        monkeypatch.setattr(
            hp.shutil, "which", lambda n: r"C:\bin\choco.exe" if n == "choco" else None
        )
        assert str(hp.get_package_manager()).endswith("choco.exe")

    def test_package_manager_none(self, monkeypatch):
        monkeypatch.setattr(hp.shutil, "which", lambda n: None)
        assert hp.get_package_manager() is None

    def test_build_tools_none_without_vswhere(self, monkeypatch):
        monkeypatch.setattr(hp.shutil, "which", lambda n: None)
        monkeypatch.delenv("ProgramFiles(x86)", raising=False)
        assert hp.get_build_tools_path() is None


class TestModelStatus:
    def test_no_llm_binary(self, tmp_path, monkeypatch):
        monkeypatch.setattr(mm, "LLM_PATH", tmp_path / "missing")
        status = mm.get_status()
        assert status.llm_path is None
        assert not status.has_models
        assert mm.check_llm_available() is False

    def test_parses_loaded_models(self, fake_llm):
        _, state = fake_llm
        state["out"] = "LM Studio\n  model-a [loaded]\nOllama\n  model-b \u2713\n"
        status = mm.get_status()
        assert [m.name for m in status.lmstudio_models] == ["model-a"]
        assert [m.name for m in status.ollama_models] == ["model-b"]
        assert status.total_loaded == 2

    def test_failed_status_returns_empty(self, fake_llm):
        _, state = fake_llm
        state["rc"] = 1
        assert not mm.get_status().has_models

    def test_check_llm_available(self, fake_llm):
        assert mm.check_llm_available() is True


class TestModelSwitching:
    def test_list_available_models_matches_spec(self):
        models = mm.list_available_models()
        assert isinstance(models, list)
        assert set(models) == set(MODEL_ALIASES)

    def test_aliases_resolve(self):
        for alias in ("moe", "35b", "27b"):
            assert alias in ALIAS_TO_ID

    def test_unload_all(self, fake_llm):
        calls, _ = fake_llm
        assert mm.unload_all() is True
        assert calls == [["off"]]

    def test_load_model(self, fake_llm):
        calls, _ = fake_llm
        assert mm.load_model("27b") is True
        assert calls == [["27b"]]

    def test_switch_unloads_then_loads(self, fake_llm):
        calls, _ = fake_llm
        ok, msg = mm.switch_model("35b")
        assert ok is True and "35b" in msg
        assert calls == [["off"], ["35b"]]

    def test_switch_reports_failure(self, fake_llm):
        _, state = fake_llm
        state["rc"] = 1
        ok, msg = mm.switch_model("35b")
        assert ok is False and "unload" in msg.lower()

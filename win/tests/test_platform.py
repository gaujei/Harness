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
    - Tests cover model_manager.py (lms / ollama switching, status, unload).
    - Tests verify environment detection and model alias resolution.
    - Backend executables and subprocess.run are faked; no real lms/ollama runs.
"""

import subprocess
import time
from pathlib import Path

import pytest

from harness2 import platform as hp
from harness2.core.spec import ALIAS_TO_ID, MODEL_ALIASES
from harness2.platform import model_manager as mm

OLLAMA_KEY = "hf.co/lmstudio-community/Qwen3.6-35B-A3B-GGUF:Q4_K_M"
OLLAMA_PS_HEADER = "NAME ID SIZE PROCESSOR UNTIL\n"


class FakeCli:
    """Records backend calls and returns canned output. Never runs anything."""

    def __init__(self, tmp_path: Path):
        self.exes = {"lms": tmp_path / "lms.exe", "ollama": tmp_path / "ollama.exe"}
        self.calls: list[tuple[str, list[str]]] = []
        self.stdout: dict[tuple[str, str], str] = {}
        self.stderr: dict[tuple[str, str], str] = {}
        self.rc: dict[tuple[str, str], int] = {}

    def run(self, args, **kwargs):
        assert isinstance(args, list), "backend must be called with an argument list"
        assert kwargs.get("shell", False) is False, "backend must not run through a shell"
        backend = next((b for b, p in self.exes.items() if str(p) == str(args[0])), None)
        if backend is None:
            raise AssertionError(f"unexpected executable: {args[0]}")
        verb = args[1]
        key = (backend, verb)
        self.calls.append((backend, list(args[1:])))
        return subprocess.CompletedProcess(
            args,
            self.rc.get(key, 0),
            stdout=self.stdout.get(key, ""),
            stderr=self.stderr.get(key, ""),
        )


@pytest.fixture
def _cli(tmp_path: Path, monkeypatch) -> FakeCli:
    """No backend installed by default; subprocess.run is replaced by the fake."""
    monkeypatch.setattr(mm, "LMS_PATH", None)
    monkeypatch.setattr(mm, "OLLAMA_PATH", None)
    cli = FakeCli(tmp_path)
    monkeypatch.setattr(mm.subprocess, "run", cli.run)
    return cli


@pytest.fixture
def fake_lms(_cli: FakeCli, monkeypatch) -> FakeCli:
    monkeypatch.setattr(mm, "LMS_PATH", _cli.exes["lms"])
    return _cli


@pytest.fixture
def fake_ollama(_cli: FakeCli, monkeypatch) -> FakeCli:
    monkeypatch.setattr(mm, "OLLAMA_PATH", _cli.exes["ollama"])
    return _cli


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
    def test_status_ollama_only(self, fake_ollama: FakeCli):
        fake_ollama.stdout[("ollama", "ps")] = (
            OLLAMA_PS_HEADER + "model-a:latest abc123 4.1 GB 100% GPU 4 minutes from now\n"
        )
        status = mm.get_status()
        assert len(status.ollama_models) == 1
        assert status.lmstudio_models == []
        assert status.ollama_models[0].name == "model-a:latest"
        assert mm.check_llm_available() is True

    def test_status_both_backends(self, fake_lms: FakeCli, fake_ollama: FakeCli):
        fake_lms.stdout[("lms", "ps")] = "IDENTIFIER MODEL STATUS\nqwen-a  qwen.gguf  idle\n"
        fake_ollama.stdout[("ollama", "ps")] = OLLAMA_PS_HEADER + "model-b:latest abc 1 GB\n"
        status = mm.get_status()
        assert [m.name for m in status.lmstudio_models] == ["qwen-a"]
        assert [m.name for m in status.ollama_models] == ["model-b:latest"]
        assert status.total_loaded == 2

    def test_no_backends(self, _cli: FakeCli):
        status = mm.get_status()
        assert status.llm_path is None
        assert not status.has_models
        ok, msg = mm.switch_model("o64")
        assert ok is False and "未安裝" in msg
        assert mm.check_llm_available() is False
        assert _cli.calls == []

    def test_garbage_output_safe(self, fake_ollama: FakeCli):
        fake_ollama.stdout[("ollama", "ps")] = ("x" * 99 + "\n") * 100_000  # about 10 MB
        start = time.perf_counter()
        status = mm.get_status()
        elapsed = time.perf_counter() - start
        assert isinstance(status.ollama_models, list)
        assert elapsed < 5

    def test_status_cli_no_backends_exit_1(self, _cli: FakeCli, monkeypatch, capsys):
        from harness2.cli import _cmd_status

        monkeypatch.setattr(hp, "check_development_environment", lambda: {"python_version": "x"})
        assert _cmd_status() == 1
        out = capsys.readouterr().out
        assert out.count("未安裝") == 2
        assert _cli.calls == []

    def test_status_cli_ollama_only_exit_0(self, fake_ollama: FakeCli, monkeypatch, capsys):
        from harness2.cli import _cmd_status

        monkeypatch.setattr(hp, "check_development_environment", lambda: {"python_version": "x"})
        fake_ollama.stdout[("ollama", "ps")] = OLLAMA_PS_HEADER + "model-a:latest abc 1 GB\n"
        assert _cmd_status() == 0
        out = capsys.readouterr().out
        assert "LM Studio: 未安裝" in out
        assert "Ollama: 可用，已載入 1" in out
        assert "[ollama] model-a:latest" in out


class TestModelSwitching:
    def test_list_available_models_matches_spec(self):
        models = mm.list_available_models()
        assert isinstance(models, list)
        assert set(models) == set(MODEL_ALIASES)

    def test_aliases_resolve(self):
        for alias in ("moe", "35b", "27b"):
            assert alias in ALIAS_TO_ID

    def test_switch_unloads_then_loads(self, fake_lms: FakeCli, fake_ollama: FakeCli):
        ok, msg = mm.switch_model("o64")
        assert ok is True and "o64" in msg
        assert fake_lms.calls == [
            ("lms", ["unload", "--all"]),
            ("ollama", ["ps"]),
            ("ollama", ["run", OLLAMA_KEY, ""]),
        ]

    def test_switch_unknown_alias(self, fake_lms: FakeCli, fake_ollama: FakeCli):
        ok, msg = mm.switch_model("xxx")
        assert ok is False
        for alias in mm.list_available_models():
            assert alias in msg
        assert fake_lms.calls == []

    def test_backend_failure_reported(self, fake_ollama: FakeCli):
        fake_ollama.rc[("ollama", "run")] = 1
        fake_ollama.stderr[("ollama", "run")] = "Error: model not found"
        assert mm.load_model("o64") is False
        ok, msg = mm.switch_model("o64")
        assert ok is False
        assert "model not found" in msg

    def test_no_shell_injection(self, fake_lms: FakeCli, fake_ollama: FakeCli):
        for attack in ('" & del *', "o64 & del *", "o64\n--force", "27b; calc", " 35b"):
            ok, _ = mm.switch_model(attack)
            assert ok is False
            assert mm.load_model(attack) is False
        assert fake_lms.calls == []
        assert fake_ollama.calls == []

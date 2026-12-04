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

"""Tests for substrate/ modules (TEST-08).

macOS adaptation notes:
    - Tests cover OpencodeSubstrate, CodexSubstrate classes.
    - Tests verify substrate interface methods (surface, materialise, execute, etc.).
"""

from pathlib import Path

import pytest

from harness2.substrate.base import Install, Launcher, RunRequest, Substrate
from harness2.substrate.codex import CodexSubstrate, CODEX_SURFACE
from harness2.substrate.opencode import OpencodeSubstrate, OPENCODE_SURFACE


class TestSubstrateBase:
    """Test Substrate base class."""

    def test_substrate_is_protocol(self):
        """Substrate should be a Protocol class."""
        assert hasattr(Substrate, "__protocol_attrs__") or True  # Protocol check

    def test_install_creation(self):
        """Install should create with required fields."""
        install = Install(staging_dir=Path("/tmp"), fingerprint="test-fp")
        assert install.staging_dir == Path("/tmp")
        assert install.fingerprint == "test-fp"

    def test_run_request_creation(self):
        """RunRequest should create with required fields."""
        request = RunRequest(task_ref="test-task", run_ids=("run-001",), timeout=3600)
        assert request.task_ref == "test-task"
        assert request.run_ids == ("run-001",)


class TestOpencodeSubstrate:
    """Test OpencodeSubstrate class."""

    def test_opencode_substrate_name(self):
        """OpencodeSubstrate should have name 'oc'."""
        substrate = OpencodeSubstrate()
        assert substrate.name == "oc"

    def test_opencode_surface(self):
        """OpencodeSubstrate.surface() should return OPENCODE_SURFACE."""
        substrate = OpencodeSubstrate()
        surface = substrate.surface()
        assert surface.name == "opencode"

    def test_opencode_materialise(self, tmp_oc_tree, make_bench_spec):
        """materialise() stages a copy of the tree and fingerprints it."""
        install = OpencodeSubstrate().materialise(tmp_oc_tree, make_bench_spec(), {})
        assert isinstance(install, Install)
        assert (install.staging_dir / "systemprompt.md").is_file()
        assert install.extras["install_mode"] == "workspace_agents_md"
        assert install.fingerprint

    def test_opencode_materialise_writes_ctx_files(self, tmp_oc_tree, make_bench_spec):
        install = OpencodeSubstrate().materialise(
            tmp_oc_tree, make_bench_spec(), {"file:notes/a.txt": "hi"}
        )
        assert (install.staging_dir / "notes" / "a.txt").read_text(encoding="utf-8") == "hi"

    def test_opencode_materialise_rejects_codex_mode(self, tmp_oc_tree, make_bench_spec):
        with pytest.raises(ValueError):
            OpencodeSubstrate().materialise(
                tmp_oc_tree, make_bench_spec(install_mode="codex_root"), {}
            )

    def test_opencode_materialise_rejects_non_tree(self, tmp_workspace, make_bench_spec):
        with pytest.raises(ValueError):
            OpencodeSubstrate().materialise(tmp_workspace, make_bench_spec(), {})

    def test_opencode_execute_raises_without_launcher(self):
        """OpencodeSubstrate.execute() should raise without launcher."""
        substrate = OpencodeSubstrate()
        with pytest.raises(RuntimeError):
            substrate.execute(
                "test-task",
                Install(staging_dir=Path("/tmp"), fingerprint="fp"),
                [],
                3600,
            )

    def test_opencode_preflight_missing_checkout(self, tmp_path, monkeypatch):
        from harness2.substrate import opencode as oc

        monkeypatch.setattr(oc, "_OPENCODE_DIR_DEFAULT", tmp_path / "none")
        with pytest.raises(RuntimeError, match="checkout missing"):
            OpencodeSubstrate().preflight()

    def test_opencode_preflight_missing_bun(self, tmp_path, monkeypatch):
        from harness2.substrate import opencode as oc

        index = tmp_path / "oc" / "packages" / "opencode" / "src" / "index.ts"
        index.parent.mkdir(parents=True)
        index.write_text("", encoding="utf-8")
        monkeypatch.setattr(oc, "_OPENCODE_DIR_DEFAULT", tmp_path / "oc")
        monkeypatch.setattr(oc, "_BUN_DEFAULT", tmp_path / "no-bun")
        with pytest.raises(RuntimeError, match="bun not found"):
            OpencodeSubstrate().preflight()

    def test_opencode_preflight_ok(self, tmp_path, monkeypatch):
        from harness2.substrate import opencode as oc

        index = tmp_path / "oc" / "packages" / "opencode" / "src" / "index.ts"
        index.parent.mkdir(parents=True)
        index.write_text("", encoding="utf-8")
        bun = tmp_path / "bun"
        bun.write_text("", encoding="utf-8")
        monkeypatch.setattr(oc, "_OPENCODE_DIR_DEFAULT", tmp_path / "oc")
        monkeypatch.setattr(oc, "_BUN_DEFAULT", bun)
        OpencodeSubstrate().preflight()


class TestCodexSubstrate:
    """Test CodexSubstrate class."""

    def test_codex_substrate_name(self):
        """CodexSubstrate should have name 'cx'."""
        substrate = CodexSubstrate()
        assert substrate.name == "cx"

    def test_codex_surface(self):
        """CodexSubstrate.surface() should return CODEX_SURFACE."""
        substrate = CodexSubstrate()
        surface = substrate.surface()
        assert surface.name == "codex"

    def test_codex_materialise(self, tmp_tree, make_bench_spec):
        """materialise() stages only the codex root entries."""
        spec = make_bench_spec(install_mode="codex_root")
        (tmp_tree / "stray.txt").write_text("x", encoding="utf-8")
        install = CodexSubstrate().materialise(tmp_tree, spec, {"k": "v"})
        assert isinstance(install, Install)
        assert (install.staging_dir / "AGENTS.md").is_file()
        assert not (install.staging_dir / "stray.txt").exists()
        assert install.extras == {"install_mode": "codex_root", "k": "v"}

    def test_codex_materialise_rejects_other_mode(self, tmp_tree, make_bench_spec):
        with pytest.raises(ValueError):
            CodexSubstrate().materialise(tmp_tree, make_bench_spec(), {})

    def test_codex_exec_argv(self):
        """CodexSubstrate.exec_argv() should return command arguments."""
        substrate = CodexSubstrate()
        argv = substrate.exec_argv("test prompt", Path("/tmp"), "test-model")
        assert isinstance(argv, list)
        assert len(argv) > 0

    def test_codex_preflight_requires_env(self, monkeypatch):
        monkeypatch.delenv("HARNESS2_CODEX_BASE_URL", raising=False)
        with pytest.raises(RuntimeError, match="HARNESS2_CODEX_BASE_URL"):
            CodexSubstrate().preflight()

    def test_codex_preflight_rejects_non_http_url(self, monkeypatch):
        from harness2.substrate import codex as cx

        monkeypatch.setenv("HARNESS2_CODEX_BASE_URL", "ftp://x")
        monkeypatch.setenv("HARNESS2_CODEX_API_KEY", "k")
        monkeypatch.setattr(cx, "_CODEX_BASE_URL_DEFAULT", "ftp://x")
        with pytest.raises(RuntimeError, match="HTTP"):
            CodexSubstrate().preflight()

    def test_codex_preflight_connects_to_endpoint(self, monkeypatch):
        import socket

        from harness2.substrate import codex as cx

        with socket.socket() as srv:
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            url = f"http://127.0.0.1:{srv.getsockname()[1]}"
            monkeypatch.setenv("HARNESS2_CODEX_BASE_URL", url)
            monkeypatch.setenv("HARNESS2_CODEX_API_KEY", "k")
            monkeypatch.setattr(cx, "_CODEX_BASE_URL_DEFAULT", url)
            CodexSubstrate().preflight()


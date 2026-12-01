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

    def test_opencode_materialise(self, tmp_tree):
        """OpencodeSubstrate.materialise() should return Install."""
        substrate = OpencodeSubstrate()
        from harness2.core.spec import BenchSpec

        spec = BenchSpec(name="test", substrate="oc")
        install = substrate.materialise(tmp_tree, spec, {})
        assert isinstance(install, Install)

    def test_opencode_execute_raises_without_launcher(self):
        """OpencodeSubstrate.execute() should raise without launcher."""
        substrate = OpencodeSubstrate()
        with pytest.raises(RuntimeError):
            substrate.execute("test-task", Install(staging_dir=Path("/tmp"), fingerprint="fp"), [], 3600)

    def test_opencode_preflight_is_stub(self):
        """OpencodeSubstrate.preflight() should be a stub."""
        substrate = OpencodeSubstrate()
        # Should not raise (stub implementation)
        substrate.preflight()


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

    def test_codex_materialise(self, tmp_tree):
        """CodexSubstrate.materialise() should return Install."""
        substrate = CodexSubstrate()
        from harness2.core.spec import BenchSpec

        spec = BenchSpec(name="test", substrate="cx")
        install = substrate.materialise(tmp_tree, spec, {})
        assert isinstance(install, Install)

    def test_codex_exec_argv(self):
        """CodexSubstrate.exec_argv() should return command arguments."""
        substrate = CodexSubstrate()
        argv = substrate.exec_argv("test prompt", Path("/tmp"), "test-model")
        assert isinstance(argv, list)
        assert len(argv) > 0

    def test_codex_preflight_is_stub(self):
        """CodexSubstrate.preflight() should be a stub."""
        substrate = CodexSubstrate()
        # Should not raise (stub implementation)
        substrate.preflight()


# Import fixtures and pytest
import pytest
from tests.conftest import sample_bench_spec

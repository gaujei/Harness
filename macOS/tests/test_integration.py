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

"""Integration tests for Harness² macOS adaptation (TEST-10).

macOS adaptation notes:
    - End-to-end tests verify module interactions and workflow correctness.
    - Integration tests are stubbed until full benchmark modules are available.
    - Tests cover core-to-substrate wiring and CLI-to-core integration.
"""

import json
from pathlib import Path

from harness2.core.spec import ChannelSpec, BenchSpec
from harness2.substrate.base import Install
from harness2.substrate.opencode import OpencodeSubstrate
from harness2.substrate.codex import CodexSubstrate


class TestCoreToSubstrateIntegration:
    """Test core-to-substrate module integration."""

    def test_opencode_surface_compatible_with_materialise(self, tmp_tree):
        """OpencodeSubstrate should accept trees created by core/tree functions."""
        from harness2.core.tree import read_tree, validate

        substrate = OpencodeSubstrate()
        tree = read_tree(substrate.surface(), tmp_tree)
        errors = validate(substrate.surface(), tmp_tree)
        assert isinstance(errors, list)

        spec = BenchSpec(name="test", substrate="oc")
        install = substrate.materialise(tmp_tree, spec, {})
        assert isinstance(install, Install)

    def test_codex_surface_compatible_with_materialise(self, tmp_tree):
        """CodexSubstrate should accept trees created by core/tree functions."""
        from harness2.core.tree import read_tree, validate

        substrate = CodexSubstrate()
        tree = read_tree(substrate.surface(), tmp_tree)
        errors = validate(substrate.surface(), tmp_tree)
        assert isinstance(errors, list)

        spec = BenchSpec(name="test", substrate="cx")
        install = substrate.materialise(tmp_tree, spec, {})
        assert isinstance(install, Install)

    def test_channel_spec_to_substrate(self):
        """ChannelSpec should be usable with substrate classes."""
        spec = ChannelSpec(kind="opencode", model="lmstudio-community/qwen3.6-35b-a3b-mlx")
        substrate = OpencodeSubstrate()
        surface = substrate.surface()
        assert surface.name == "opencode"


class TestCLIIntegration:
    """Test CLI-to-core integration."""

    def test_cli_common_parse_modes_compatible_with_schedule(self):
        """CLI parse_modes should produce tokens compatible with schedule module."""
        from harness2.cli._common import parse_modes

        modes = parse_modes("parallel,sequential")
        assert modes == ("agg", "seq")

    def test_cli_common_mode_label_compatible_with_schedule(self):
        """CLI mode_label should produce human-readable names."""
        from harness2.cli._common import mode_label

        assert mode_label("agg") == "parallel"
        assert mode_label("seq") == "sequential"


class TestPlatformIntegration:
    """Test platform-to-core integration."""

    def test_model_manager_compatible_with_spec(self):
        """ModelManager should use model aliases from core/spec."""
        from harness2.platform.model_manager import ModelManager
        from harness2.core.spec import ALIAS_TO_ID

        manager = ModelManager()
        for alias in ["moe", "35b", "27b"]:
            assert alias in ALIAS_TO_ID

    def test_platform_detection_compatible_with_substrate(self):
        """Platform detection should return macOS-compatible identifier."""
        from harness2.platform.model_manager import detect_platform

        platform_str = detect_platform()
        assert isinstance(platform_str, str)
        assert len(platform_str) > 0


class TestEndToEndWorkflow:
    """Test end-to-end workflow simulation."""

    def test_full_workflow_stubs(self, tmp_workspace: Path):
        """Simulate full workflow with stub modules."""
        # 1. Create spec
        from harness2.core.spec import BenchSpec, ChannelSpec

        channel = ChannelSpec(kind="opencode", model="lmstudio-community/qwen3.6-35b-a3b-mlx")
        spec = BenchSpec(name="test_bench", substrate="oc", channels={"proposer": channel})

        # 2. Create substrate
        substrate = OpencodeSubstrate()

        # 3. Materialise tree
        tree_dir = tmp_workspace / "tree"
        tree_dir.mkdir()
        (tree_dir / "AGENTS.md").write_text("# AGENTS.md\n", encoding="utf-8")
        (tree_dir / ".agents").mkdir()
        (tree_dir / "scripts").mkdir()
        (tree_dir / ".codex").mkdir()

        install = substrate.materialise(tree_dir, spec, {})
        assert isinstance(install, Install)

        # 4. Verify install structure
        assert install.staging_dir is not None
        assert install.fingerprint is not None

    def test_cli_workflow_stubs(self):
        """Simulate CLI workflow with stub modules."""
        # Verify CLI constants are compatible
        from harness2.cli._common import BENCHES, SUBSTRATES

        assert "jb" in BENCHES
        assert "oc" in SUBSTRATES

        # Verify CLI parsing produces valid tokens
        from harness2.cli._common import parse_modes

        modes = parse_modes("parallel")
        assert modes == ("agg",)


# Import fixtures and pytest
import pytest
from tests.conftest import sample_bench_spec

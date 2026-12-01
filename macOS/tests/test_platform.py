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

"""Tests for platform/ modules (TEST-02).

macOS adaptation notes:
    - Tests cover model_manager.py (model switching, status, unload).
    - Tests verify environment detection and model alias resolution.
"""

import os
from pathlib import Path

from harness2.platform.model_manager import (
    ModelManager,
    detect_platform,
    get_model_status,
    list_available_models,
    switch_model,
    unload_models,
)


class TestDetectPlatform:
    """Test platform detection logic."""

    def test_detect_platform_returns_string(self):
        """Platform detection should return a string identifier."""
        platform_str = detect_platform()
        assert isinstance(platform_str, str)
        assert len(platform_str) > 0

    def test_detect_platform_contains_macos(self):
        """Platform detection should indicate macOS."""
        platform_str = detect_platform()
        assert "macos" in platform_str.lower() or "darwin" in platform_str.lower()


class TestModelManager:
    """Test ModelManager class."""

    def test_init_default_model(self):
        """ModelManager should initialize with default model."""
        manager = ModelManager()
        assert manager.current_model is not None

    def test_init_with_custom_model(self):
        """ModelManager should accept custom model alias."""
        manager = ModelManager(model_alias="35b")
        assert manager.current_model == "lmstudio-community/qwen3.6-35b-a3b-mlx"

    def test_init_with_invalid_alias(self):
        """ModelManager should raise ValueError for invalid alias."""
        with pytest.raises(ValueError):
            ModelManager(model_alias="invalid_alias")

    def test_status_returns_dict(self):
        """ModelManager.status() should return a dictionary."""
        manager = ModelManager()
        status = manager.status()
        assert isinstance(status, dict)
        assert "model" in status
        assert "status" in status

    def test_switch_model(self, tmp_workspace: Path):
        """ModelManager.switch() should update current model."""
        manager = ModelManager()
        result = manager.switch("27b", workspace=tmp_workspace)
        assert result is True

    def test_switch_invalid_model(self, tmp_workspace: Path):
        """ModelManager.switch() should raise ValueError for invalid alias."""
        manager = ModelManager()
        with pytest.raises(ValueError):
            manager.switch("invalid_alias", workspace=tmp_workspace)

    def test_unload_models(self, tmp_workspace: Path):
        """ModelManager.unload() should unload all models."""
        manager = ModelManager()
        result = manager.unload(workspace=tmp_workspace)
        assert result is True


class TestModelManagementFunctions:
    """Test standalone model management functions."""

    def test_list_available_models_returns_list(self):
        """list_available_models() should return a list."""
        models = list_available_models()
        assert isinstance(models, list)

    def test_get_model_status_returns_dict(self):
        """get_model_status() should return a dictionary."""
        status = get_model_status("lmstudio-community/qwen3.6-35b-a3b-mlx")
        assert isinstance(status, dict)

    def test_switch_model_function(self, tmp_workspace: Path):
        """switch_model() should switch to specified model."""
        result = switch_model("35b", workspace=tmp_workspace)
        assert result is True

    def test_unload_models_function(self, tmp_workspace: Path):
        """unload_models() should unload all models."""
        result = unload_models(workspace=tmp_workspace)
        assert result is True


# Import pytest for pytest.raises
import pytest

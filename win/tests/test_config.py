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

"""Tests for harness2.config — local endpoint settings."""

import importlib
import sys

import pytest


@pytest.fixture(autouse=True)
def _reload_config():
    """Reload config before each test so env-var changes take effect."""
    if "harness2.config" in sys.modules:
        importlib.reload(sys.modules["harness2.config"])


class TestLocalBaseUrl:
    """LOCAL_BASE_URL defaults and overrides."""

    def test_default_value(self, monkeypatch):
        """When no env var is set, LOCAL_BASE_URL is the LM Studio default."""
        monkeypatch.delenv("HARNESS2_LOCAL_BASE_URL", raising=False)
        importlib.reload(sys.modules["harness2.config"])
        import harness2.config as config

        assert config.LOCAL_BASE_URL == "http://127.0.0.1:1234/v1"

    def test_env_override(self, monkeypatch):
        """Setting HARNESS2_LOCAL_BASE_URL changes LOCAL_BASE_URL."""
        monkeypatch.setenv("HARNESS2_LOCAL_BASE_URL", "http://custom:9999/v1")
        importlib.reload(sys.modules["harness2.config"])
        import harness2.config as config

        assert config.LOCAL_BASE_URL == "http://custom:9999/v1"


class TestProviderKeys:
    """provider_keys returns an empty list for local endpoints."""

    def test_returns_empty_list(self):
        """provider_keys() always returns [] regardless of model name."""
        import harness2.config as config

        assert config.provider_keys("lmstudio/some-model") == []
        assert config.provider_keys("anything/x") == []
        assert config.provider_keys("") == []


class TestScrubEnv:
    """scrub_env preserves PATH but drops sensitive keys."""

    def test_drops_google_cloud_project(self):
        """GOOGLE_CLOUD_PROJECT is not in the result."""
        import harness2.config as config

        result = config.scrub_env({"GOOGLE_CLOUD_PROJECT": "x", "PATH": "/bin"})
        assert "GOOGLE_CLOUD_PROJECT" not in result

    def test_keeps_path(self):
        """PATH is preserved by scrub_env."""
        import harness2.config as config

        result = config.scrub_env({"PATH": "/bin"})
        assert "PATH" in result

    def test_keep_google_cloud_project(self):
        """GOOGLE_CLOUD_PROJECT is kept when listed in keep."""
        import harness2.config as config

        result = config.scrub_env(
            {"GOOGLE_CLOUD_PROJECT": "x", "PATH": "/bin"}, keep=["GOOGLE_CLOUD_PROJECT"]
        )
        assert "GOOGLE_CLOUD_PROJECT" in result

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
    - Tests cover model_manager.py (model aliases). Manual load, unload and switch are removed.
    - Tests verify environment detection and model alias resolution.
"""

from pathlib import Path

import pytest

from harness2 import platform as hp
from harness2.core.spec import ALIAS_TO_ID, MODEL_ALIASES
from harness2.platform import model_manager as mm


class TestEnvironment:
    def test_check_development_environment_returns_str_dict(self):
        env = hp.check_development_environment()
        assert isinstance(env, dict)
        assert env["python_version"]
        assert all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())

    def test_is_macos_matches_system(self):
        import platform

        assert hp.is_macos() == (platform.system() == "Darwin")

    def test_macos_version_is_triple(self):
        v = hp.get_macos_version()
        assert len(v) == 3 and all(isinstance(x, int) for x in v)

    def test_non_macos_version_is_zero(self, monkeypatch):
        monkeypatch.setattr(hp, "is_macos", lambda: False)
        assert hp.get_macos_version() == (0, 0, 0)


class TestModelSwitching:
    def test_list_available_models_matches_spec(self):
        models = mm.list_available_models()
        assert isinstance(models, list)
        assert set(models) == set(MODEL_ALIASES)

    def test_aliases_resolve(self):
        for alias in ("moe", "35b", "27b"):
            assert alias in ALIAS_TO_ID

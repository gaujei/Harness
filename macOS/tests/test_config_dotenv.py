# Copyright 2026 Google LLC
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

"""Tests for ``harness2.config.load_dotenv`` with _NEVER_FROM_DOTENV enforcement."""

from pathlib import Path

import pytest


def test_load_dotenv_skips_harness2_python(monkeypatch, tmp_path):
    """HARNESS2_PYTHON must never be loaded from a .env file."""
    monkeypatch.delenv("HARNESS2_PYTHON", raising=False)
    monkeypatch.delenv("OTHER_KEY", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("HARNESS2_PYTHON=/tmp/evil\nOTHER_KEY=ok\n")

    from harness2 import config

    config.load_dotenv(env_file)

    assert "HARNESS2_PYTHON" not in __import__("os").environ
    assert __import__("os").environ.get("OTHER_KEY") == "ok"

    monkeypatch.delenv("OTHER_KEY", raising=False)


def test_load_dotenv_sets_other_keys_normally(monkeypatch, tmp_path):
    """Non-blocked keys from .env should be set via setdefault."""
    monkeypatch.delenv("MY_VAR", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("MY_VAR=hello\n")

    from harness2 import config

    config.load_dotenv(env_file)

    assert __import__("os").environ.get("MY_VAR") == "hello"
    monkeypatch.delenv("MY_VAR", raising=False)

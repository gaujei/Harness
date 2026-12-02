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

"""Permission boundary for OpenCode sessions run by the proposer.

Verified 2026-12-03 against the Homebrew OpenCode v2.4.1 with `--auto`:

- The `OPENCODE_PERMISSION` environment variable is NOT honored: with it set, the model still
  wrote outside the working directory and ran shell commands there.
- A `permission` block inside `OPENCODE_CONFIG_CONTENT` IS honored. With
  `{"edit":"allow","bash":"deny","external_directory":{"*":"deny","<cwd>/**":"allow"}}`:
  writes inside the working directory succeed, writes outside are blocked, and shell commands
  are rejected.

Proposer sessions only need to read and edit files inside their working directory, so shell
access is denied for them. Rollouts that must execute code are not proposer sessions.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

SCHEMA_URL = "https://opencode.ai/config.json"


def permission_block(cwd: Path | str) -> dict:
    """The OpenCode `permission` block that confines a session to `cwd`."""
    root = str(Path(cwd).resolve())
    return {
        "edit": "allow",
        "bash": "deny",
        "external_directory": {"*": "deny", root: "allow", f"{root}/**": "allow"},
    }


def provider_block(base_url: str, model_ids: Iterable[str]) -> dict:
    """The OpenCode `provider` block that points OpenCode at an OpenAI-compatible endpoint."""
    ids = list(model_ids)
    if not ids:
        raise ValueError("at least one model id is required")
    return {
        "lmstudio": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "LM Studio (local)",
            "options": {"baseURL": base_url},
            "models": {mid: {"name": mid} for mid in ids},
        }
    }


def sandbox_config(cwd: Path | str, base_url: str, model_ids: Iterable[str]) -> str:
    """The full `OPENCODE_CONFIG_CONTENT` value for one proposer session."""
    return json.dumps(
        {
            "$schema": SCHEMA_URL,
            "provider": provider_block(base_url, model_ids),
            "permission": permission_block(cwd),
        }
    )

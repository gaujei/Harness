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
import os
from collections.abc import Iterable
from pathlib import Path

SCHEMA_URL = "https://opencode.ai/config.json"


def permission_block(cwd: Path | str) -> dict:
    """The OpenCode `permission` block that confines a session to `cwd`."""
    root = str(Path(cwd).resolve())
    return {
        "edit": "allow",
        "bash": "deny",
        # Web access is a read of the outside world: deny it too (not the write boundary).
        "webfetch": "deny",
        "websearch": "deny",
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


# ---------------------------------------------------------------------------
# OS-level write boundary (macOS `sandbox-exec`).
#
# The OpenCode permission block above is not enough on its own: a proposer session was able
# to write to the parent of its working directory with an absolute path (2026-12-03). The
# Seatbelt profile below is enforced by the kernel, so it also covers shell commands and any
# path the model chooses. Verified 2026-12-03: writes inside the working directory succeed;
# writes outside it and to its parent fail with "Operation not permitted"; OpenCode still runs.
# ---------------------------------------------------------------------------

SANDBOX_EXEC = "/usr/bin/sandbox-exec"


class SandboxUnavailable(RuntimeError):
    """Raised instead of running an OpenCode session without the OS-level boundary."""


def os_profile(work: Path | str) -> str:
    """Seatbelt profile: deny all file writes except under `work` and a few device nodes."""
    root = str(Path(work).resolve())
    return (
        "(version 1)\n"
        "(allow default)\n"
        "(deny file-write*)\n"
        f'(allow file-write* (subpath "{root}"))\n'
        '(allow file-write* (literal "/dev/null") (literal "/dev/tty") '
        '(literal "/dev/dtracehelper"))\n'
    )


def os_wrap_argv(argv: list[str], work: Path | str) -> list[str]:
    """Prefix `argv` with `sandbox-exec -p <profile>`. Refuses if sandbox-exec is missing."""
    if not Path(SANDBOX_EXEC).is_file():
        raise SandboxUnavailable(
            f"{SANDBOX_EXEC} not found; refusing to run an OpenCode session without the "
            "OS-level write boundary"
        )
    return [SANDBOX_EXEC, "-p", os_profile(work), *argv]


def os_env(env: dict[str, str], work: Path | str) -> dict[str, str]:
    """Point TMPDIR inside `work`: the sandbox allows writes only there, and OpenCode needs a
    temp directory."""
    tmp = Path(work) / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    out = dict(env)
    out["TMPDIR"] = str(tmp)
    return out


def wrap_solver(argv: list[str], work: Path | str) -> tuple[list[str], dict[str, str]]:
    """Wrap a solver launch (OpenCode or codex, via a benchmark runner) in the OS write boundary.

    Returns the sandboxed argv and an environment whose TMPDIR is inside `work`. Raises
    SandboxUnavailable when sandbox-exec is missing, so the solver never runs unconfined.
    """
    return os_wrap_argv(argv, work), os_env(dict(os.environ), work)

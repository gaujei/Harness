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

"""Deployment settings and dependency versions. Shell values override .env."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path

PKG = Path(__file__).resolve().parent
ROOT = PKG.parent if (PKG.parent / "pyproject.toml").is_file() else Path.cwd()
THIRD_PARTY = ROOT / "third_party"
# The interpreter override must come from the launch environment, never from a working-directory file.
_NEVER_FROM_DOTENV = frozenset({"HARNESS2_PYTHON"})
# Version of the JSON files the sweep writes for other processes (sweep.json, summary.json).
# Bump it when a key is renamed or its meaning changes; readers must refuse unknown versions.
JSON_SCHEMA_VERSION = 1
DEPENDENCIES = ROOT / "dependencies"


class ConfigError(RuntimeError):
    """A required deployment value is missing; the message carries the remediation."""


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load KEY=VALUE lines from `path` into os.environ with setdefault."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, _, value = line.partition("=")
        key = key.strip()
        if not key or not all(c.isalnum() or c == "_" for c in key):
            continue
        if key in _NEVER_FROM_DOTENV:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        os.environ.setdefault(key, value)


load_dotenv()


def env(name: str, default=None):
    """Env override where a set-but-empty variable is the same as an unset one."""
    return os.environ.get(name) or default


def require(name: str, *, needed_by: str) -> str:
    """The value of `name`, or ConfigError when it is unset/empty."""
    v = env(name)
    if not v:
        raise ConfigError(
            f"{name} is required for {needed_by}; set it in .env or the shell"
        )
    return str(v)


SOLVER_MODEL_OC = env("HARNESS2_SOLVER_MODEL", "")
SOLVER_MODEL_CX = env(
    "HARNESS2_CODEX_MODEL", SOLVER_MODEL_OC.split("/", 1)[-1] if SOLVER_MODEL_OC else ""
)
IMPROVER_MODEL = env("HARNESS2_IMPROVER_MODEL", SOLVER_MODEL_OC)
JUDGE_MODEL = env("HARNESS2_JUDGE_MODEL", "")

DEPENDENCY_PINS = {
    "job-bench-eval": "fa03a17f9ff662f136798a2e4e10011c3aa00fd0",
    "workbuddy-bench": "b516950be5b56eb3be406c2f76ee1c5111dcb57f",
    "harvey-labs": "b58a28ae9fde5ee4b810e53b4fd0a1915325a35d",
    "opencode": "23fb5e0516c99ac04a1aa46c193efda2e1b9bb24",
}


def jb_repo() -> Path:
    """Return path to job-bench-eval dependency."""
    return DEPENDENCIES / "job-bench-eval"


def wb_repo() -> Path:
    """Return path to workbuddy-bench dependency."""
    return DEPENDENCIES / "workbuddy-bench"


def lab_repo() -> Path:
    """Return path to harvey-labs dependency."""
    return DEPENDENCIES / "harvey-labs"


CODEX_VERSION = env("HARNESS2_CODEX_VERSION", "0.144.6")
LAB_PYTHON = (
    lab_repo() / ".venv" / "bin" / "python" if lab_repo().is_dir() else Path(sys.executable)
)
WB_RENDER_PY = sys.executable

DEFAULT_PROPOSER_CHANNEL = "opencode"
PROPOSER_MODEL_BY_CHANNEL = {"opencode": IMPROVER_MODEL, "claude_cli": IMPROVER_MODEL}
PHASE_WIDTH = 2
TRANSPORT_ATTEMPTS = 2
PROPOSER_CONCURRENCY = 2

# Local endpoint settings (overridable via environment variables)
LOCAL_BASE_URL = env("HARNESS2_LOCAL_BASE_URL", "http://127.0.0.1:1234/v1")
# The judge's OpenAI-compatible endpoint; the local one unless set.
JUDGE_BASE_URL = env("HARNESS2_JUDGE_BASE_URL", LOCAL_BASE_URL)
JUDGE_API_KEY = env("HARNESS2_JUDGE_API_KEY", "")
JB_JUDGE_REASONING_EFFORT = "low"
OPENCODE_BIN = env("HARNESS2_OPENCODE_BIN", "") or shutil.which("opencode") or "opencode"


def jb_judge_python() -> Path:
    """The Python that runs JobBench's judge; it needs the judge's dependencies."""
    return Path(env("HARNESS2_JB_JUDGE_PYTHON", "") or jb_repo() / ".venv" / "bin" / "python")


def jb_solver_venv() -> Path:
    """A virtualenv of document libraries the JobBench solver may use, if it exists.

    The place is fixed: the solver can read all of it, so it must not be pointed elsewhere.
    """
    return DEPENDENCIES / "jb-solver-venv"


def provider_keys(model: str) -> list[str]:
    """Return an empty list: local endpoints do not need vendor API keys."""
    return []


def validate_models(*, judge: bool = False) -> None:
    """Validate that required models are configured."""
    if judge:
        require("HARNESS2_JUDGE_MODEL", needed_by="benchmark judging")


SCRUB_ENV = frozenset(
    {
        "HARNESS2_JUDGE_API_KEY",
        "HARNESS2_BRIDGE_KEY",
        "HARNESS2_CODEX_API_KEY",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GITHUB_TOKEN",
        "GH_TOKEN",
    }
)


def scrub_env(
    base_env: Mapping[str, str] | None = None, *, keep: Iterable[str] = ()
) -> dict[str, str]:
    """Return a copy of `base_env` with runner and host secrets removed.

    In addition to the names in ``SCRUB_ENV``, keys whose names start with
    ``GOOGLE_`` or ``ANTHROPIC_`` are dropped unless they appear in ``keep``.
    """
    src = os.environ if base_env is None else base_env
    keep_set = set(keep)
    return {
        k: v
        for k, v in src.items()
        if k in keep_set
        or (k not in SCRUB_ENV and not (k.startswith("GOOGLE_") or k.startswith("ANTHROPIC_")))
    }

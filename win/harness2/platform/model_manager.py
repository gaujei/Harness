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

"""Local model management for Windows: LM Studio (lms) and Ollama.

Calls the two backend CLIs directly (no helper script, no shell):
    - LM Studio: ``lms ps`` / ``lms load <key>`` / ``lms unload --all``
    - Ollama:    ``ollama ps`` / ``ollama run <model> ""`` / ``ollama stop <model>``

A backend that is not installed is reported as "not installed"; the other
backend keeps working.

Supported model aliases:
    - `moe` / `35b`: Qwen3.6 35B-A3B GGUF (LM Studio, default)
    - `27b`: Qwen3.8 27B GGUF (LM Studio, dense)
    - `o64` / `ollama`: Qwen3.6 35B-A3B Q4_K_M (Ollama)
    - `off`: unload all models from both backends
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

STATUS_TIMEOUT = 30
UNLOAD_TIMEOUT = 60
LOAD_TIMEOUT = 600
MAX_OUTPUT_CHARS = 1_000_000
MAX_NAME_CHARS = 200
MAX_SUMMARY_CHARS = 200

LMS_NOT_INSTALLED = "LM Studio（lms）未安裝"
OLLAMA_NOT_INSTALLED = "Ollama 未安裝"
NONE_INSTALLED = "未安裝：找不到 lms，也找不到 ollama"

_OFF = "off"
_HEADER_WORDS = frozenset({"NAME", "IDENTIFIER", "MODEL"})

# alias -> (backend, model key). Keys are passed to the backend as list items, never through a shell.
_ALIASES: dict[str, tuple[str, str]] = {
    "moe": ("lms", "lmstudio-community/Qwen3.6-35B-A3B-GGUF"),
    "35b": ("lms", "lmstudio-community/Qwen3.6-35B-A3B-GGUF"),
    "27b": ("lms", "lmstudio-community/Qwen3.8-27B-GGUF"),
    "o64": ("ollama", "hf.co/lmstudio-community/Qwen3.6-35B-A3B-GGUF:Q4_K_M"),
    "ollama": ("ollama", "hf.co/lmstudio-community/Qwen3.6-35B-A3B-GGUF:Q4_K_M"),
}


@dataclass
class ModelInfo:
    """Information about a loaded model."""
    name: str
    provider: str  # "lmstudio" or "ollama"
    size_mb: int = 0
    context_length: int = 65536


@dataclass
class ModelStatus:
    """Current model loading status for both providers.

    ``llm_path`` is the first backend executable found (lms, then ollama);
    None when neither is installed.
    """
    lmstudio_models: list[ModelInfo] = field(default_factory=list)
    ollama_models: list[ModelInfo] = field(default_factory=list)
    llm_path: Optional[Path] = None
    lms_path: Optional[Path] = None
    ollama_path: Optional[Path] = None

    @property
    def has_models(self) -> bool:
        return len(self.lmstudio_models) > 0 or len(self.ollama_models) > 0

    @property
    def total_loaded(self) -> int:
        return len(self.lmstudio_models) + len(self.ollama_models)


def _detect_lms() -> Optional[Path]:
    candidate = Path.home() / ".lmstudio" / "bin" / "lms.exe"
    return candidate if candidate.is_file() else None


def _detect_ollama() -> Optional[Path]:
    found = shutil.which("ollama")
    if found:
        return Path(found)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidate = Path(local) / "Programs" / "Ollama" / "ollama.exe"
        if candidate.is_file():
            return candidate
    return None


LMS_PATH: Optional[Path] = _detect_lms()
OLLAMA_PATH: Optional[Path] = _detect_ollama()


def _run(exe: Path, args: list[str], timeout: int) -> Optional[subprocess.CompletedProcess[str]]:
    """Run one backend command. Returns None if it could not start or timed out."""
    try:
        return subprocess.run(
            [str(exe), *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            shell=False,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _summary(result: Optional[subprocess.CompletedProcess[str]]) -> str:
    """Short, single-line reason taken from a backend result."""
    if result is None:
        return "無法執行或逾時"
    text = (result.stderr or result.stdout or "")[: MAX_SUMMARY_CHARS * 5]
    line = " ".join(text.split())[:MAX_SUMMARY_CHARS]
    return line or f"結束碼 {result.returncode}"


def _parse_names(text: str) -> list[str]:
    """Pull the first column of each model row out of `ps`/`list` style output."""
    names: list[str] = []
    for raw in text[:MAX_OUTPUT_CHARS].splitlines():
        line = raw.strip()
        if not line or line.startswith(("-", "=")) or line.lower().startswith("no "):
            continue
        token = line.split()[0][:MAX_NAME_CHARS]
        if token.upper() in _HEADER_WORDS:
            continue
        names.append(token)
    return names


def get_status() -> ModelStatus:
    """Get currently loaded models from LM Studio and Ollama.

    A missing backend contributes no models; neither missing gives an empty status.
    """
    first = next((p for p in (LMS_PATH, OLLAMA_PATH) if p is not None), None)
    status = ModelStatus(llm_path=first, lms_path=LMS_PATH, ollama_path=OLLAMA_PATH)

    if LMS_PATH is not None:
        result = _run(LMS_PATH, ["ps"], STATUS_TIMEOUT)
        if result is not None and result.returncode == 0:
            status.lmstudio_models = [
                ModelInfo(name=n, provider="lmstudio") for n in _parse_names(result.stdout)
            ]

    if OLLAMA_PATH is not None:
        result = _run(OLLAMA_PATH, ["ps"], STATUS_TIMEOUT)
        if result is not None and result.returncode == 0:
            status.ollama_models = [
                ModelInfo(name=n, provider="ollama") for n in _parse_names(result.stdout)
            ]

    return status


def _unload_all_detail() -> tuple[bool, str]:
    """Unload from every installed backend. Returns (ok, reason)."""
    if LMS_PATH is None and OLLAMA_PATH is None:
        return False, NONE_INSTALLED

    problems: list[str] = []
    if LMS_PATH is not None:
        result = _run(LMS_PATH, ["unload", "--all"], UNLOAD_TIMEOUT)
        if result is None or result.returncode != 0:
            problems.append(f"lms 卸載失敗：{_summary(result)}")

    if OLLAMA_PATH is not None:
        listed = _run(OLLAMA_PATH, ["ps"], STATUS_TIMEOUT)
        if listed is None or listed.returncode != 0:
            problems.append(f"ollama 查詢失敗：{_summary(listed)}")
        else:
            for name in _parse_names(listed.stdout):
                stopped = _run(OLLAMA_PATH, ["stop", name], UNLOAD_TIMEOUT)
                if stopped is None or stopped.returncode != 0:
                    problems.append(f"ollama 卸載 {name} 失敗：{_summary(stopped)}")

    return (not problems), "; ".join(problems)


def unload_all() -> bool:
    """Unload all models from both LM Studio and Ollama.

    Returns True if every installed backend unloaded cleanly, False otherwise.
    """
    ok, _ = _unload_all_detail()
    return ok


def _load_detail(alias: str) -> tuple[bool, str]:
    """Load one alias. Returns (ok, reason)."""
    if alias == _OFF:
        return _unload_all_detail()
    if alias not in _ALIASES:
        return False, "未知別名"

    backend, key = _ALIASES[alias]
    if backend == "lms":
        if LMS_PATH is None:
            return False, LMS_NOT_INSTALLED
        result = _run(LMS_PATH, ["load", key], LOAD_TIMEOUT)
    else:
        if OLLAMA_PATH is None:
            return False, OLLAMA_NOT_INSTALLED
        result = _run(OLLAMA_PATH, ["run", key, ""], LOAD_TIMEOUT)

    if result is None or result.returncode != 0:
        return False, _summary(result)
    return True, ""


def load_model(alias: str) -> bool:
    """Load a model by its alias.

    Supported aliases: moe, 35b, 27b, o64, ollama. The alias `off` unloads everything.
    Returns True if successful, False otherwise.
    """
    ok, _ = _load_detail(alias)
    return ok


def list_available_models() -> list[str]:
    """List all available model aliases."""
    return ["moe", "35b", "27b", "o64", "ollama", "off"]


def switch_model(target_alias: str) -> tuple[bool, str]:
    """Switch to a specific model, unloading any currently loaded models first.

    Unknown aliases are rejected before any backend command runs.

    Args:
        target_alias: The model alias to load (e.g., 'moe', '27b', 'o64', 'off').

    Returns:
        A tuple of (success, message).
    """
    if target_alias != _OFF and target_alias not in _ALIASES:
        shown = target_alias[:40]
        return False, (
            f"未知別名 {shown!r}；可用別名：{', '.join(list_available_models())}"
        )

    if LMS_PATH is None and OLLAMA_PATH is None:
        return False, NONE_INSTALLED

    unload_ok, unload_detail = _unload_all_detail()
    if not unload_ok:
        return False, f"Failed to unload existing models: {unload_detail}"

    if target_alias == _OFF:
        return True, "All models unloaded"

    load_ok, load_detail = _load_detail(target_alias)
    if not load_ok:
        return False, f"Failed to load model: {target_alias} ({load_detail})"

    return True, f"Successfully switched to model: {target_alias}"


def check_llm_available() -> bool:
    """Return True if at least one backend (lms or ollama) is installed."""
    return LMS_PATH is not None or OLLAMA_PATH is not None


def lms_installed() -> bool:
    """Return True if LM Studio's `lms` executable was found."""
    return LMS_PATH is not None


def ollama_installed() -> bool:
    """Return True if the `ollama` executable was found."""
    return OLLAMA_PATH is not None

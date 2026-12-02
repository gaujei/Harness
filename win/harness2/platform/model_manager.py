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

"""Local model management for Windows: LM Studio and Ollama integration.

This module provides functions to manage local AI models through the
`llm` command-line tool, which handles switching between LM Studio
and Ollama models on Windows.

Supported model aliases:
    - `moe` / `35b`: Qwen3.6 35B-A3B GGUF (LM Studio, default)
    - `27b`: Qwen3.8 27B GGUF (LM Studio, dense)
    - `o64` / `ollama`: Qwen3.6 35B-GGUF-64K (Ollama)
    - `off`: Unload all models
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ModelInfo:
    """Information about a loaded model."""
    name: str
    provider: str  # "lmstudio" or "ollama"
    size_mb: int = 0
    context_length: int = 65536


@dataclass
class ModelStatus:
    """Current model loading status for both providers."""
    lmstudio_models: list[ModelInfo] = field(default_factory=list)
    ollama_models: list[ModelInfo] = field(default_factory=list)
    llm_path: Optional[Path] = None

    @property
    def has_models(self) -> bool:
        return len(self.lmstudio_models) > 0 or len(self.ollama_models) > 0

    @property
    def total_loaded(self) -> int:
        return len(self.lmstudio_models) + len(self.ollama_models)


LLM_PATH = Path.home() / ".local" / "bin" / "llm"


def _run_llm(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    """Run the `llm` command with given arguments."""
    return subprocess.run(
        [str(LLM_PATH)] + args,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def get_status() -> ModelStatus:
    """Get current model loading status from both LM Studio and Ollama.

    Returns a ModelStatus object with lists of loaded models from each provider.
    """
    status = ModelStatus(llm_path=LLM_PATH if LLM_PATH.exists() else None)
    if not status.llm_path:
        return status

    result = _run_llm(["status"])
    if result.returncode != 0:
        return status

    # Parse the status output to extract model information
    output = result.stdout
    current_provider = None

    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("---"):
            continue

        # Detect provider section
        if "LM Studio" in line or "lmstudio" in line.lower():
            current_provider = "lmstudio"
        elif "Ollama" in line or "ollama" in line.lower():
            current_provider = "ollama"
        elif current_provider and ("[loaded]" in line or "✓" in line):
            # Extract model name from the line
            model_name = line.replace("[loaded]", "").replace("✓", "").strip()
            if model_name:
                model_info = ModelInfo(
                    name=model_name,
                    provider=current_provider,
                )
                if current_provider == "lmstudio":
                    status.lmstudio_models.append(model_info)
                else:
                    status.ollama_models.append(model_info)

    return status


def unload_all() -> bool:
    """Unload all models from both LM Studio and Ollama.

    Returns True if successful, False otherwise.
    """
    result = _run_llm(["off"])
    return result.returncode == 0


def load_model(alias: str) -> bool:
    """Load a model by its alias.

    Supported aliases:
        - `moe` or `35b`: Qwen3.6 35B-A3B GGUF (LM Studio)
        - `27b`: Qwen3.8 27B GGUF (LM Studio)
        - `o64` or `ollama`: Qwen3.6 35B-GGUF-64K (Ollama)

    Returns True if successful, False otherwise.
    """
    result = _run_llm([alias])
    return result.returncode == 0


def list_available_models() -> list[str]:
    """List all available model aliases."""
    return ["moe", "35b", "27b", "o64", "ollama", "off"]


def switch_model(target_alias: str) -> tuple[bool, str]:
    """Switch to a specific model, unloading any currently loaded models first.

    This is the recommended way to switch models, as it ensures
    only one model is loaded at a time (important for memory-constrained systems).

    Args:
        target_alias: The model alias to load (e.g., 'moe', '27b', 'o64').

    Returns:
        A tuple of (success, message).
    """
    # First unload all models
    unload_success = unload_all()
    if not unload_success:
        return False, "Failed to unload existing models"

    # Then load the target model
    load_success = load_model(target_alias)
    if not load_success:
        return False, f"Failed to load model: {target_alias}"

    return True, f"Successfully switched to model: {target_alias}"


def check_llm_available() -> bool:
    """Check if the `llm` command is available."""
    return LLM_PATH.exists() and LLM_PATH.is_file()

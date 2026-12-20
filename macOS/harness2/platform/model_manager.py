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

"""List of available model aliases for Harness² on macOS.

Supported model aliases:
    - `moe` / `35b`: Qwen3.6 35B-A3B MLX (LM Studio, default)
    - `27b`: Qwen3.8 27B MLX (LM Studio, dense)
    - `o64` / `ollama`: Qwen3.6 35B-MLX-64K (Ollama)
    - `off`: Unload all models
"""

from __future__ import annotations


def list_available_models() -> list[str]:
    """List all available model aliases."""
    return ["moe", "35b", "27b", "o64", "ollama", "off"]

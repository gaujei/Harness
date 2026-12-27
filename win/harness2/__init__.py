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

"""Harness² Windows Adaptation: Platform-specific modules for Windows development.

This package provides Windows-native adaptations of the upstream Harness²
core functionality, including:

- Platform detection and environment configuration
- Windows-specific file system operations
- Native UI integration hooks (Swift bridge)
- Local model management integration (LM Studio / Ollama)
"""

from __future__ import annotations

__version__ = "0.1.1"
__all__ = [
    "cli",
    "platform",
    "core",
    "substrate",
]

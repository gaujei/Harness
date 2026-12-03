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

"""Serve a Responses-API endpoint for the Codex executor.

Upstream served this from Vertex AI (upstream-only); the Windows port has no Vertex path.

Windows adaptation notes:
    - Stub module: full bridge integration requires the upstream Google Cloud Vertex AI
      setup (upstream-only, not supported on Windows) and substrate adapters (CodexSubstrate).
    - CLI argument parsing is preserved; actual bridging raises NotImplementedError.
"""

from __future__ import annotations

import argparse


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--model",
        default="codex",
        help="model ID to serve (upstream Vertex model IDs are not supported on Windows)",
    )
    p.add_argument(
        "--host",
        default="127.0.0.1",
        help="interface to bind; use 0.0.0.0 so WorkBuddy containers can reach it",
    )
    p.add_argument("--port", type=int, default=0, help="default: the saved port, else a free one")
    args = p.parse_args(argv)
    print(
        "Stub: bridge not yet portable on Windows; the upstream Google Cloud Vertex AI setup "
        "(upstream-only, not supported) and CodexSubstrate adapter are required."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

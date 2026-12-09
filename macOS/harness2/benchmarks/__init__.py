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

"""Benchmark task discovery, execution, and grading.

macOS adaptation notes (BENCH-B, simplified port):
    - Supported path: `demo.DemoAdapter`, a self-contained ledger task.
    - jobbench, lab and workbuddy are upstream-only: they need the upstream `dataset/`
      tree, which this repo does not ship. They import cleanly but are not run on macOS.
    - tasks.py and wb_render.py are kept as-is; jb_opencode_runner.py was rewritten for macOS.
"""

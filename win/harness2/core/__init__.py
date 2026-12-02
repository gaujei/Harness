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

"""Substrate- and benchmark-independent method code.

Windows adaptation notes:
    - All core modules ported from upstream (Google LLC):
      spec.py (CORE-SPEC-01), tree.py (CORE-TREE-01~03),
      ledger.py (CORE-LEDGER-01), runmark.py (CORE-RUNMARK-01),
      prompts.py (CORE-PROMPTS-01~03), context.py (CORE-CONTEXT-01~03),
      library.py (CORE-LIBRARY-01), proposer.py (CORE-PROPOSER-01, 03),
      judge.py (CORE-JUDGE-01), selection.py (CORE-SELECTION-01),
      schedule.py (CORE-SCHEDULE-01, 02), recursion.py (CORE-RECURSION-01),
      report.py (CORE-REPORT-01).
    - Per-task harness adaptation over a c1..c8 component tree, two recursion modes at an identical
budget, blind answer-free selection, and a per-domain experience library.
"""

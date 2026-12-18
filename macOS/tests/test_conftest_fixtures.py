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

"""The shared sample fixtures must build real objects (ported from the Windows port, D-7)."""


from harness2.core.ledger import Ledger
from harness2.core.report import render
from harness2.core.runmark import is_complete


def test_sample_runmark_is_complete_marker(sample_runmark, tmp_path):
    assert sample_runmark["run_id"] == "run-001"
    assert sample_runmark["version"] == 1
    assert is_complete(tmp_path)


def test_sample_ledger_entry_counts_as_rollout(sample_ledger_entry):
    ledger = Ledger("agg", "t", 1)
    ledger.entries.append(sample_ledger_entry)
    assert ledger.R == 1


def test_sample_judged_row_is_graded(sample_judged_row):
    assert sample_judged_row.graded
    assert sample_judged_row.frac == 1.0


def test_sample_summary_renders(sample_summary):
    output = render([sample_summary])
    assert "score 100.00%" in output


def test_sample_runmark_isolated_per_test(sample_runmark, tmp_path):
    assert sample_runmark["run_id"] == "run-001"
    assert is_complete(tmp_path)

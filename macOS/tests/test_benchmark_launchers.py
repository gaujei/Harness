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

"""Benchmark launchers fail loudly until their solver runner exists; they never report success."""

from __future__ import annotations

import pytest

from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.benchmarks.lab import LabAdapter
from harness2.benchmarks.workbuddy import WorkBuddyAdapter
from harness2.substrate.base import Install, RunRequest


@pytest.mark.parametrize("adapter_cls", [JobBenchAdapter, LabAdapter, WorkBuddyAdapter])
def test_launcher_is_callable_and_reports_not_implemented(adapter_cls, tmp_path):
    install = Install(staging_dir=tmp_path, fingerprint="fp")
    launcher = adapter_cls(dataset_root=tmp_path).create_launcher(install)
    request = RunRequest(task_ref="t1", run_ids=("r1",), timeout=30)
    with pytest.raises(RuntimeError, match="not implemented"):
        launcher(request, install)

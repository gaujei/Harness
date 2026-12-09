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

"""JobBench adapter: task ids, domain, prompt and inputs from the upstream layout."""

from __future__ import annotations

import pytest

from harness2.benchmarks.jobbench import JobBenchAdapter


@pytest.fixture
def dataset(tmp_path):
    root = tmp_path / "main"
    folder = root / "civil_engineers" / "task1" / "task_folder"
    folder.mkdir(parents=True)
    (folder / "TASK_INSTRUCTIONS.txt").write_text("Estimate the culvert.", encoding="utf-8")
    (folder / "data.csv").write_text("a,b\n", encoding="utf-8")
    return root


def test_tasks_are_profession_task_ids(dataset):
    assert JobBenchAdapter(dataset).tasks() == ["civil_engineers/task1"]


def test_domain_is_profession(dataset):
    assert JobBenchAdapter(dataset).domain_of("civil_engineers/task1") == "civil_engineers"


def test_prompt_is_task_instructions(dataset):
    adapter = JobBenchAdapter(dataset)
    assert adapter.task_prompt("civil_engineers/task1") == "Estimate the culvert."


def test_task_files_is_the_task_folder(dataset):
    folder = JobBenchAdapter(dataset).task_files("civil_engineers/task1")
    assert (folder / "data.csv").is_file()


@pytest.mark.parametrize("bad", ["civil_engineers", "civil_engineers/", "../x/task1", "a/b/c"])
def test_malformed_task_id_is_rejected(dataset, bad):
    with pytest.raises(ValueError):
        JobBenchAdapter(dataset).task_prompt(bad)


def test_missing_task_folder_is_an_error(dataset):
    with pytest.raises(FileNotFoundError):
        JobBenchAdapter(dataset).task_prompt("civil_engineers/task9")

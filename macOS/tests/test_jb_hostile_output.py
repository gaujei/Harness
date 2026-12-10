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

"""Whatever a solver leaves behind, reading it must not crash or stall the host."""

import json
import os

import pytest

from harness2.benchmarks import jobbench
from harness2.benchmarks.jobbench import JobBenchAdapter


@pytest.fixture
def adapter(tmp_path):
    return JobBenchAdapter(tmp_path / "dataset", runs_root=tmp_path / "runs", model="lmstudio/m")


@pytest.fixture
def run(tmp_path):
    (tmp_path / "run" / "work" / "deliverable").mkdir(parents=True)
    return tmp_path / "run"


@pytest.mark.parametrize(
    "line",
    [
        '{"error": {"data": "boom"}}',
        '{"type": "tool", "part": {"type": "tool", "toolInvocation": "boom"}}',
        '{"type": "tool", "part": {"type": ["unhashable"]}}',
        '{"a": ' * 100_000 + "1" + "}" * 100_000,
        "{not json",
    ],
    ids=["error-data-string", "invocation-string", "type-list", "deep", "broken"],
)
def test_hostile_event_does_not_hide_the_rest(adapter, run, line):
    good = json.dumps({"type": "text", "part": {"type": "text", "text": "still here"}})
    (run / "stream.jsonl").write_text(f"{line}\n{good}\n", encoding="utf-8")
    assert "still here" in adapter.trajectory(run, obs_trunc=1000)


def test_unreadable_file_is_described(adapter, run):
    root = run / "work" / "deliverable"
    (root / "locked.txt").write_text("x", encoding="utf-8")
    (root / "locked.txt").chmod(0)
    (root / "ok.txt").write_text("fine", encoding="utf-8")
    files = adapter.deliverable_files(run)
    assert files["ok.txt"] == "fine"
    assert files["locked.txt"].startswith("(unreadable file")


@pytest.mark.parametrize("locked,mode", [("work", 0), ("work/deliverable", 0o600)])
def test_unreadable_directory_means_nothing_delivered(adapter, run, locked, mode):
    (run / "work" / "deliverable" / "a.txt").write_text("x", encoding="utf-8")
    (run / locked).chmod(mode)
    try:
        assert not adapter.delivered(run)
        assert adapter.deliverable_files(run) == {}
    finally:
        (run / locked).chmod(0o755)


def test_a_pipe_in_place_of_a_file_does_not_block(adapter, run, monkeypatch):
    root = run / "work" / "deliverable"
    os.mkfifo(root / "pipe")
    # As if the file was swapped for a pipe after it had been listed.
    monkeypatch.setattr(jobbench, "_deliverables", lambda _: [root / "pipe"])
    assert adapter.deliverable_files(run)["pipe"].startswith("(unreadable file")


def test_very_long_nested_name_is_shortened(adapter, run):
    folder = run / "work" / "deliverable"
    for _ in range(4):
        folder = folder / ("d" * 100)
        folder.mkdir()
    (folder / "a.txt").write_text("x", encoding="utf-8")
    (name,) = adapter.deliverable_files(run)
    assert len(name.replace("/", "__").encode()) <= 200 and name.endswith("a.txt")


def test_listing_stops_at_a_limit(adapter, run, monkeypatch):
    monkeypatch.setattr(jobbench, "DELIVERABLE_MAX_ENTRIES", 10)
    for i in range(50):
        (run / "work" / "deliverable" / f"{i}.txt").write_text("x", encoding="utf-8")
    assert len(adapter.deliverable_files(run)) == 10

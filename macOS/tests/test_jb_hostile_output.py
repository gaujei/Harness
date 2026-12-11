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

import ctypes
import json
import os
import threading
import time
import tracemalloc

import pytest

from harness2.benchmarks import jobbench
from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.substrate import opencode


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


def test_empty_directories_count_towards_the_limit(adapter, run, monkeypatch):
    monkeypatch.setattr(jobbench, "DELIVERABLE_MAX_ENTRIES", 10)
    root = run / "work" / "deliverable"
    for i in range(50):
        (root / f"d{i}").mkdir()
    real = os.scandir
    opened = []

    def counting(path):
        opened.append(path)
        return real(path)

    monkeypatch.setattr(jobbench.os, "scandir", counting)
    assert adapter.deliverable_files(run) == {}
    assert len(opened) <= 11


def test_nested_files_are_still_found(adapter, run):
    root = run / "work" / "deliverable"
    (root / "a" / "b").mkdir(parents=True)
    (root / "a" / "b" / "deep.txt").write_text("x", encoding="utf-8")
    (root / "top.txt").write_text("y", encoding="utf-8")
    assert list(adapter.deliverable_files(run)) == ["a/b/deep.txt", "top.txt"]


def _event(text):
    return json.dumps({"type": "text", "part": {"type": "text", "text": text}}) + "\n"


def test_many_small_events_do_not_pile_up_in_memory(tmp_path):
    stream = tmp_path / "stream.jsonl"
    stream.write_text(_event("x" * 20) * 100_000, encoding="utf-8")  # about 7 MB
    tracemalloc.start()
    try:
        rendered = opencode.render_events(stream, obs_trunc=100, max_chars=1000)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 1_000_000
    line = len("[ASSISTANT] " + "x" * 20)
    dropped = 100_000 * (line + 1) - 1 - 1000
    assert rendered.endswith(opencode._TRUNC_FMT.format(n=dropped))


def test_over_long_line_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(opencode, "EVENT_LINE_MAX", 200)
    stream = tmp_path / "stream.jsonl"
    stream.write_text(_event("a" * 5000) + _event("after"), encoding="utf-8")
    rendered = opencode.render_events(stream, obs_trunc=100, max_chars=1000)
    assert rendered == "[UNREADABLE EVENT]\n[ASSISTANT] after"


def test_long_tool_name_is_not_cut(tmp_path):
    stream = tmp_path / "stream.jsonl"
    name = "t" * 300
    stream.write_text(json.dumps({"part": {"type": "tool", "tool": name}}), encoding="utf-8")
    assert name in opencode.render_events(stream, obs_trunc=100, max_chars=1000)


@pytest.mark.parametrize("texts", [["x", "y  ", "z"], ["a", "b   "], ["  c  ", "d\n\n", "e\t"]])
def test_truncation_matches_join_then_cut(tmp_path, texts):
    stream = tmp_path / "stream.jsonl"
    stream.write_text("".join(_event(t) for t in texts), encoding="utf-8")
    whole = "\n".join(f"[ASSISTANT] {t}" for t in texts).strip()
    for limit in range(1, len(whole) + 3):
        expected = whole
        if len(whole) > limit:
            expected = whole[:limit] + "\n" + opencode._TRUNC_FMT.format(n=len(whole) - limit)
        assert opencode.render_events(stream, obs_trunc=100, max_chars=limit) == expected, limit


def test_a_long_real_event_is_still_read(tmp_path):
    stream = tmp_path / "stream.jsonl"
    stream.write_text(_event("z" * 3_000_000), encoding="utf-8")
    rendered = opencode.render_events(stream, obs_trunc=20, max_chars=1000)
    assert rendered.startswith("[ASSISTANT] " + "z" * 20)


SECRET = "SECRET-CRITERION"


@pytest.fixture
def outside(tmp_path):
    """A directory the solver cannot read, holding a file named like one of its own."""
    folder = tmp_path / "dataset" / "task1"
    folder.mkdir(parents=True)
    (folder / "RUBRICS.json").write_text(SECRET, encoding="utf-8")
    return folder


@pytest.mark.parametrize("swapped", ["work", "work/deliverable", "work/deliverable/d"])
def test_a_directory_swapped_for_a_link_after_listing_is_not_followed(
    adapter, run, outside, monkeypatch, swapped
):
    mine = run / "work" / "deliverable" / "d"
    mine.mkdir()
    (mine / "RUBRICS.json").write_text("harmless", encoding="utf-8")
    listed = jobbench._deliverables(run)
    # The link leads to where the same relative path finds the secret.
    rest = (mine / "RUBRICS.json").relative_to(run / swapped).parent
    decoy = outside.parent / "decoy"
    (decoy / rest).mkdir(parents=True, exist_ok=True)
    (decoy / rest / "RUBRICS.json").write_text(SECRET, encoding="utf-8")
    (run / swapped).rename(run / "moved")
    (run / swapped).symlink_to(decoy)
    assert (mine / "RUBRICS.json").read_text(encoding="utf-8") == SECRET  # by name, it would be
    monkeypatch.setattr(jobbench, "_deliverables", lambda _: listed)
    (text,) = adapter.deliverable_files(run).values()
    assert text.startswith("(unreadable file")


def test_a_directory_being_swapped_never_leaks(adapter, run, outside):
    """What a leftover solver process can do: exchange a directory and a link, atomically."""
    mine = run / "work" / "deliverable" / "d"
    mine.mkdir()
    (mine / "RUBRICS.json").write_text("harmless", encoding="utf-8")
    spare = run / "work" / "spare"
    spare.symlink_to(outside)
    libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
    exchange = 2  # RENAME_SWAP
    stop = threading.Event()
    swaps = 0

    def swap():
        nonlocal swaps
        while not stop.is_set():
            if libc.renamex_np(os.fsencode(spare), os.fsencode(mine), exchange) == 0:
                swaps += 1

    thread = threading.Thread(target=swap)
    thread.start()
    seen = set()
    try:
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            seen.update(adapter.deliverable_files(run).values())
    finally:
        stop.set()
        thread.join()
    assert swaps > 100
    assert "harmless" in seen
    assert not any(SECRET in text for text in seen)


def test_listing_does_not_go_deeper_than_the_limit(adapter, run, monkeypatch):
    monkeypatch.setattr(jobbench, "DELIVERABLE_MAX_DEPTH", 3)
    folder = run / "work" / "deliverable"
    for depth in range(1, 6):
        folder = folder / "d"
        folder.mkdir()
        (folder / f"at{depth}.txt").write_text("x", encoding="utf-8")
    names = sorted(name.rsplit("/", 1)[-1] for name in adapter.deliverable_files(run))
    assert names == ["at1.txt", "at2.txt", "at3.txt"]

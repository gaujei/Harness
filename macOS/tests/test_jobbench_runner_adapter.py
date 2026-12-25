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

"""JobBench adapter wired to the runner, with a fake opencode (runner plan, T5)."""

import contextlib
import json
import shutil
import socket
import time
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jobbench
from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.core import sandbox
from harness2.substrate.base import Install, RunRequest
from harness2.unavailable import Unavailable

TASK = "analyst/task1"


@pytest.fixture
def adapter(monkeypatch, make_fake_opencode, tmp_path):
    folder = tmp_path / "dataset" / "analyst" / "task1" / "task_folder"
    folder.mkdir(parents=True)
    (folder / "TASK_INSTRUCTIONS.txt").write_text("Write the report.", encoding="utf-8")
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode("jb_ok"))
    return JobBenchAdapter(
        tmp_path / "dataset", runs_root=tmp_path / "runs", model="lmstudio/m"
    )


def _install(adapter, tmp_path):
    staged = tmp_path / "staged"
    shutil.copytree(adapter.base_harness(), staged)
    (staged / "systemprompt.md").write_text("INSTALLED PROMPT", encoding="utf-8")
    return Install(staging_dir=staged, fingerprint="fp")


def test_jobbench_launcher_fake_end_to_end(adapter, tmp_path):
    install = _install(adapter, tmp_path)
    ids = ("ns/analyst/task1/a", "ns/analyst/task1/b")
    dirs = adapter.create_launcher(install)(RunRequest(TASK, ids, 30), install)
    assert len(set(dirs)) == 2
    for run_dir, label in zip(dirs, ("a", "b")):
        assert f"__{label}-" in run_dir.name
        assert run_dir.parent == tmp_path / "runs"
        agents = run_dir / "work" / "AGENTS.md"
        assert "INSTALLED PROMPT" in agents.read_text(encoding="utf-8")
        assert adapter.delivered(run_dir)
        assert adapter.deliverable_files(run_dir) == {"answer.md": "done"}
        assert adapter.deliverable_text(run_dir) == "### answer.md\ndone"
        assert "[ASSISTANT] done" in adapter.trajectory(run_dir, obs_trunc=10_000)


def test_jobbench_execute_is_idempotent_and_never_overwrites(adapter, tmp_path):
    run_dir = adapter.execute(TASK, None, "r1")
    (run_dir / "work" / "deliverable" / "answer.md").write_text("kept", encoding="utf-8")
    assert adapter.execute(TASK, None, "r1") == run_dir
    other = _install(adapter, tmp_path).staging_dir
    with pytest.raises(FileExistsError):
        adapter.execute(TASK, other, "r1")
    assert adapter.deliverable_files(run_dir) == {"answer.md": "kept"}


def test_jobbench_unfinished_run_is_not_reused(adapter):
    run_dir = adapter.execute(TASK, None, "r1")
    (run_dir / "marker.json").unlink()
    with pytest.raises(FileExistsError):
        adapter.execute(TASK, None, "r1")


def test_jobbench_run_that_cannot_start_can_be_retried(adapter, tmp_path, monkeypatch):
    real = sandbox.SANDBOX_EXEC
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(tmp_path / "missing"))
    with pytest.raises(sandbox.SandboxUnavailable):
        adapter.execute(TASK, None, "r1")
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", real)
    assert adapter.delivered(adapter.execute(TASK, None, "r1"))


def test_jobbench_launcher_continues_after_one_failure(adapter, tmp_path):
    install = _install(adapter, tmp_path)
    launcher = adapter.create_launcher(install)
    first = adapter.execute(TASK, None, "taken")  # different harness than the launcher's
    dirs = launcher(RunRequest(TASK, ("taken", "fresh"), 30), install)
    assert dirs[0] != first and not dirs[0].exists()
    assert adapter.delivered(dirs[1])


@pytest.mark.parametrize("tree", [{}, {"systemprompt.md": "  "}, {"guardrails.md": "x"}])
def test_jobbench_validate_tree_missing_systemprompt(adapter, tree):
    with pytest.raises(ValueError):
        adapter.validate_tree(tree)


def test_jobbench_base_harness_and_valid_tree(adapter):
    assert (adapter.base_harness() / "systemprompt.md").is_file()
    assert adapter.validate_tree({"systemprompt.md": "x"}) is None


@pytest.mark.parametrize("task_id", ["../task1", "analyst/..", "analyst"])
def test_jobbench_rejects_traversal_task_id(adapter, tmp_path, task_id):
    install = _install(adapter, tmp_path)
    with pytest.raises(ValueError):
        adapter.create_launcher(install)(RunRequest(task_id, ("r1",), 30), install)
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("run_id", ["", "..", "a/../b", "/abs", "a//b", ".hidden"])
def test_jobbench_rejects_unsafe_run_id(adapter, tmp_path, run_id):
    install = _install(adapter, tmp_path)
    with pytest.raises(ValueError):
        adapter.create_launcher(install)(RunRequest(TASK, ("ok", run_id), 30), install)
    assert not (tmp_path / "runs").exists()


def test_jobbench_rejects_duplicate_run_ids(adapter, tmp_path):
    install = _install(adapter, tmp_path)
    with pytest.raises(ValueError):
        adapter.create_launcher(install)(RunRequest(TASK, ("a", "a"), 30), install)


def test_jobbench_missing_artifacts(adapter, tmp_path):
    assert not adapter.delivered(tmp_path)
    assert adapter.deliverable_files(tmp_path) == {}
    assert adapter.deliverable_text(tmp_path) == ""
    assert adapter.trajectory(tmp_path, obs_trunc=10_000) == "(no trajectory)"


def test_jobbench_never_follows_links_in_artifacts(adapter, tmp_path):
    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "key.txt").write_text("SECRET", encoding="utf-8")
    run = tmp_path / "run"
    root = run / "work" / "deliverable"
    root.mkdir(parents=True)
    (root / "file").symlink_to(secret / "key.txt")
    (root / "dir").symlink_to(secret)
    (run / "stream.jsonl").symlink_to(secret / "key.txt")
    assert not adapter.delivered(run)
    assert adapter.deliverable_files(run) == {}
    assert "SECRET" not in adapter.trajectory(run, obs_trunc=10_000)
    shutil.rmtree(root)
    root.symlink_to(secret)
    assert adapter.deliverable_files(run) == {}
    shutil.rmtree(run / "work")
    (tmp_path / "other" / "deliverable").mkdir(parents=True)
    (tmp_path / "other" / "deliverable" / "theirs.txt").write_text("x", encoding="utf-8")
    (run / "work").symlink_to(tmp_path / "other")
    assert adapter.deliverable_files(run) == {}


def test_jobbench_binary_and_large_files(adapter, tmp_path):
    root = tmp_path / "work" / "deliverable"
    root.mkdir(parents=True)
    (root / "a.bin").write_bytes(b"PK\0\0data")  # Office files: see test_office_text.py
    (root / "b.txt").write_text("x" * 300_000, encoding="utf-8")
    (root / "empty").touch()
    files = adapter.deliverable_files(tmp_path)
    assert files["a.bin"] == "(binary file, 8 bytes)"
    assert files["b.txt"].endswith("(truncated; 300000 bytes in total)")
    assert "empty" not in files


@pytest.mark.parametrize("status,score", [("success", 1.0), ("timeout", 0.5), ("x", 0.0)])
def test_jobbench_compute_score_unchanged(adapter, status, score):
    assert adapter.compute_score(TASK, {"status": status}) == score


@pytest.mark.parametrize("mode", ["jb_nonzero", "jb_error_event", "jb_no_deliverable"])
def test_jobbench_failed_run_is_retried_and_kept(
    adapter, tmp_path, monkeypatch, make_fake_opencode, mode
):
    good = config.OPENCODE_BIN
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode(mode))
    run_dir = adapter.execute(TASK, None, "r1")
    monkeypatch.setattr(config, "OPENCODE_BIN", good)
    assert adapter.execute(TASK, None, "r1") == run_dir
    assert adapter.deliverable_files(run_dir) == {"answer.md": "done"}
    kept = list((tmp_path / "runs" / ".failed").glob("*/attempt-*/run/result.json"))
    assert len(kept) == 1


def test_jobbench_missing_opencode_raises_and_leaves_no_run(adapter, tmp_path, monkeypatch):
    good = config.OPENCODE_BIN
    monkeypatch.setattr(config, "OPENCODE_BIN", str(tmp_path / "no-opencode"))
    with pytest.raises(Unavailable):
        adapter.execute(TASK, None, "r1")
    monkeypatch.setattr(config, "OPENCODE_BIN", good)
    assert adapter.delivered(adapter.execute(TASK, None, "r1"))


def test_jobbench_incomplete_output_raises(adapter, monkeypatch):
    from harness2.benchmarks import jb_opencode_runner as runner

    monkeypatch.setattr(runner, "DEFAULT_MAX_BYTES", 10)
    with pytest.raises(RuntimeError, match="did not complete"):
        adapter.execute(TASK, None, "r1")


@pytest.mark.parametrize("change", ["TASK_INSTRUCTIONS.txt", "data.csv"])
def test_jobbench_changed_task_is_not_reused(adapter, tmp_path, change):
    adapter.execute(TASK, None, "r1")
    folder = adapter.task_files(TASK)
    (folder / change).write_text("corrected", encoding="utf-8")
    with pytest.raises(FileExistsError, match="different inputs"):
        adapter.execute(TASK, None, "r1")


def test_jobbench_keeps_the_run_when_finalizing_fails(adapter, tmp_path, monkeypatch):
    from harness2.benchmarks import jb_opencode_runner as runner

    real = runner._reports_error

    def boom(stream):
        raise OSError("disk full")

    monkeypatch.setattr(runner, "_reports_error", boom)
    with pytest.raises(OSError, match="disk full"):
        adapter.execute(TASK, None, "r1")
    assert list((tmp_path / "runs").glob("r1-*/work/deliverable/answer.md"))
    monkeypatch.setattr(runner, "_reports_error", real)
    assert adapter.delivered(adapter.execute(TASK, None, "r1"))
    assert list((tmp_path / "runs" / ".failed").glob("*/attempt-*/run/stream.jsonl"))


def test_jobbench_second_caller_cannot_touch_a_running_retry(
    adapter, monkeypatch, make_fake_opencode
):
    from harness2.benchmarks import jb_opencode_runner as runner

    good = config.OPENCODE_BIN
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode("jb_nonzero"))
    adapter.execute(TASK, None, "r1")
    monkeypatch.setattr(config, "OPENCODE_BIN", good)
    real = runner.run_rollout
    refused = []

    def during_the_run(*args, **kwargs):
        monkeypatch.setattr(runner, "run_rollout", real)
        result = real(*args, **kwargs)
        # The first caller has not recorded the outcome yet: it still owns the run.
        with pytest.raises(FileExistsError, match="in use by another caller"):
            adapter.execute(TASK, None, "r1")
        refused.append(True)
        return result

    monkeypatch.setattr(runner, "run_rollout", during_the_run)
    run_dir = adapter.execute(TASK, None, "r1")
    assert refused and adapter.delivered(run_dir)


def test_jobbench_retries_after_the_outcome_could_not_be_recorded(
    adapter, tmp_path, monkeypatch
):
    real = jobbench._write_record

    def fail_on_outcome(record, value):
        if "outcome" in value:
            raise OSError("disk full")
        real(record, value)

    monkeypatch.setattr(jobbench, "_write_record", fail_on_outcome)
    with pytest.raises(OSError, match="disk full"):
        adapter.execute(TASK, None, "r1")
    monkeypatch.setattr(jobbench, "_write_record", real)
    assert adapter.delivered(adapter.execute(TASK, None, "r1"))
    assert list((tmp_path / "runs" / ".failed").glob("*/attempt-*/run/result.json"))


@pytest.mark.parametrize("step", ["copy_record", "move_run", "remove_record"])
def test_jobbench_interrupted_set_aside_can_be_resumed(
    adapter, tmp_path, monkeypatch, make_fake_opencode, step
):
    good = config.OPENCODE_BIN
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode("jb_nonzero"))
    adapter.execute(TASK, None, "r1")
    monkeypatch.setattr(config, "OPENCODE_BIN", good)

    def interrupted(*args, **kwargs):
        raise OSError("interrupted")

    with monkeypatch.context() as broken:
        if step == "copy_record":
            copy = shutil.copyfile

            def copyfile(src, dst, **kwargs):
                if Path(dst).name == "record.json":
                    interrupted()
                return copy(src, dst, **kwargs)

            broken.setattr(jobbench.shutil, "copyfile", copyfile)
        elif step == "move_run":
            broken.setattr(jobbench.os, "rename", interrupted)
        else:
            real = Path.unlink

            def unlink(path, *args, **kwargs):
                if path.parent.name == ".meta" and path.suffix == ".json":
                    interrupted()
                real(path, *args, **kwargs)

            broken.setattr(Path, "unlink", unlink)
        with pytest.raises(OSError, match="interrupted"):
            adapter.execute(TASK, None, "r1")
    assert adapter.delivered(adapter.execute(TASK, None, "r1"))
    archived = list((tmp_path / "runs" / ".failed").glob("*/attempt-*/run"))
    assert len(archived) == 1
    # The archived run is never separated from the record that identifies it.
    record = json.loads((archived[0].parent / "record.json").read_text(encoding="utf-8"))
    assert (record["run_id"], record["outcome"]["status"]) == ("r1", "failed")


def test_a_surviving_process_cannot_make_a_retry_write_outside(
    adapter, tmp_path, monkeypatch, make_fake_opencode
):
    # Enough task files that preparing the work directory takes a while.
    folder = tmp_path / "dataset" / "analyst" / "task1" / "task_folder"
    for number in range(200):
        (folder / f"data{number}.csv").write_text("a,b\n" * 200, encoding="utf-8")
    victim = tmp_path / "victim.txt"
    victim.write_text("ORIGINAL", encoding="utf-8")
    stop = tmp_path / "stop"
    # The one port the solver may reach, so that the test can hear the survivor.
    listener = socket.create_server(("127.0.0.1", 0), backlog=128)
    port = listener.getsockname()[1]
    monkeypatch.setattr(config, "LOCAL_BASE_URL", f"http://127.0.0.1:{port}/v1")
    settings = {
        "FAKE_OC_TARGET": str(victim),
        "FAKE_OC_STOP": str(stop),
        "FAKE_OC_PORT": str(port),
    }
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode("jb_hop", **settings))

    def survivor_calls() -> bool:
        listener.setblocking(False)
        with contextlib.suppress(BlockingIOError):
            while True:
                listener.accept()[0].close()
        listener.settimeout(3)
        try:
            listener.accept()[0].close()
        except TimeoutError:
            return False
        return True

    try:
        first = adapter.execute(TASK, None, "r1", timeout=30)
        assert json.loads((first / "result.json").read_text("utf-8"))["status"] == "failed"
        assert survivor_calls()  # it got away from the cleanup
        second = adapter.execute(TASK, None, "r1", timeout=30)
        assert second == first
        assert victim.read_text(encoding="utf-8") == "ORIGINAL"
        agents = second / "work" / "AGENTS.md"
        assert agents.is_file() and not agents.is_symlink()
        assert sorted(p.name for p in second.glob("work*")) == ["work"]
    finally:
        stop.touch()
        deadline = time.monotonic() + 10
        while survivor_calls() and time.monotonic() < deadline:
            pass
        listener.close()


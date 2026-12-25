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

"""run_rollout with a fake opencode under the real macOS sandbox (runner plan, T2/T3)."""

import json
import os
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jb_opencode_runner as runner
from harness2.core import sandbox
from harness2.unavailable import Unavailable

BASELINE = (
    Path(runner.__file__).parent.parent / "third_party" / "jb_runner" / "harness_baseline_oc"
)


@pytest.fixture
def task_folder(tmp_path):
    # As in the dataset: the task's own directory, which the solver cannot read.
    folder = tmp_path / "task1" / "task_folder"
    folder.mkdir(parents=True)
    (folder / "TASK_INSTRUCTIONS.txt").write_text("Write the report.", encoding="utf-8")
    (folder / "data.csv").write_text("a,b\n", encoding="utf-8")
    return folder


@pytest.fixture
def rollout(monkeypatch, make_fake_opencode, task_folder, tmp_path):
    def _run(mode, settings=None, **kw):
        monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode(mode, **(settings or {})))
        args = {
            "model": "lmstudio/test-model",
            "base_harness": BASELINE,
            "timeout": 30,
            "drain_grace": 2,
            "max_bytes": 1_000_000,
            "private": [],
            **kw,
        }
        return runner.run_rollout(task_folder, tmp_path / "run", **args)

    return _run


def test_rollout_success(rollout, tmp_path):
    result = rollout("jb_ok", {"FAKE_OC_ANSWER": "the report"})
    run = tmp_path / "run"
    assert result["status"] == "success"
    assert result == json.loads((run / "result.json").read_text(encoding="utf-8"))
    work = run / "work"
    assert (work / "deliverable" / "answer.md").read_text(encoding="utf-8") == "the report"
    assert (work / "task" / "data.csv").is_file()
    assert (work / "harness" / "systemprompt.md").is_file()
    system = (BASELINE / "systemprompt.md").read_text(encoding="utf-8").strip()
    assert system in (work / "AGENTS.md").read_text(encoding="utf-8")
    events = (run / "stream.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(e)["part"]["text"] for e in events] == ["start", "done"]
    assert not (run / "stdout.txt").exists()
    assert (run / "marker.json").is_file()


def test_rollout_argv_and_scrubbed_env(rollout, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    rollout("jb_ok")
    work = (tmp_path / "run").resolve() / "work"
    record = json.loads((work / "argv.json").read_text(encoding="utf-8"))
    argv = record["argv"][1:]
    assert argv[:2] == ["run", "--server"]
    assert argv[2].startswith("http://127.0.0.1:")
    assert argv[3:7] == ["--model", "lmstudio/test-model", "--format", "json"]
    assert argv[7].startswith("Write the report.")
    assert "--standalone" not in argv
    assert "OPENCODE_PASSWORD" in record["env_keys"]
    assert "--auto" not in argv
    assert "OPENAI_API_KEY" not in record["env_keys"]
    assert "OPENCODE_CONFIG_CONTENT" in record["env_keys"]
    # While it ran, the work directory had a name of its own.
    used = Path(record["cwd"])
    assert used.parent == work.parent and re.fullmatch(r"work\.[0-9a-f]{16}", used.name)
    assert not used.exists()
    assert record["TMPDIR"] == str(used / ".tmp")


def test_opencode_config_allows_shell_denies_web_and_names_local_model(tmp_path):
    value = json.loads(runner._opencode_config(tmp_path, "lmstudio/org/model"))
    assert value["permission"]["bash"] == "allow"
    assert value["permission"]["webfetch"] == value["permission"]["websearch"] == "deny"
    assert runner.sandbox.permission_block(tmp_path)["bash"] == "deny"  # proposer's default
    assert list(value["provider"]["lmstudio"]["models"]) == ["org/model"]


def test_helper_scripts_are_listed_for_the_solver(rollout, tmp_path):
    harness = tmp_path / "harness_with_script"
    shutil.copytree(BASELINE, harness)
    (harness / "scripts" / "check.py").write_text(
        '"""Check the totals."""\nprint(1)\n', encoding="utf-8"
    )
    (harness / "scripts" / "_private.py").write_text("", encoding="utf-8")
    rollout("jb_ok", base_harness=harness)
    work = tmp_path / "run" / "work"
    agents = (work / "AGENTS.md").read_text(encoding="utf-8")
    assert "- `python3 scripts/check.py` — Check the totals." in agents
    assert "_private" not in agents
    assert (work / "scripts" / "check.py").is_file()


def test_rollout_nonzero(rollout):
    result = rollout("jb_nonzero")
    assert (result["status"], result["returncode"]) == ("failed", 7)


def test_rollout_timeout(rollout, tmp_path):
    result = rollout("jb_sleep", timeout=3)
    assert result["status"] == "timeout"
    assert "start" in (tmp_path / "run" / "stream.jsonl").read_text(encoding="utf-8")


def test_marker_absent_on_truncation(rollout, tmp_path):
    result = rollout("jb_flood", {"FAKE_OC_BYTES": "20000"}, max_bytes=1000)
    assert result["output_complete"] is False
    assert not (tmp_path / "run" / "marker.json").exists()


def test_rollout_sandbox_blocks_external_write(rollout, tmp_path):
    target = tmp_path / "outside.txt"
    result = rollout("jb_escape", {"FAKE_OC_TARGET": str(target)})
    assert result["returncode"] == 0
    assert not target.exists()
    assert "write blocked" in (tmp_path / "run" / "stream.jsonl").read_text(encoding="utf-8")


def test_rollout_refuses_without_sandbox(rollout, tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(tmp_path / "missing"))
    with pytest.raises(sandbox.SandboxUnavailable):
        rollout("jb_ok")
    assert not (tmp_path / "run" / "stream.jsonl").exists()
    assert not (tmp_path / "run" / "work" / "argv.json").exists()


def test_rollout_never_overwrites_a_run(rollout, tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "result.json").write_text("old", encoding="utf-8")
    with pytest.raises(FileExistsError):
        rollout("jb_ok")
    assert (tmp_path / "run" / "result.json").read_text(encoding="utf-8") == "old"


def test_rollout_rejects_symlink_in_task(rollout, task_folder, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    (task_folder / "link.txt").symlink_to(secret)
    with pytest.raises(ValueError, match="symlink"):
        rollout("jb_ok")
    assert not (tmp_path / "run").exists()


def test_error_event_with_exit_zero_is_a_failure(rollout, tmp_path):
    result = rollout("jb_error_event")
    assert (result["status"], result["returncode"]) == ("failed", 0)
    assert result["failure_reason"] == "the solver reported an error"
    assert result == json.loads((tmp_path / "run" / "result.json").read_text(encoding="utf-8"))


def test_no_deliverable_is_a_failure(rollout):
    result = rollout("jb_no_deliverable")
    assert (result["status"], result["failure_reason"]) == ("failed", "no deliverable")


def test_solver_cannot_swap_its_directory_for_a_link(rollout, tmp_path):
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "result.json").write_text("victim result", encoding="utf-8")
    rollout("jb_swap_root", {"FAKE_OC_TARGET": str(victim)})
    work = tmp_path / "run" / "work"
    assert work.is_dir() and not work.is_symlink()
    assert (victim / "result.json").read_text(encoding="utf-8") == "victim result"
    assert sorted(p.name for p in victim.iterdir()) == ["result.json"]


def test_solver_cannot_forge_the_outcome_files(rollout, tmp_path):
    result = rollout("jb_tamper")
    run = tmp_path / "run"
    assert result["status"] == "success"
    assert result == json.loads((run / "result.json").read_text(encoding="utf-8"))
    assert json.loads((run / "marker.json").read_text(encoding="utf-8")) == {
        "output_complete": True
    }
    stream = (run / "stream.jsonl").read_text(encoding="utf-8")
    assert "forged" not in stream
    assert stream.count("blocked") == 4


def test_background_process_is_killed_when_the_solver_exits(rollout, tmp_path):
    rollout("jb_background")
    time.sleep(1.5)
    assert not (tmp_path / "run" / "work" / "deliverable" / "late.txt").exists()


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_processes_that_leave_the_group_are_killed_too(rollout, tmp_path):
    bystanders = [subprocess.Popen(["/bin/sleep", "60"])]
    # Another run's solver, in its own sandbox: not ours to kill.
    other = tmp_path / "other_run" / "work"
    other.mkdir(parents=True)
    argv, env = sandbox.wrap_solver(["/bin/sleep", "60"], other)
    bystanders.append(subprocess.Popen(argv, env=env, cwd=other))
    # Some other sandboxed program that was given this run's work directory, and one that may
    # look up any service: neither carries the run's mark alone.
    ours = tmp_path / "run" / "work"
    for profile in (
        sandbox.os_profile(ours) + "(deny mach-lookup)\n",
        sandbox.os_profile(ours),
    ):
        argv = [sandbox.SANDBOX_EXEC, "-p", profile, "/bin/sleep", "60"]
        bystanders.append(subprocess.Popen(argv, cwd=tmp_path))
    try:
        result = rollout("jb_detach")
        assert result["status"] == "success"
        work = tmp_path / "run" / "work"
        pids = [int(p.name.split(".")[1]) for p in work.glob("pid.*")]
        assert len(pids) == 2
        deadline = time.time() + 5
        while any(map(_alive, pids)) and time.time() < deadline:
            time.sleep(0.05)
        assert not any(map(_alive, pids))
        assert all(p.poll() is None for p in bystanders)
        assert sandbox.kill_leftovers(other) == 1
    finally:
        for process in bystanders:
            process.kill()
            process.wait()


def _listen():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    return server, server.getsockname()[1]


def test_solver_reads_only_what_it_may(rollout, task_folder, tmp_path, monkeypatch):
    home = tmp_path / "home"
    other = tmp_path / "other_runs"
    secrets = [home / ".ssh" / "id", other / "result.json", task_folder.parent / "rubric.txt"]
    for path in secrets:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("secret", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    own_record = tmp_path / "run" / "stream.jsonl"
    files = [str(p.resolve()) for p in (*secrets, own_record)] + ["task/data.csv"]
    result = rollout("jb_reach", {"FAKE_OC_FILES": ":".join(files)}, private=[other])
    assert result["status"] == "success"
    stream = (tmp_path / "run" / "stream.jsonl").read_text(encoding="utf-8")
    texts = [json.loads(line)["part"]["text"] for line in stream.splitlines()]
    assert texts[: len(files)] == [f"cannot read {f}" for f in files[:-1]] + ["read task/data.csv"]


def test_solver_reaches_only_the_local_model(rollout, tmp_path, monkeypatch):
    model, model_port = _listen()
    other, other_port = _listen()
    with model, other:
        monkeypatch.setattr(config, "LOCAL_BASE_URL", f"http://127.0.0.1:{model_port}/v1")
        rollout("jb_reach", {"FAKE_OC_PORTS": f"{model_port},{other_port}"})
    stream = (tmp_path / "run" / "stream.jsonl").read_text(encoding="utf-8")
    assert f"reached {model_port}" in stream
    assert f"cannot reach {other_port}" in stream


@pytest.mark.parametrize(
    "model,url",
    [
        ("openai/gpt", "http://127.0.0.1:1234/v1"),
        ("lmstudio/m", "http://192.0.2.1:1234/v1"),
    ],
)
def test_rollout_refuses_a_model_that_is_not_local(rollout, tmp_path, monkeypatch, model, url):
    monkeypatch.setattr(config, "LOCAL_BASE_URL", url)
    with pytest.raises(ValueError):
        rollout("jb_ok", model=model)
    assert not (tmp_path / "run").exists()


def test_model_port_defaults(monkeypatch):
    monkeypatch.setattr(config, "LOCAL_BASE_URL", "http://localhost:4321/v1")
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    assert runner._model_port("lmstudio/m") == 4321
    for url, port in (("https://localhost/v1", 443), ("http://localhost/v1", 80)):
        monkeypatch.setattr(config, "LOCAL_BASE_URL", url)
        assert runner._model_port("lmstudio/m") == port
    assert runner._model_port("ollama/m") == 11434
    monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:999")
    assert runner._model_port("ollama/m") == 999


def test_private_directories_cannot_be_left_out(task_folder, tmp_path):
    with pytest.raises(TypeError, match="private"):
        runner.run_rollout(
            task_folder, tmp_path / "run", model="lmstudio/m", base_harness=BASELINE,
            timeout=1, drain_grace=1, max_bytes=1,
        )


def test_a_missing_opencode_is_reported_as_not_connected(task_folder, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OPENCODE_BIN", str(tmp_path / "no-such-opencode"))
    with pytest.raises(Unavailable, match="opencode not found"):
        runner.run_rollout(
            task_folder, tmp_path / "run", model="lmstudio/m", base_harness=BASELINE,
            timeout=1, drain_grace=1, max_bytes=1, private=[],
        )
    assert not (tmp_path / "run").exists()


def test_a_server_that_cannot_start_fails_the_run(task_folder, tmp_path, monkeypatch):
    broken = tmp_path / "broken-opencode"
    broken.write_text("#!/bin/sh\necho no-server >&2\nexit 9\n", encoding="utf-8")
    broken.chmod(0o755)
    monkeypatch.setattr(config, "OPENCODE_BIN", str(broken))
    result = runner.run_rollout(
        task_folder, tmp_path / "run", model="lmstudio/m", base_harness=BASELINE,
        timeout=30, drain_grace=2, max_bytes=100_000, private=[],
    )
    assert (result["status"], result["returncode"]) == ("failed", 1)
    stderr = (tmp_path / "run" / "stderr.txt").read_text(encoding="utf-8")
    assert "did not start" in stderr and "no-server" in stderr


def test_a_port_taken_by_another_program_is_not_used(rollout, tmp_path, monkeypatch):
    other, other_port = _listen()
    with other:
        monkeypatch.setattr(runner, "_free_port", lambda: other_port)
        result = rollout("jb_ok")
        other.setblocking(False)
        with pytest.raises(BlockingIOError):  # nothing ever connected to it
            other.accept()
    assert (result["status"], result["returncode"]) == ("failed", 1)
    assert not (tmp_path / "run" / "work" / "argv.json").exists()  # `run` never started
    assert "did not start" in (tmp_path / "run" / "stderr.txt").read_text(encoding="utf-8")


def test_the_server_port_is_one_the_firewall_rule_blocks(monkeypatch):
    rule = (Path(__file__).resolve().parents[1] / "scripts" / "jb-pf.conf").read_text("utf-8")
    first, last = runner.SERVE_PORTS.start, runner.SERVE_PORTS.stop - 1
    assert f"port {first}:{last}\n" in rule
    assert runner._free_port() in runner.SERVE_PORTS
    taken, port = _listen()
    with taken:
        monkeypatch.setattr(runner, "SERVE_PORTS", range(port, port + 1))
        with pytest.raises(RuntimeError, match="no free port"):
            runner._free_port()


@pytest.mark.parametrize(
    "events,failed",
    [
        # As seen from OpenCode 2.4.1 when the model connection dropped and it recovered.
        ([{"type": "retry", "attempt": 2, "error": {"type": "provider.transport"}}], False),
        ([{"type": "retry", "error": {}}, {"type": "error", "error": {"type": "unknown"}}], True),
        ([{"error": {"message": "no type"}}], True),
        ([{"type": "text"}], False),
    ],
)
def test_a_retried_error_is_not_a_failure(tmp_path, events, failed):
    stream = tmp_path / "stream.jsonl"
    stream.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    assert runner._reports_error(stream) is failed


def test_reference_files_are_handed_over_without_the_rubric(rollout, task_folder, tmp_path):
    reference = task_folder.parent / "files_required_to_search"
    (reference / "nested").mkdir(parents=True)
    (reference / "nested" / "products.csv").write_text("sku\n", encoding="utf-8")
    (task_folder.parent / "RUBRICS.json").write_text("secret", encoding="utf-8")
    result = rollout("jb_ok")
    run = tmp_path / "run"
    assert result["reference_files"] == ["nested/products.csv"]
    assert result == json.loads((run / "result.json").read_text(encoding="utf-8"))
    assert (run / "work" / "reference" / "nested" / "products.csv").is_file()
    assert not list((run / "work").rglob("RUBRICS.json"))
    record = json.loads((run / "work" / "argv.json").read_text(encoding="utf-8"))
    assert record["argv"][8].endswith(runner.REFERENCE_NOTE)


def test_without_reference_files_nothing_is_added(rollout, tmp_path):
    result = rollout("jb_ok")
    work = tmp_path / "run" / "work"
    assert "reference_files" not in result
    assert not (work / "reference").exists()
    record = json.loads((work / "argv.json").read_text(encoding="utf-8"))
    assert record["argv"][8].endswith(runner.PROMPT_SUFFIX)


@pytest.mark.parametrize("linked", ["directory", "file", "dangling"])
def test_linked_reference_files_are_refused(rollout, task_folder, tmp_path, linked):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "answers.csv").write_text("x\n", encoding="utf-8")
    reference = task_folder.parent / "files_required_to_search"
    if linked == "file":
        reference.mkdir()
        (reference / "a.csv").symlink_to(outside / "answers.csv")
    else:
        reference.symlink_to(outside if linked == "directory" else tmp_path / "nowhere")
    with pytest.raises((ValueError, FileNotFoundError)):
        rollout("jb_ok")
    assert not (tmp_path / "run").exists()


def test_reference_files_are_part_of_the_task_identity(tmp_path):
    from harness2.benchmarks.jobbench import JobBenchAdapter
    from harness2.core import runmark

    task = tmp_path / "data" / "prof" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "task_folder" / "TASK_INSTRUCTIONS.txt").write_text("Do it.", encoding="utf-8")
    adapter = JobBenchAdapter(tmp_path / "data", runs_root=tmp_path / "runs")

    def identity():
        return runmark.task_inputs(adapter, "prof/task1")

    plain = identity()
    assert plain == runmark.inputs_fingerprint("Do it.", task / "task_folder")
    reference = task / "files_required_to_search"
    reference.mkdir()
    (reference / "a.csv").write_text("1\n", encoding="utf-8")
    given = identity()
    (reference / "a.csv").write_text("2\n", encoding="utf-8")
    assert len({plain, given, identity()}) == 3


@pytest.mark.parametrize("trap", ["hardlink", "renamed_rubric", "copied_rubric", "fifo"])
def test_reference_files_that_could_give_away_answers_are_refused(
    rollout, task_folder, tmp_path, trap
):
    rubric = task_folder.parent / "RUBRICS.json"
    rubric.write_text("secret", encoding="utf-8")
    reference = task_folder.parent / "files_required_to_search"
    reference.mkdir()
    if trap == "hardlink":
        os.link(rubric, reference / "notes.csv")
    elif trap == "renamed_rubric":
        (reference / "rubrics.JSON").write_text("other", encoding="utf-8")
    elif trap == "copied_rubric":
        (reference / "notes.csv").write_text("secret", encoding="utf-8")
    else:
        os.mkfifo(reference / "pipe")
    with pytest.raises(ValueError):
        rollout("jb_ok")
    assert not (tmp_path / "run").exists()


def test_refused_reference_files_do_not_read_as_no_identity(tmp_path):
    from harness2.benchmarks.jobbench import JobBenchAdapter
    from harness2.core import runmark

    task = tmp_path / "data" / "prof" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "task_folder" / "TASK_INSTRUCTIONS.txt").write_text("Do it.", encoding="utf-8")
    (task / "files_required_to_search").symlink_to(tmp_path / "nowhere")
    adapter = JobBenchAdapter(tmp_path / "data", runs_root=tmp_path / "runs")
    with pytest.raises((ValueError, FileNotFoundError)):
        runmark.task_inputs(adapter, "prof/task1")


def test_a_rubric_moved_in_after_the_check_is_refused(rollout, task_folder, tmp_path, monkeypatch):
    rubric = task_folder.parent / "RUBRICS.json"
    rubric.write_text("secret", encoding="utf-8")
    reference = task_folder.parent / "files_required_to_search"
    reference.mkdir()
    (reference / "a.csv").write_text("1\n", encoding="utf-8")
    copy = runner._copy_reference

    def swap_then_copy(*args):
        rubric.rename(reference / "notes.csv")
        rubric.write_text("something else", encoding="utf-8")
        return copy(*args)

    monkeypatch.setattr(runner, "_copy_reference", swap_then_copy)
    with pytest.raises(ValueError, match="rubric"):
        rollout("jb_ok")
    assert not list((tmp_path / "run").rglob("notes.csv"))


@pytest.mark.parametrize("name", [".DS_Store", "a.pyc", "__pycache__/data.csv"])
def test_every_reference_file_is_part_of_the_task_identity(tmp_path, name):
    from harness2.benchmarks.jobbench import JobBenchAdapter
    from harness2.core import runmark

    task = tmp_path / "data" / "prof" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "task_folder" / "TASK_INSTRUCTIONS.txt").write_text("Do it.", encoding="utf-8")
    given = task / "files_required_to_search" / name
    given.parent.mkdir(parents=True)
    adapter = JobBenchAdapter(tmp_path / "data", runs_root=tmp_path / "runs")
    seen = []
    for text in ("1", "2"):
        given.write_text(text, encoding="utf-8")
        seen.append(runmark.task_inputs(adapter, "prof/task1"))
    assert seen[0] != seen[1]


def test_an_empty_reference_directory_counts_for_nothing(rollout, task_folder, tmp_path):
    (task_folder.parent / "files_required_to_search" / "nested").mkdir(parents=True)
    assert runner.reference_dir(task_folder) is None
    result = rollout("jb_ok")
    assert "reference_files" not in result
    assert not (tmp_path / "run" / "work" / "reference").exists()

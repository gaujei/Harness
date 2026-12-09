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

"""Local subprocess tests; no model, network, or benchmark is used."""

import builtins
import json
import os
import signal
import sys
import time

import pytest

from harness2.core import run_outcome


def run(tmp_path, code, **overrides):
    options = dict(cwd=tmp_path, env=os.environ.copy(), timeout=3, drain_grace=1,
                   max_bytes=4_000_000)
    options.update(overrides)
    return run_outcome.run_bounded([sys.executable, "-c", code], **options)


def read_result(path):
    return json.loads((path / "result.json").read_text())


@pytest.mark.parametrize(("exit_code", "status"), [(0, "success"), (7, "failed")])
def test_exit_status_and_outputs(tmp_path, exit_code, status):
    result = run(tmp_path, f"import os; os.write(1, b'out'); "
                           f"os.write(2, b'err'); raise SystemExit({exit_code})")
    assert result == read_result(tmp_path)
    assert result == dict(status=status, returncode=exit_code, output_complete=True,
                          incomplete_reason=None)
    assert (tmp_path / "stdout.txt").read_bytes() == b"out"
    assert (tmp_path / "stderr.txt").read_bytes() == b"err"
    assert (tmp_path / "marker.json").exists()


def test_empty_output(tmp_path):
    result = run(tmp_path, "pass")
    assert result["output_complete"]
    assert (tmp_path / "stdout.txt").read_bytes() == b""
    assert (tmp_path / "stderr.txt").read_bytes() == b""
    assert (tmp_path / "marker.json").exists()


def test_large_dual_streams(tmp_path):
    code = ("import os\n"
            "for _ in range(128):\n"
            " os.write(1, b'a' * 8192)\n"
            " os.write(2, b'b' * 8192)\n")
    result = run(tmp_path, code)
    assert result["status"] == "success"
    assert result["output_complete"]
    assert (tmp_path / "stdout.txt").read_bytes() == b"a" * (128 * 8192)
    assert (tmp_path / "stderr.txt").read_bytes() == b"b" * (128 * 8192)


def test_timeout_drains_both_streams(tmp_path):
    code = ("import os, time\n"
            "os.write(1, b'before-timeout-out')\n"
            "os.write(2, b'before-timeout-err')\n"
            "time.sleep(30)\n")
    started = time.monotonic()
    result = run(tmp_path, code, timeout=0.3, drain_grace=1)
    assert time.monotonic() - started < 3
    assert result["status"] == "timeout"
    assert result["output_complete"]
    assert (tmp_path / "stdout.txt").read_bytes() == b"before-timeout-out"
    assert (tmp_path / "stderr.txt").read_bytes() == b"before-timeout-err"
    assert (tmp_path / "marker.json").exists()


def test_timeout_kills_process_group_and_drains_descendant(tmp_path):
    code = ("import os, time\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            " os.write(1, b'descendant'); time.sleep(30); os._exit(0)\n"
            "time.sleep(30)\n")
    result = run(tmp_path, code, timeout=0.3, drain_grace=1)
    assert result["status"] == "timeout"
    assert result["output_complete"]
    assert (tmp_path / "stdout.txt").read_bytes() == b"descendant"
    assert (tmp_path / "marker.json").exists()


def test_closed_pipes_do_not_remove_execution_deadline(tmp_path):
    code = "import os, time; os.close(1); os.close(2); time.sleep(30)"
    started = time.monotonic()
    result = run(tmp_path, code, timeout=0.2, drain_grace=0.5)
    assert time.monotonic() - started < 3
    assert result["status"] == "timeout"
    assert result["output_complete"]
    assert (tmp_path / "marker.json").exists()


def test_descendant_holding_pipes_exhausts_drain_grace(tmp_path):
    # The child deliberately escapes the group; clean it up explicitly below.
    code = ("import os, time\n"
            "ready_r, ready_w = os.pipe()\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            " os.close(ready_r); os.setsid()\n"
            " os.write(1, str(os.getpid()).encode()); os.write(ready_w, b'1')\n"
            " os.close(ready_w); time.sleep(30); os._exit(0)\n"
            "os.close(ready_w); os.read(ready_r, 1); os.close(ready_r)\n")
    started = time.monotonic()
    try:
        result = run(tmp_path, code, drain_grace=0.2)
        assert time.monotonic() - started < 3
        assert result["status"] == "success"
        assert not result["output_complete"]
        assert "drain_timeout" in result["incomplete_reason"]
        assert read_result(tmp_path) == result
        assert not (tmp_path / "marker.json").exists()
    finally:
        output = (tmp_path / "stdout.txt").read_bytes()
        if output:
            try:
                os.kill(int(output), signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_shared_output_limit_truncates_but_drains(tmp_path):
    code = ("import os\n"
            "for _ in range(128):\n"
            " os.write(1, b'a' * 8192); os.write(2, b'b' * 8192)\n")
    result = run(tmp_path, code, max_bytes=12345)
    assert result["status"] == "success"
    assert not result["output_complete"]
    assert "max_bytes_exceeded" in result["incomplete_reason"]
    assert sum((tmp_path / f"{name}.txt").stat().st_size
               for name in ("stdout", "stderr")) == 12345
    assert not (tmp_path / "marker.json").exists()


def test_limit_exactly_matches_output(tmp_path):
    result = run(tmp_path, "import os; os.write(1, b'1234')", max_bytes=4)
    assert result["output_complete"]
    assert (tmp_path / "marker.json").exists()


def test_launch_error_removes_old_marker(tmp_path):
    (tmp_path / "marker.json").write_text('{"old": true}')
    result = run_outcome.run_bounded(
        [str(tmp_path / "missing-executable")], cwd=tmp_path, env=os.environ.copy(),
        timeout=1, drain_grace=0.5, max_bytes=100,
    )
    assert result["status"] == "launch_error"
    assert result["returncode"] is None
    assert not result["output_complete"]
    assert "launch_error" in result["incomplete_reason"]
    assert read_result(tmp_path) == result
    assert not (tmp_path / "marker.json").exists()


def test_marker_published_after_closed_outputs_and_result(tmp_path, monkeypatch):
    real_open = builtins.open
    real_replace = run_outcome.os.replace
    streams = []

    def tracking_open(path, *args, **kwargs):
        stream = real_open(path, *args, **kwargs)
        if str(path).endswith(("stdout.txt", "stderr.txt")):
            streams.append(stream)
        return stream

    def tracking_replace(src, dst):
        if str(dst).endswith("marker.json"):
            assert len(streams) == 2 and all(stream.closed for stream in streams)
            assert read_result(tmp_path)["output_complete"] is True
            assert json.loads(real_open(src, encoding="utf-8").read()) == {
                "output_complete": True
            }
            assert not (tmp_path / "marker.json").exists()
        return real_replace(src, dst)

    monkeypatch.setattr(builtins, "open", tracking_open)
    monkeypatch.setattr(run_outcome.os, "replace", tracking_replace)
    assert run(tmp_path, "pass")["output_complete"]
    assert (tmp_path / "marker.json").exists()


def test_output_close_failure_marks_incomplete(tmp_path, monkeypatch):
    real_open = builtins.open

    class CloseFailure:
        def __init__(self, stream):
            self.stream = stream

        def write(self, data):
            return self.stream.write(data)

        def close(self):
            self.stream.close()
            raise OSError("simulated close failure")

    def failing_open(path, *args, **kwargs):
        stream = real_open(path, *args, **kwargs)
        return CloseFailure(stream) if str(path).endswith("stdout.txt") else stream

    monkeypatch.setattr(builtins, "open", failing_open)
    result = run(tmp_path, "print('hello')")
    assert result["status"] == "success"
    assert not result["output_complete"]
    assert "output_close_error" in result["incomplete_reason"]
    assert result == read_result(tmp_path)
    assert not (tmp_path / "marker.json").exists()


def test_output_write_failure_still_drains_other_stream(tmp_path, monkeypatch):
    real_open = builtins.open

    class WriteFailure:
        def __init__(self, stream):
            self.stream = stream

        def write(self, data):
            raise OSError("simulated write failure")

        def close(self):
            self.stream.close()

    def failing_open(path, *args, **kwargs):
        stream = real_open(path, *args, **kwargs)
        return WriteFailure(stream) if str(path).endswith("stdout.txt") else stream

    monkeypatch.setattr(builtins, "open", failing_open)
    code = ("import os\n"
            "for _ in range(64):\n"
            " os.write(1, b'a' * 8192); os.write(2, b'b' * 8192)\n")
    result = run(tmp_path, code)
    assert result["status"] == "success"
    assert not result["output_complete"]
    assert "output_write_error" in result["incomplete_reason"]
    assert (tmp_path / "stderr.txt").read_bytes() == b"b" * (64 * 8192)
    assert read_result(tmp_path) == result
    assert not (tmp_path / "marker.json").exists()


def test_output_open_failure_never_launches(tmp_path, monkeypatch):
    real_open = builtins.open

    def failing_open(path, *args, **kwargs):
        if str(path).endswith("stderr.txt"):
            raise OSError("simulated open failure")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", failing_open)
    result = run(tmp_path, "from pathlib import Path; Path('ran').touch()")
    assert result["status"] == "launch_error"
    assert "output_open_error" in result["incomplete_reason"]
    assert read_result(tmp_path) == result
    assert not (tmp_path / "ran").exists()
    assert not (tmp_path / "marker.json").exists()


def test_collection_error_stops_process_and_records_incomplete(tmp_path, monkeypatch):
    def fail_select(self, timeout=None):
        raise OSError("simulated selector failure")

    monkeypatch.setattr(run_outcome.selectors.DefaultSelector, "select", fail_select)
    started = time.monotonic()
    result = run(tmp_path, "import time; time.sleep(30)")
    assert time.monotonic() - started < 3
    assert result["status"] == "failed"
    assert not result["output_complete"]
    assert "collection_error" in result["incomplete_reason"]
    assert result == read_result(tmp_path)
    assert not (tmp_path / "marker.json").exists()


def test_marker_write_failure_rewrites_incomplete_result(tmp_path, monkeypatch):
    real_replace = run_outcome.os.replace

    def failing_replace(src, dst):
        if str(dst).endswith("marker.json"):
            raise OSError("simulated marker failure")
        return real_replace(src, dst)

    monkeypatch.setattr(run_outcome.os, "replace", failing_replace)
    result = run(tmp_path, "pass")
    assert not result["output_complete"]
    assert "marker_write_error" in result["incomplete_reason"]
    assert read_result(tmp_path) == result
    assert not (tmp_path / "marker.json").exists()
    assert not list(tmp_path.glob(".marker.json.*.tmp"))


def test_transient_result_write_failure_never_publishes_marker(tmp_path, monkeypatch):
    real_replace = run_outcome.os.replace
    failed = False

    def failing_replace(src, dst):
        nonlocal failed
        if str(dst).endswith("result.json") and not failed:
            failed = True
            raise OSError("simulated result failure")
        return real_replace(src, dst)

    monkeypatch.setattr(run_outcome.os, "replace", failing_replace)
    result = run(tmp_path, "pass")
    assert not result["output_complete"]
    assert "result_write_error" in result["incomplete_reason"]
    assert read_result(tmp_path) == result
    assert not (tmp_path / "marker.json").exists()


def test_persistent_result_write_failure_raises(tmp_path, monkeypatch):
    real_replace = run_outcome.os.replace

    def failing_replace(src, dst):
        if str(dst).endswith("result.json"):
            raise OSError("simulated persistent result failure")
        return real_replace(src, dst)

    monkeypatch.setattr(run_outcome.os, "replace", failing_replace)
    with pytest.raises(OSError, match="persistent result failure"):
        run(tmp_path, "pass")
    assert not (tmp_path / "marker.json").exists()


@pytest.mark.parametrize(("field", "value"), [
    ("timeout", -1), ("timeout", float("inf")), ("drain_grace", float("nan")),
    ("drain_grace", -1), ("max_bytes", -1), ("max_bytes", 1.5),
])
def test_invalid_limits_rejected_without_touching_marker(tmp_path, field, value):
    (tmp_path / "marker.json").write_text("old")
    with pytest.raises(ValueError):
        run(tmp_path, "pass", **{field: value})
    assert (tmp_path / "marker.json").read_text() == "old"


def test_run_bounded_custom_stdout_name(tmp_path):
    result = run_outcome.run_bounded(
        [sys.executable, "-c", "print('hi')"],
        cwd=tmp_path, env=dict(os.environ), timeout=10, drain_grace=1, max_bytes=100,
        stdout_name="stream.jsonl",
    )
    assert result["output_complete"]
    assert (tmp_path / "stream.jsonl").read_text() == "hi\n"
    assert not (tmp_path / "stdout.txt").exists()


@pytest.mark.parametrize("name", ["", "..", "a/b", "result.json", "marker.json", "stderr.txt"])
def test_run_bounded_rejects_bad_stdout_name(tmp_path, name):
    with pytest.raises(ValueError):
        run_outcome.run_bounded(
            ["true"], cwd=tmp_path, env={}, timeout=1, drain_grace=1, max_bytes=1,
            stdout_name=name,
        )


def test_run_bounded_discards_marker_forged_by_child(tmp_path):
    code = "open('marker.json','w').write('forged'); print('x' * 100)"
    result = run_outcome.run_bounded(
        [sys.executable, "-c", code],
        cwd=tmp_path, env=dict(os.environ), timeout=10, drain_grace=1, max_bytes=10,
    )
    assert not result["output_complete"]
    assert not (tmp_path / "marker.json").exists()

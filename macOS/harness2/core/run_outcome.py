# Copyright 2026 Harness² macOS Adaptation Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Run one POSIX process with bounded output collection.

``cwd`` must be an existing, exclusively owned directory for this run.
``output_dir`` (default: ``cwd``) holds stdout.txt (or ``stdout_name``),
stderr.txt, result.json and, only for complete output, marker.json. When the
process is not trusted, ``output_dir`` must be somewhere it cannot write.
Do not run multiple collectors in the same directory. The byte limit is shared
by both streams; their relative ordering is not guaranteed. The marker certifies
output preservation, not solver success. The process group is killed once the
process is done. This module is not a sandbox and cannot terminate descendants
that leave the process group.
"""

from __future__ import annotations

import json
import math
import os
import selectors
import signal
import subprocess
import tempfile
import time
from pathlib import Path


_CHUNK_SIZE = 64 * 1024
_POLL_INTERVAL = 0.05


def _atomic_json(path: Path, value: dict) -> None:
    """Replace a JSON file only after its temporary file is closed."""
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write("\n")
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_bounded(
    argv, *, cwd, env, timeout, drain_grace, max_bytes, marker_metadata=None,
    stdout_name="stdout.txt", output_dir=None,
):
    """Run argv and return the same dict written to result.json.

    ``timeout`` is the execution limit in seconds. After timeout, or after
    the direct child exits, the pipes have at most ``drain_grace`` seconds to
    reach EOF. Truncated bytes are discarded while pipes continue to drain.
    File-system operations and process creation themselves are not time-bounded.
    ``stdout_name`` is the plain file name, inside ``output_dir``, that receives stdout.
    """
    if Path(stdout_name).name != stdout_name or stdout_name in (
        "", "..", "stderr.txt", "result.json", "marker.json"
    ):
        raise ValueError(f"invalid stdout_name: {stdout_name!r}")
    if not math.isfinite(timeout) or timeout < 0:
        raise ValueError("timeout must be finite and non-negative")
    if not math.isfinite(drain_grace) or drain_grace < 0:
        raise ValueError("drain_grace must be finite and non-negative")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
        raise ValueError("max_bytes must be a non-negative integer")

    directory = Path(cwd if output_dir is None else output_dir)
    marker = directory / "marker.json"
    # A marker from an earlier run must never certify newly overwritten files.
    marker.unlink(missing_ok=True)
    result = {
        "status": "launch_error",
        "returncode": None,
        "output_complete": True,
        "incomplete_reason": None,
    }
    reasons = []

    def incomplete(reason):
        if reason not in reasons:
            reasons.append(reason)

    files = {}
    proc = None
    timed_out = False
    selector = selectors.DefaultSelector()
    try:
        try:
            for name, filename in (("stdout", stdout_name), ("stderr", "stderr.txt")):
                files[name] = open(directory / filename, "wb", buffering=0)
        except OSError as exc:
            incomplete(f"output_open_error: {exc}")
        else:
            try:
                proc = subprocess.Popen(
                    argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    start_new_session=True, bufsize=0,
                )
            except (OSError, ValueError) as exc:
                incomplete(f"launch_error: {exc}")
            else:
                started = time.monotonic()
                deadline = started + timeout
                drain_deadline = None
                stored = 0
                for name, pipe in (("stdout", proc.stdout), ("stderr", proc.stderr)):
                    os.set_blocking(pipe.fileno(), False)
                    selector.register(pipe, selectors.EVENT_READ, name)

                while True:
                    now = time.monotonic()
                    returncode = proc.poll()
                    if returncode is not None and drain_deadline is None:
                        drain_deadline = now + drain_grace
                    elif returncode is None and not timed_out and now >= deadline:
                        timed_out = True
                        _kill_group(proc)
                        drain_deadline = now + drain_grace

                    if returncode is not None and not selector.get_map():
                        break
                    if drain_deadline is not None and now >= drain_deadline:
                        if selector.get_map():
                            incomplete("drain_timeout")
                        break

                    until = drain_deadline if drain_deadline is not None else deadline
                    wait = max(0.0, min(_POLL_INTERVAL, until - now))
                    for key, _ in selector.select(wait):
                        try:
                            chunk = os.read(key.fileobj.fileno(), _CHUNK_SIZE)
                        except BlockingIOError:
                            continue
                        except OSError as exc:
                            incomplete(f"output_read_error: {exc}")
                            chunk = b""
                        if not chunk:
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                            continue
                        allowed = min(len(chunk), max_bytes - stored)
                        if allowed < len(chunk):
                            incomplete("max_bytes_exceeded")
                        if allowed and key.data in files:
                            try:
                                view = memoryview(chunk)[:allowed]
                                while view:
                                    written = files[key.data].write(view)
                                    if not written:
                                        raise OSError("short output write")
                                    stored += written
                                    view = view[written:]
                            except OSError as exc:
                                incomplete(f"output_write_error: {exc}")
                                # Do not retry writes to the failed stream.
                                try:
                                    files.pop(key.data).close()
                                except OSError as close_exc:
                                    incomplete(f"output_close_error: {close_exc}")

                result["returncode"] = proc.poll()
                result["status"] = (
                    "timeout" if timed_out else
                    "success" if result["returncode"] == 0 else "failed"
                )
                if result["returncode"] is None:
                    incomplete("process_not_reaped")
    except OSError as exc:
        incomplete(f"collection_error: {exc}")
        if proc is not None:
            result["returncode"] = proc.poll()
            result["status"] = (
                "timeout" if timed_out else
                "success" if result["returncode"] == 0 else "failed"
            )
    finally:
        try:
            selector.close()
        except OSError as exc:
            incomplete(f"selector_close_error: {exc}")
        if proc is not None:
            for pipe in (proc.stdout, proc.stderr):
                if pipe is not None and not pipe.closed:
                    try:
                        pipe.close()
                    except OSError as exc:
                        incomplete(f"pipe_close_error: {exc}")
            if proc.poll() is None:
                try:
                    _kill_group(proc)
                    # Never perform an unbounded wait, even for a stuck child.
                    proc.wait(timeout=min(drain_grace, 0.1))
                except subprocess.TimeoutExpired:
                    incomplete("process_not_reaped")
                except OSError as exc:
                    incomplete(f"process_cleanup_error: {exc}")
            if result["returncode"] is None:
                result["returncode"] = proc.poll()
            # Background descendants must not keep running after the result is recorded.
            try:
                _kill_group(proc)
            except PermissionError:
                pass  # macOS reports this for a group that has only exiting members
        for stream in files.values():
            try:
                stream.close()
            except OSError as exc:
                incomplete(f"output_close_error: {exc}")

    def update_result():
        result["output_complete"] = not reasons
        result["incomplete_reason"] = "; ".join(reasons) if reasons else None

    # If the child can write here, discard any marker it created itself.
    marker.unlink(missing_ok=True)

    update_result()
    try:
        _atomic_json(directory / "result.json", result)
    except OSError as exc:
        # A transient result write failure is itself an incomplete finalization.
        incomplete(f"result_write_error: {exc}")
        update_result()
        _atomic_json(directory / "result.json", result)

    if result["output_complete"]:
        try:
            _atomic_json(marker, {**dict(marker_metadata or {}), "output_complete": True})
        except OSError as exc:
            marker.unlink(missing_ok=True)
            incomplete(f"marker_write_error: {exc}")
            update_result()
            _atomic_json(directory / "result.json", result)
    return result

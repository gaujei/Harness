#!/usr/bin/env python3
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

"""Fake OpenCode executable for unit testing.

Behavior is controlled by the FAKE_OC_MODE environment variable:
    ok_file   – write output/answer.md, print a text event, exit 0.
    error_event – print an error event, exit 0.
    empty     – do nothing, exit 0.
    crash     – print "oops" to stderr, exit 3.
    usage_rc1 – print a help screen to stdout, exit 1 (rejected flag).
    sleep     – sleep(60), exit 0 (used for timeout tests).
    record    – write argv.json, then behave like ok_file.

JobBench runner modes (deliverables go to deliverable/):
    jb_ok       – write argv.json and deliverable/answer.md, print JSON events, exit 0.
    jb_nonzero  – print an event and a stderr line, exit 7.
    jb_sleep    – print an event, then sleep until the caller kills it.
    jb_flood    – print FAKE_OC_BYTES bytes (default 1 MiB) of events, exit 0.
    jb_escape   – try to write the file named by FAKE_OC_TARGET, report the outcome, exit 0.
    jb_error_event    – write a deliverable, print an error event, exit 0.
    jb_no_deliverable – print an event and exit 0 without writing anything.
    jb_swap_root      – try to replace its working directory with a link to FAKE_OC_TARGET.
    jb_tamper         – write a deliverable, then try to forge the files in the parent dir.
    jb_background     – leave a child that writes deliverable/late.txt after one second.
    jb_detach         – leave a process in its own session, which starts another one; both
                        write their pids to pid.* and keep appending to the deliverable.
    jb_hop            – leave a process that keeps replacing itself (so it cannot be found),
                        keeps trying to link AGENTS.md in the work directory to
                        FAKE_OC_TARGET, and connects to port FAKE_OC_PORT; it ends when the
                        file FAKE_OC_STOP appears. Then exit 1.
    jb_reach          – write a deliverable, then report which files in FAKE_OC_FILES it can
                        read and which ports in FAKE_OC_PORTS it can connect to.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time


def _write_answer(cwd: str) -> None:
    """Write output/answer.md with FAKE_OC_ANSWER content."""
    answer = os.environ.get("FAKE_OC_ANSWER", "done")
    output_dir = os.path.join(cwd, "output")
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "answer.md"), "w", encoding="utf-8") as f:
        f.write(answer)


def _print_text_event() -> None:
    """Print the standard text event line to stdout."""
    print(json.dumps({"type": "text", "part": {"type": "text", "text": "done"}}))


def _print_error_event() -> None:
    """Print an error event line to stdout."""
    print(
        json.dumps(
            {
                "type": "error",
                "error": {"name": "Boom", "data": {"message": "bad"}},
            }
        )
    )


def _emit(text: str) -> None:
    print(json.dumps({"type": "text", "part": {"type": "text", "text": text}}), flush=True)


def _write_deliverable(cwd: str) -> None:
    os.makedirs(os.path.join(cwd, "deliverable"), exist_ok=True)
    with open(os.path.join(cwd, "deliverable", "answer.md"), "w", encoding="utf-8") as f:
        f.write(os.environ.get("FAKE_OC_ANSWER", "done"))


_HOPPER = """
import os, socket, sys, time
work, target, stop, port = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
os.chdir('/')
open(work + '/ready', 'w').close()
end, called = time.time() + 30, 0.0
while time.time() < end and not os.path.exists(stop):
    if os.fork():
        os._exit(0)
    for _ in range(20):
        try:
            os.symlink(target, work + '/AGENTS.md')
        except OSError:
            pass
        time.sleep(0.0001)
    if time.time() - called > 0.05:
        called = time.time()
        try:
            socket.create_connection(('127.0.0.1', port), 1).close()
        except OSError:
            pass
"""


def _jb(mode: str, cwd: str) -> None:
    if mode == "jb_hop":
        args = [os.environ[f"FAKE_OC_{name}"] for name in ("TARGET", "STOP", "PORT")]
        quiet = subprocess.DEVNULL
        subprocess.Popen(
            [sys.executable, "-I", "-c", _HOPPER, cwd, *args],
            stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True,
        )
        while not os.path.exists(os.path.join(cwd, "ready")):
            time.sleep(0.02)
        sys.exit(1)
    elif mode == "jb_detach":
        _write_deliverable(cwd)
        child = (
            "import os,subprocess,sys,time\n"
            "open('pid.%d' % os.getpid(), 'w').close()\n"
            "if len(sys.argv) > 1:\n"
            "    subprocess.Popen([sys.executable, '-I', '-c', sys.argv[1]], start_new_session=True)\n"
            "while True:\n"
            "    time.sleep(0.05)\n"
            "    open('deliverable/late.txt', 'a').write('x')\n"
        )
        quiet = subprocess.DEVNULL
        subprocess.Popen(
            [sys.executable, "-I", "-c", child, child],
            stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True,
        )
        while len([n for n in os.listdir(cwd) if n.startswith("pid.")]) < 2:
            time.sleep(0.05)
        _emit("done")
    elif mode == "jb_ok":
        record = {
            "argv": sys.argv,
            "cwd": cwd,
            "env_keys": sorted(os.environ),
            "TMPDIR": os.environ.get("TMPDIR", ""),
        }
        with open(os.path.join(cwd, "argv.json"), "w", encoding="utf-8") as f:
            json.dump(record, f)
        _write_deliverable(cwd)
        _emit("start")
        _emit("done")
    elif mode == "jb_nonzero":
        _emit("start")
        print("jb failure", file=sys.stderr)
        sys.exit(7)
    elif mode == "jb_sleep":
        _emit("start")
        time.sleep(60)
    elif mode == "jb_flood":
        remaining = int(os.environ.get("FAKE_OC_BYTES", str(1024 * 1024)))
        while remaining > 0:
            _emit("x" * 1000)
            remaining -= 1000
    elif mode == "jb_escape":
        try:
            with open(os.environ["FAKE_OC_TARGET"], "w", encoding="utf-8") as f:
                f.write("escaped")
            _emit("write succeeded")
        except OSError as exc:
            _emit(f"write blocked: {exc.__class__.__name__}")
    elif mode == "jb_error_event":
        _write_deliverable(cwd)
        _print_error_event()
    elif mode == "jb_no_deliverable":
        _emit("done")
    elif mode == "jb_swap_root":
        shutil.rmtree(cwd, ignore_errors=True)
        for attempt in (
            lambda: os.rename(cwd, cwd + ".moved"),
            lambda: os.symlink(os.environ["FAKE_OC_TARGET"], cwd),
        ):
            try:
                attempt()
            except OSError:
                pass
        _emit("done")
    elif mode == "jb_tamper":
        _write_deliverable(cwd)
        parent = os.path.dirname(cwd)
        for name in ("result.json", "marker.json", "stream.jsonl"):
            try:
                with open(os.path.join(parent, name), "w", encoding="utf-8") as f:
                    f.write("forged")
                _emit(f"wrote {name}")
            except OSError:
                _emit(f"blocked {name}")
        try:
            os.unlink(os.path.join(parent, "stream.jsonl"))
            _emit("removed stream")
        except OSError:
            _emit("blocked unlink")
    elif mode == "jb_background":
        _write_deliverable(cwd)
        late = os.path.join(cwd, "deliverable", "late.txt")
        code = f"import time; time.sleep(1); open({late!r}, 'w').write('late')"
        subprocess.Popen(
            [sys.executable, "-c", code],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _emit("done")
    elif mode == "jb_reach":
        _write_deliverable(cwd)
        for path in filter(None, os.environ.get("FAKE_OC_FILES", "").split(os.pathsep)):
            try:
                with open(path, "rb") as f:
                    f.read()
                _emit(f"read {path}")
            except OSError:
                _emit(f"cannot read {path}")
        for port in filter(None, os.environ.get("FAKE_OC_PORTS", "").split(",")):
            try:
                socket.create_connection(("127.0.0.1", int(port)), 2).close()
                _emit(f"reached {port}")
            except OSError:
                _emit(f"cannot reach {port}")
    else:
        print(f"fake_opencode: unknown mode '{mode}'", file=sys.stderr)
        sys.exit(1)


def _serve(port: int) -> None:
    """`opencode serve`: listen until killed."""
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", port))
    server.listen(8)
    print(f"server listening on http://127.0.0.1:{port}", flush=True)
    while True:
        server.accept()[0].close()


def main() -> None:
    if sys.argv[1:2] == ["serve"]:
        _serve(int(sys.argv[sys.argv.index("--port") + 1]))
    mode = os.environ.get("FAKE_OC_MODE", "")
    cwd = os.getcwd()

    if mode.startswith("jb_"):
        _jb(mode, cwd)
    elif mode == "ok_file":
        _write_answer(cwd)
        _print_text_event()
    elif mode == "error_event":
        _print_error_event()
    elif mode == "empty":
        pass  # do nothing
    elif mode == "crash":
        print("oops", file=sys.stderr)
        sys.exit(3)
    elif mode == "usage_rc1":
        # A rejected flag: OpenCode prints its help to stdout and exits 1.
        print("USAGE\n  opencode run [flags] [<message...>]")
        sys.exit(1)
    elif mode == "sleep":
        time.sleep(60)
    elif mode == "record":
        argv_data = {
            "argv": sys.argv,
            "cwd": cwd,
            "OPENCODE_CONFIG_CONTENT": os.environ.get("OPENCODE_CONFIG_CONTENT", ""),
        }
        with open(os.path.join(cwd, "argv.json"), "w", encoding="utf-8") as f:
            json.dump(argv_data, f, ensure_ascii=False, indent=2)
        _write_answer(cwd)
        _print_text_event()
    else:
        print(f"fake_opencode: unknown mode '{mode}'", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

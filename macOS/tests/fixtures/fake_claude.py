"""Fake Claude CLI with output, exit status, and delay controlled by its environment.

FAKE_CLAUDE_STDOUT and FAKE_CLAUDE_STDERR override the reply and diagnostics.
FAKE_CLAUDE_RC sets the exit code and FAKE_CLAUDE_SLEEP sets the delay in seconds.
FAKE_CLAUDE_RECORD records argv, stdin, and the names of inherited environment variables.
FAKE_CLAUDE_CHILD starts a sleeping child and includes its PID in the record.
FAKE_CLAUDE_DETACHED starts a new session that keeps updating the given marker file.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

# Keep above the detached-child tests' 15 s timeout and below their 30 s normal-exit limit.
MARKER_WAIT_SECONDS = 20


def _write_marker(path: str) -> None:
    with open(path, "wb", buffering=0) as marker:
        for _ in range(1200):
            marker.write(b".")
            time.sleep(0.05)


def main() -> int:
    stdin = sys.stdin.buffer.read().decode("utf-8")
    record = {
        "argv": sys.argv[1:], "stdin": stdin, "env": sorted(os.environ),
        "run_token": os.environ.get("HARNESS2_RUN_TOKEN"),
    }
    if os.environ.get("FAKE_CLAUDE_CHILD"):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        record["child_pid"] = child.pid
    if marker := os.environ.get("FAKE_CLAUDE_DETACHED"):
        child = subprocess.Popen(
            [sys.executable, __file__, "--write-marker", marker],
            start_new_session=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        record["child_pid"] = child.pid
    if path := os.environ.get("FAKE_CLAUDE_RECORD"):
        Path(path).write_text(json.dumps(record), encoding="utf-8")
    if marker:
        deadline = time.monotonic() + MARKER_WAIT_SECONDS
        while not Path(marker).is_file():
            if time.monotonic() >= deadline:
                raise RuntimeError("detached child did not write its marker")
            time.sleep(0.01)

    time.sleep(float(os.environ.get("FAKE_CLAUDE_SLEEP", "0")))
    default_reply = '{"subtype":"success","result":"ok","total_cost_usd":0.02}'
    sys.stdout.write(os.environ.get("FAKE_CLAUDE_STDOUT", default_reply))
    sys.stderr.write(os.environ.get("FAKE_CLAUDE_STDERR", ""))
    return int(os.environ.get("FAKE_CLAUDE_RC", "0"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--write-marker"]:
        _write_marker(sys.argv[2])
    else:
        sys.exit(main())

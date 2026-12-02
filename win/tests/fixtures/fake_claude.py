"""Fake `claude` CLI for tests. It never runs the real one.

Behaviour comes from environment variables:
    FAKE_CLAUDE_STDOUT  text to print on stdout (default: empty)
    FAKE_CLAUDE_STDERR  text to print on stderr (default: empty)
    FAKE_CLAUDE_RC      exit code (default 0)
    FAKE_CLAUDE_SLEEP   seconds to sleep before answering (default 0)
    FAKE_CLAUDE_RECORD  file to write {"argv": [...], "stdin": "..."} into
"""

import json
import os
import sys
import time


def main() -> int:
    # Text-mode stdin on Windows turns "\n" into "\r\n" on the way in; undo that so the
    # record shows exactly what the proposer meant to send.
    stdin = sys.stdin.buffer.read().decode("utf-8", errors="replace").replace("\r\n", "\n")
    record = os.environ.get("FAKE_CLAUDE_RECORD")
    if record:
        with open(record, "w", encoding="utf-8") as fh:
            json.dump({"argv": sys.argv[1:], "stdin": stdin}, fh)
    sleep = float(os.environ.get("FAKE_CLAUDE_SLEEP") or 0)
    if sleep:
        time.sleep(sleep)
    sys.stdout.write(os.environ.get("FAKE_CLAUDE_STDOUT", ""))
    sys.stderr.write(os.environ.get("FAKE_CLAUDE_STDERR", ""))
    sys.stdout.flush()
    sys.stderr.flush()
    return int(os.environ.get("FAKE_CLAUDE_RC") or 0)


if __name__ == "__main__":
    sys.exit(main())

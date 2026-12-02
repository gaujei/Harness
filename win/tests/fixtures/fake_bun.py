"""Fake `bun` for tests. It never runs the real one.

Behaviour comes from environment variables:
    FAKE_BUN_ANSWER     if set, write this text to output/answer.md under the working directory
    FAKE_BUN_STDOUT     text to print on stdout (default: empty)
    FAKE_BUN_STDERR     text to print on stderr (default: empty)
    FAKE_BUN_RC         exit code (default 0)
    FAKE_BUN_SLEEP      seconds to sleep before answering (default 0)
    FAKE_BUN_RECORD     file to write {"argv", "cwd", "env"} into (env: the few keys the proposer sets)
"""

import json
import os
import sys
import time

RECORDED_ENV = ("OPENCODE_PERMISSION", "XDG_DATA_HOME", "XDG_STATE_HOME")


def main() -> int:
    record = os.environ.get("FAKE_BUN_RECORD")
    if record:
        with open(record, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "argv": sys.argv[1:],
                    "cwd": os.getcwd(),
                    "env": {k: os.environ.get(k) for k in RECORDED_ENV},
                },
                fh,
            )
    sleep = float(os.environ.get("FAKE_BUN_SLEEP") or 0)
    if sleep:
        time.sleep(sleep)
    answer = os.environ.get("FAKE_BUN_ANSWER")
    if answer is not None:
        os.makedirs("output", exist_ok=True)
        with open(os.path.join("output", "answer.md"), "w", encoding="utf-8") as fh:
            fh.write(answer)
    sys.stdout.write(os.environ.get("FAKE_BUN_STDOUT", ""))
    sys.stderr.write(os.environ.get("FAKE_BUN_STDERR", ""))
    sys.stdout.flush()
    sys.stderr.flush()
    return int(os.environ.get("FAKE_BUN_RC") or 0)


if __name__ == "__main__":
    sys.exit(main())

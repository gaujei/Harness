#!/usr/bin/env python3
# Copyright 2026 Harness² Windows Adaptation Contributors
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
"""

import json
import os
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


def main() -> None:
    mode = os.environ.get("FAKE_OC_MODE", "")
    cwd = os.getcwd()

    if mode == "ok_file":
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

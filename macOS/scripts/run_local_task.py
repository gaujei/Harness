#!/usr/bin/env python3
"""Run one planned task (PR-xx) through the local model, edit-only.

The local model runs under OpenCode with the sandbox permission profile from
`harness2/core/sandbox.py`: edits allowed inside this repo, shell denied, nothing outside the
repo. The model is told to update its own task status to 🔍 待審查 and nothing else. Tests are
run afterwards by the cloud reviewer, never by this script.

Usage (from git/macOS, with the venv active or .venv/bin/python):
    .venv/bin/python scripts/run_local_task.py PR-01
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLAN = REPO / "docs" / "開發計畫書.md"
DEFAULT_MODEL = "lmstudio-community/qwen3.6-35b-a3b-mlx"
BASE_URL = "http://127.0.0.1:1234/v1"

sys.path.insert(0, str(REPO))
from harness2.core import sandbox  # noqa: E402


def list_model_ids(base_url: str) -> list[str]:
    """Model ids served by the OpenAI-compatible endpoint.

    Kept local so this script runs before PR-02.
    """
    import urllib.request

    with urllib.request.urlopen(f"{base_url}/models", timeout=5) as r:
        return [m["id"] for m in json.load(r).get("data", [])]


def task_section(task: str) -> str:
    text = PLAN.read_text(encoding="utf-8")
    m = re.search(rf"^#### {re.escape(task)} ｜.*?(?=^#### |^---$|\Z)", text, re.S | re.M)
    if not m:
        raise SystemExit(f"task {task} not found in {PLAN}")
    return m.group(0).strip()


def build_prompt(task: str, note: str = "") -> str:
    feedback = (
        f"\nReviewer feedback from the previous attempt "
        f"(fix exactly these, nothing else):\n{note}\n"
        if note else ""
    )
    return (
        f"You are the local executor for task {task} of this repository's development plan.\n"
        f"The full task specification is in docs/開發計畫書.md. "
        f"Its text is reproduced here:\n\n"
        f"{task_section(task)}\n\n"
        f"{feedback}"
        "Rules:\n"
        "- Edit ONLY the files listed under 修改檔案 for this task.\n"
        "- Follow the 步驟 exactly. Do not add features that are not in the spec.\n"
        "- You cannot run shell commands or tests. Do not try.\n"
        f"- When the edits are finished, change the 狀態 line of {task} "
        "in docs/開發計畫書.md "
        "to `- **狀態**: 🔍 待審查`, and fill its 完成紀錄 with the changed file names.\n"
        "- Do NOT set the status to ✅. The cloud reviewer does that after running tests.\n"
        "- If blocked, set 狀態 to ⛔ and write the problem in 阻塞紀錄, then stop.\n"
        "- Finish with a short reply listing the changed files."
    )


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("task", help="task id, e.g. PR-01")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--note", default="", help="reviewer feedback to fix in a retry")
    args = ap.parse_args()

    ids = list_model_ids(BASE_URL)
    if args.model not in ids:
        print(f"model {args.model!r} is not served at {BASE_URL}; served: {ids}", file=sys.stderr)
        return 2

    cfg = sandbox.sandbox_config(REPO, BASE_URL, ids)
    state = Path.home() / ".cache" / "harness2-local" / args.task
    state.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("OPENCODE_PERMISSION",)}
    env.update(
        {
            "OPENCODE_CONFIG_CONTENT": cfg,
            "XDG_DATA_HOME": str(state / "data"),
            "XDG_STATE_HOME": str(state / "state"),
        }
    )
    argv = [
        "opencode", "run", "--standalone", "--auto",
        "--model", f"lmstudio/{args.model}", "--format", "json",
        build_prompt(args.task, args.note),
    ]
    log = state / "transcript.jsonl"
    print(f"running {args.task} with {args.model} in {REPO} (timeout {args.timeout}s)")
    try:
        p = subprocess.run(
            argv, cwd=REPO, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=args.timeout,
        )
        out, err, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err, rc = f"timeout after {args.timeout}s", 124
    log.write_text(out, encoding="utf-8")
    tools = [
        json.loads(l)["part"].get("tool")
        for l in out.splitlines()
        if '"type":"tool_use"' in l
    ]
    print(f"exit={rc} tool_calls={len(tools)} transcript={log}")
    if err.strip():
        print("stderr tail:", err.strip()[-300:])
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

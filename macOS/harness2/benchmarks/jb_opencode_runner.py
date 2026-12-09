# Copyright 2026 Google LLC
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

"""One JobBench rollout with OpenCode (runner plan, T2).

Run directory layout:

    task/          copy of the task folder
    harness/       copy of the harness used for this run
    deliverable/   what the solver hands in
    AGENTS.md      the harness prose, appended to OpenCode's own system prompt
    stream.jsonl   solver stdout (OpenCode JSON events)
    result.json    written by run_bounded
    marker.json    present only when the output was preserved completely

The solver runs inside the OS write boundary (``sandbox.wrap_solver``) with a scrubbed
environment, without ``--auto``, and with OpenCode's shell and web tools denied. It can
write anywhere under the run directory, including these files.

Command line (runner plan, T4):

    python -m harness2.benchmarks.jb_opencode_runner <task_id> <model> <run_dir>

Exit codes:
    0  solver succeeded and its output was preserved completely
    2  invalid argument, unknown task, or run directory not empty
    3  the solver could not be launched, or an internal error
    4  timeout
    5  solver exited non-zero
    6  output incomplete or marker missing (takes priority over 4 and 5)

A permission prompt is not recognised as such; it ends as 4 or 5 if it stalls or fails the
solver.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
from pathlib import Path

from .. import config
from ..core import sandbox
from ..core.run_outcome import run_bounded
from ..substrate.opencode import OPENCODE_SURFACE, _provider_keys
from .jobbench import JobBenchAdapter

BASE_HARNESS = Path(__file__).resolve().parents[1] / "third_party" / "jb_runner" / (
    "harness_baseline_oc"
)
DEFAULT_TIMEOUT = 1800.0
DEFAULT_DRAIN_GRACE = 5.0
DEFAULT_MAX_BYTES = 50 * 1024 * 1024

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_INTERNAL = 3
EXIT_TIMEOUT = 4
EXIT_SOLVER_FAILED = 5
EXIT_INCOMPLETE = 6

PROMPT_SUFFIX = (
    "\n\n---\nThe task's input files are in the `task/` directory. "
    "Save every deliverable file into the `deliverable/` directory."
)


def _require_plain_tree(root: Path) -> None:
    """Refuse symlinks: copying one could pull a file from outside the tree into the run."""
    if not root.is_dir():
        raise FileNotFoundError(f"not a directory: {root}")
    if root.is_symlink():
        raise ValueError(f"symlink not allowed: {root}")
    for dirpath, dirnames, filenames in os.walk(root):
        for name in (*dirnames, *filenames):
            path = Path(dirpath) / name
            if path.is_symlink():
                raise ValueError(f"symlink not allowed: {path}")


def _install_harness(harness: Path, run_dir: Path) -> None:
    """Place the harness where OpenCode looks for it."""
    prose = [
        (harness / name).read_text(encoding="utf-8").strip()
        for name in OPENCODE_SURFACE.always_on
        if (harness / name).is_file()
    ]
    if not (harness / "systemprompt.md").is_file():
        raise ValueError(f"harness has no systemprompt.md: {harness}")
    (run_dir / "AGENTS.md").write_text(
        "\n\n---\n\n".join(p for p in prose if p) + "\n", encoding="utf-8"
    )
    for skill in harness.glob("skills/*/SKILL.md"):
        shutil.copytree(skill.parent, run_dir / ".opencode" / "skills" / skill.parent.name)
    for agent in harness.glob("sub_agents/*/AGENT.md"):
        target = run_dir / ".opencode" / "agent" / f"{agent.parent.name}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(agent, target)
    for plugin in harness.glob("plugin/*.ts"):
        target = run_dir / ".opencode" / "plugin" / plugin.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(plugin, target)
    scripts = [p for p in harness.glob("scripts/*") if p.is_file() and p.name != "README.md"]
    for script in scripts:
        (run_dir / "scripts").mkdir(exist_ok=True)
        shutil.copyfile(script, run_dir / "scripts" / script.name)


def _opencode_config(run_dir: Path, model: str) -> str:
    """``OPENCODE_CONFIG_CONTENT``: the permission block, plus the local provider if used."""
    value = {"$schema": sandbox.SCHEMA_URL, "permission": sandbox.permission_block(run_dir)}
    provider, _, model_id = model.partition("/")
    if provider == "lmstudio" and model_id:
        value["provider"] = sandbox.provider_block(config.LOCAL_BASE_URL, [model_id])
    return json.dumps(value)


def run_rollout(
    task_folder: Path,
    run_dir: Path,
    *,
    model: str,
    base_harness: Path,
    timeout: float,
    drain_grace: float,
    max_bytes: int,
) -> dict:
    """Run one rollout and return the dict written to ``result.json``.

    ``run_dir`` must be new or empty: earlier results are never overwritten. Problems found
    before launch raise (ValueError, FileNotFoundError, FileExistsError, SandboxUnavailable);
    a launched solver's outcome, including failure and timeout, is in the returned dict.
    """
    task_folder, run_dir, base_harness = Path(task_folder), Path(run_dir), Path(base_harness)
    if not model:
        raise ValueError("model is required")
    _require_plain_tree(task_folder)
    _require_plain_tree(base_harness)
    instructions = (task_folder / "TASK_INSTRUCTIONS.txt").read_text(encoding="utf-8")

    run_dir = run_dir.resolve()
    for source in (task_folder.resolve(), base_harness.resolve()):
        if run_dir.is_relative_to(source):
            raise ValueError(f"run_dir must not be inside {source}")
    run_dir.mkdir(parents=True, exist_ok=True)
    if any(run_dir.iterdir()):
        raise FileExistsError(f"run directory is not empty: {run_dir}")

    shutil.copytree(task_folder, run_dir / "task")
    shutil.copytree(base_harness, run_dir / "harness")
    (run_dir / "deliverable").mkdir()
    _install_harness(run_dir / "harness", run_dir)

    # `--standalone`: a shared background server would run outside the sandbox.
    argv = [
        config.OPENCODE_BIN, "run", "--standalone", "--model", model, "--format", "json",
        instructions + PROMPT_SUFFIX,
    ]
    extra_env = {k: os.environ[k] for k in _provider_keys(model) if k in os.environ}
    extra_env.update(
        {
            "OPENCODE_CONFIG_CONTENT": _opencode_config(run_dir, model),
            # OpenCode's own state must live inside the write boundary.
            "XDG_DATA_HOME": str(run_dir / ".ocdata"),
            "XDG_STATE_HOME": str(run_dir / ".ocstate"),
        }
    )
    argv, env = sandbox.wrap_solver(argv, run_dir, extra_env)
    return run_bounded(
        argv,
        cwd=run_dir,
        env=env,
        timeout=timeout,
        drain_grace=drain_grace,
        max_bytes=max_bytes,
        stdout_name="stream.jsonl",
    )


def _positive_seconds(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return value


def _positive_int(text: str) -> int:
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m harness2.benchmarks.jb_opencode_runner",
        description="Run one JobBench task with OpenCode in a sandbox.",
    )
    parser.add_argument("task_id", help="<profession>/<taskN>")
    parser.add_argument("model", help="provider/model, e.g. lmstudio/<id>")
    parser.add_argument("run_dir", type=Path, help="new or empty directory for this run")
    parser.add_argument("--dataset-root", type=Path, help="default: the configured JobBench repo")
    parser.add_argument("--harness", type=Path, default=BASE_HARNESS)
    parser.add_argument("--timeout", type=_positive_seconds, default=DEFAULT_TIMEOUT)
    parser.add_argument("--drain-grace", type=_positive_seconds, default=DEFAULT_DRAIN_GRACE)
    parser.add_argument("--max-bytes", type=_positive_int, default=DEFAULT_MAX_BYTES)
    return parser


def exit_code(result: dict, run_dir: Path) -> int:
    """Map a ``run_rollout`` result to the exit code."""
    # A process that never started has no output to be incomplete about.
    if result["status"] == "launch_error":
        return EXIT_INTERNAL
    if not result["output_complete"] or not (run_dir / "marker.json").is_file():
        return EXIT_INCOMPLETE
    if result["status"] == "timeout":
        return EXIT_TIMEOUT
    return EXIT_OK if result["status"] == "success" else EXIT_SOLVER_FAILED


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:  # argparse has already printed the message
        return int(exc.code or 0)

    def fail(code: int, message: str) -> int:
        print(f"jb_opencode_runner: {message}", file=sys.stderr)
        return code

    try:
        task_folder = JobBenchAdapter(args.dataset_root).task_files(args.task_id)
    except (ValueError, FileNotFoundError) as exc:
        return fail(EXIT_USAGE, str(exc))
    except Exception as exc:
        return fail(EXIT_INTERNAL, f"{type(exc).__name__}: {exc}")
    if not args.model.strip():
        return fail(EXIT_USAGE, "model is required")
    # Checked here because sandbox-exec would turn a missing binary into a solver failure.
    if shutil.which(config.OPENCODE_BIN) is None:
        return fail(EXIT_INTERNAL, f"opencode not found: {config.OPENCODE_BIN}")

    try:
        result = run_rollout(
            task_folder,
            args.run_dir,
            model=args.model,
            base_harness=args.harness,
            timeout=args.timeout,
            drain_grace=args.drain_grace,
            max_bytes=args.max_bytes,
        )
    except FileExistsError as exc:
        return fail(EXIT_USAGE, str(exc))
    except Exception as exc:
        return fail(EXIT_INTERNAL, f"{type(exc).__name__}: {exc}")

    code = exit_code(result, args.run_dir)
    if code != EXIT_OK:
        reason = result["incomplete_reason"] or f"returncode {result['returncode']}"
        return fail(code, f"{result['status']}: {reason}")
    return code


if __name__ == "__main__":
    sys.exit(main())

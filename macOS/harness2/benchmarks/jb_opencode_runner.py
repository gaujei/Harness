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

    stream.jsonl   solver stdout (OpenCode JSON events)
    stderr.txt     solver stderr
    result.json    the outcome
    marker.json    present only when the output was preserved completely
    work/          the solver's working directory, the only place it can write
                   (called work.<random> while it runs)
      task/          copy of the task folder
      harness/       copy of the harness used for this run
      deliverable/   what the solver hands in
      AGENTS.md      the harness prose, appended to OpenCode's own system prompt

The solver runs inside the OS sandbox (``sandbox.wrap_solver``) with a scrubbed
environment, without ``--auto``, and with OpenCode's web tools denied. Shell commands are
allowed, so it can run any program: the sandbox is the boundary. It can write
only to ``work/``. It cannot read home directories, mounted volumes, the task's source
directory or the rest of the run directory. The files that record the outcome are outside
``work/``, so the solver cannot change them.

Its only network access is the local model server (so only ``lmstudio/`` and ``ollama/``
models work) and one port for OpenCode itself: a server is started inside the sandbox on that
port, with a random password, and the run connects to it. (``--standalone`` would pick its own
port, which would mean opening every port.)

Other machines can reach a solver that listens on that port unless the firewall rule in
``scripts/jb-pf.conf`` is on. The runner cannot check this (reading the rules needs root).

A solver that exits 0 still counts as failed if its event stream reports an error or if it
left no deliverable.

Command line (runner plan, T4):

    python -m harness2.benchmarks.jb_opencode_runner <task_id> <model> <run_dir>

Exit codes:
    0  solver succeeded, handed in a deliverable, and its output was preserved completely
    2  invalid argument, unknown task, or run directory not empty
    3  the solver could not be launched, or an internal error
    4  timeout
    5  solver exited non-zero, reported an error, or left no deliverable
    6  output incomplete or marker missing (takes priority over 4 and 5)

A permission prompt is not recognised as such; it ends as 4 or 5 if it stalls or fails the
solver.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import secrets
import shlex
import shutil
import socket
import stat
import sys
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import urlsplit

from .. import config
from ..core import sandbox
from ..core.run_outcome import _atomic_json, run_bounded
from ..substrate.opencode import OPENCODE_SURFACE, _provider_keys, iter_event_lines
from . import openai_relay
from .jobbench import JobBenchAdapter, _deliverables

BASE_HARNESS = Path(__file__).resolve().parents[1] / "third_party" / "jb_runner" / (
    "harness_baseline_oc"
)
DEFAULT_TIMEOUT = 1800.0
DEFAULT_DRAIN_GRACE = 5.0
DEFAULT_MAX_BYTES = 50 * 1024 * 1024
OLLAMA_PORT = 11434
# The ports OpenCode's server may use. The sandbox cannot stop a solver that listens on its
# port from being reached over the network, so the firewall rule in scripts/jb-pf.conf blocks
# this range. Keep the two in step.
SERVE_PORTS = range(47800, 47900)
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1", "0.0.0.0")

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
# The sandbox has no network, so what a task says to look up is handed over instead.
REFERENCE_NOTE = (
    "\nThere is no network access. Copies of the outside sources the task asks you to find "
    "are in the `reference/` directory."
)


Rubric = tuple[bytes | None, tuple[int, int] | None]


def _rubric_mark(task_folder: Path) -> Rubric:
    """The rubric's bytes and which file it is, taken once per run: moving it afterwards
    does not turn it into something that may be copied."""
    try:
        with open(Path(task_folder).parent / "RUBRICS.json", "rb") as source:
            info = os.fstat(source.fileno())
            return source.read(), (info.st_dev, info.st_ino)
    except FileNotFoundError:
        return None, None


def _reference_contents(root: Path, rubric: Rubric) -> Iterator[tuple[str, bytes]]:
    """(relative name, bytes) of every file under `root`, refusing anything that could stand
    for something outside it: a link of either kind, a special file, or the rubric. Each file
    is checked and read through one descriptor, so what was checked is what is returned."""
    answers, answers_file = rubric

    def failed(exc: OSError):
        raise exc

    top = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for folder, dirs, files, here in os.fwalk(".", dir_fd=top, onerror=failed):
            for name in dirs:
                if stat.S_ISLNK(os.stat(name, dir_fd=here, follow_symlinks=False).st_mode):
                    raise ValueError(f"symlink not allowed: {root / folder / name}")
            for name in sorted(files):
                path = root / folder / name
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                try:
                    fd = os.open(name, flags, dir_fd=here)
                except OSError as exc:
                    raise ValueError(f"cannot open reference file: {path}: {exc}") from exc
                with os.fdopen(fd, "rb") as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError(f"not a plain single-link file: {path}")
                    data = source.read()
                is_rubric = (info.st_dev, info.st_ino) == answers_file or data == answers
                if is_rubric or name.casefold() == "rubrics.json":
                    raise ValueError(f"the rubric may not be a reference file: {path}")
                yield path.relative_to(root).as_posix(), data
    finally:
        os.close(top)


def reference_dir(task_folder: Path, rubric: Rubric | None = None) -> Path | None:
    """The files the dataset ships for the solver to have searched for, or None. Only this
    one directory: the task folder's other neighbours hold the rubric."""
    found = Path(task_folder).parent / "files_required_to_search"
    if not (found.exists() or found.is_symlink()):
        return None
    _require_plain_tree(found)
    # Every file is checked, not only the first; a directory holding none hands over nothing.
    count = sum(1 for _ in _reference_contents(found, rubric or _rubric_mark(task_folder)))
    return found if count else None


def _copy_reference(reference: Path, target: Path, rubric: Rubric) -> list[str]:
    """Copy the reference files, checking again while reading. Returns their names."""
    target.mkdir()
    names = []
    for name, data in _reference_contents(reference, rubric):
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_bytes(data)
        names.append(name)
    return sorted(names)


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


def _script_doc(script: Path) -> str:
    """The first line of the script's docstring, if it starts with one."""
    text = script.read_text(encoding="utf-8", errors="replace")
    found = re.search(r'^\s*(?:"""|\'\'\')(.+)', text)
    line = found.group(1).strip().rstrip("\"'").strip() if found else ""
    return line[:120] or "helper script"


def _install_harness(harness: Path, run_dir: Path) -> None:
    """Place the harness where OpenCode looks for it."""
    prose = [
        (harness / name).read_text(encoding="utf-8").strip()
        for name in OPENCODE_SURFACE.always_on
        if (harness / name).is_file()
    ]
    if not (harness / "systemprompt.md").is_file():
        raise ValueError(f"harness has no systemprompt.md: {harness}")
    helpers = sorted(p for p in harness.glob("scripts/*.py") if not p.name.startswith("_"))
    if helpers:  # the solver would not otherwise know they exist
        prose.append(
            "# Helper scripts (run via the shell)\n\nDeterministic helpers are available "
            "in `./scripts`. Prefer them over hand-rolling the same logic:\n\n"
            + "\n".join(f"- `python3 scripts/{s.name}` — {_script_doc(s)}" for s in helpers)
        )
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


def _relay_for(model: str) -> openai_relay.Relay | None:
    """A relay for an openai/ model; None for a local one. Raises if paid use is not set up."""
    provider, _, model_id = model.partition("/")
    if provider != "openai" or not model_id:
        return None
    key, budget = openai_relay.configured()
    return openai_relay.Relay(key, model_id, budget)


def _opencode_config(run_dir: Path, model: str, relay: openai_relay.Relay | None = None) -> str:
    """``OPENCODE_CONFIG_CONTENT``: the permission block, plus the provider if one is needed."""
    # Shell commands are allowed: harness scripts and most deliverables need them. The OS
    # sandbox around the whole solver is what confines them.
    permission = sandbox.permission_block(run_dir, shell=True)
    value = {"$schema": sandbox.SCHEMA_URL, "permission": permission, **sandbox.provider_lock(model)}
    provider, _, model_id = model.partition("/")
    if provider == "lmstudio" and model_id:
        value["provider"] = sandbox.provider_block(config.LOCAL_BASE_URL, [model_id])
    elif relay is not None:
        # Declared here because a sandboxed OpenCode cannot fetch its model catalogue.
        value["provider"] = {
            "openai": {
                "npm": "@ai-sdk/openai",
                "options": {
                    "baseURL": f"http://127.0.0.1:{relay.port}/v1",
                    "apiKey": relay.token,
                },
                "models": {model_id: {"name": model_id, "tool_call": True, "reasoning": True}},
            }
        }
    return json.dumps(value)


def _model_port(model: str) -> int:
    """The port of the local server for `model`: the only network access a solver gets."""
    provider = model.partition("/")[0]
    if provider == "lmstudio":
        url = config.LOCAL_BASE_URL
        default = None  # whatever the URL's scheme implies
    elif provider == "ollama":
        url = os.environ.get("OLLAMA_HOST") or f"127.0.0.1:{OLLAMA_PORT}"
        default = OLLAMA_PORT
    else:
        raise ValueError(f"only local models (lmstudio/, ollama/) can run: {model!r}")
    parts = urlsplit(url if "://" in url else f"http://{url}")
    if parts.hostname not in _LOCAL_HOSTS:
        raise ValueError(f"the model server must be on this machine: {url!r}")
    return parts.port or default or (443 if parts.scheme == "https" else 80)


# Starts OpenCode's server, waits for it, runs the prompt against it. Both are inside the
# sandbox. $1 = opencode, $2 = port, $3 = model, $4 = prompt.
#
# Ready means our own server says it listens on that port. That something answers on the port
# is not enough: another program may have taken it after `_free_port` released it, and would
# be sent the prompt and the password.
_LAUNCH = """
"$1" serve --hostname 127.0.0.1 --port "$2" > server.log 2>&1 &
server=$!
tries=0
until kill -0 $server 2>/dev/null &&
    /usr/bin/grep -qxF "server listening on http://127.0.0.1:$2" server.log; do
  tries=$((tries + 1))
  if [ $tries -ge 150 ] || ! kill -0 $server 2>/dev/null; then
    echo "opencode server did not start:" >&2
    cat server.log >&2
    exit 1
  fi
  sleep 0.2
done
"$1" run --server "http://127.0.0.1:$2" --model "$3" --format json "$4"
status=$?
kill $server 2>/dev/null
exit $status
"""


def _within(path: Path, folder: Path) -> bool:
    """Whether `path` is `folder` or lies under it. By file identity, not spelling: the
    filesystem ignores case, so one directory has many names."""
    if not folder.exists():
        return path.is_relative_to(folder)
    return any(p.exists() and os.path.samefile(p, folder) for p in (path, *path.parents))


def _solver_venv(private: Iterable[Path]) -> Path | None:
    """The virtualenv of document libraries to open to the solver, or None without one.

    It is read back into the solver's view although it lies under a hidden directory, so one
    that would take anything private with it is refused.
    """
    venv = config.jb_solver_venv()
    if not (venv / "pyvenv.cfg").is_file():
        return None
    # A link would open whatever it leads to, whether it is the directory or one above it
    # inside the project. (How the project itself was reached does not matter.)
    real = venv.resolve()
    if real != config.ROOT.resolve() / venv.relative_to(config.ROOT):
        raise ValueError(f"the solver's virtualenv {venv} is reached through a symbolic link")
    venv = real
    for hidden in [*sandbox.private_roots(), *(Path(p).resolve() for p in private)]:
        if _within(hidden, venv):
            raise ValueError(f"the solver's virtualenv {venv} contains {hidden}")
    for hidden in (Path(p).resolve() for p in private):
        if _within(venv, hidden):
            raise ValueError(f"the solver's virtualenv {venv} is inside {hidden}")
    return venv


def _free_port() -> int:
    """A port in `SERVE_PORTS` that is free now, picked at random so runs rarely collide."""
    for port in random.sample(SERVE_PORTS, len(SERVE_PORTS)):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise RuntimeError(f"no free port in {SERVE_PORTS.start}-{SERVE_PORTS.stop - 1}")


def _reports_error(stream: Path) -> bool:
    """Whether the event stream contains a top-level error event.

    A "retry" event also carries an error, but one OpenCode is recovering from; if it gives up
    it reports an "error" event.
    """
    for line in iter_event_lines(stream):
        try:
            event = json.loads(line or "")
        except (ValueError, RecursionError):
            continue
        if not isinstance(event, dict) or event.get("type") == "retry":
            continue
        if event.get("type") == "error" or event.get("error"):
            return True
    return False


def run_rollout(
    task_folder: Path,
    run_dir: Path,
    *,
    model: str,
    base_harness: Path,
    timeout: float,
    drain_grace: float,
    max_bytes: int,
    private: Iterable[Path],
) -> dict:
    """Run one rollout and return the dict written to ``result.json``.

    ``private`` names more directories the solver must not read: the dataset (it holds the
    grading rubrics) and wherever other runs are kept. It is required so that no caller leaves
    them readable by omission.

    ``run_dir`` must be new or empty: earlier results are never overwritten. A "failed"
    result with returncode 0 carries ``failure_reason``. Problems found before launch raise (ValueError, FileNotFoundError, FileExistsError, SandboxUnavailable);
    a launched solver's outcome, including failure and timeout, is in the returned dict.
    """
    task_folder, run_dir, base_harness = Path(task_folder), Path(run_dir), Path(base_harness)
    if not model:
        raise ValueError("model is required")
    relay = _relay_for(model)
    port = relay.port if relay is not None else _model_port(model)
    _require_plain_tree(task_folder)
    _require_plain_tree(base_harness)
    rubric = _rubric_mark(task_folder)
    reference = reference_dir(task_folder, rubric)
    # Checked here because sandbox-exec would turn a missing binary into a solver failure.
    if shutil.which(config.OPENCODE_BIN) is None:
        raise FileNotFoundError(f"opencode not found: {config.OPENCODE_BIN}")
    instructions = (task_folder / "TASK_INSTRUCTIONS.txt").read_text(encoding="utf-8")

    run_dir = run_dir.resolve()
    for source in (task_folder.resolve(), base_harness.resolve()):
        if run_dir.is_relative_to(source):
            raise ValueError(f"run_dir must not be inside {source}")
    # Looked at before it is made: a process left by an earlier attempt here could create its
    # own old directory inside a run_dir that exists, but cannot create run_dir.
    if run_dir.exists() and any(run_dir.iterdir()):
        raise FileExistsError(f"run directory is not empty: {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=True)

    # The sandbox grants writing by path, and a process may survive the run (see sandbox.py).
    # So the solver works under a name used only once, renamed to `work` afterwards: what is
    # left running can then create nothing among these results, and cannot touch the next
    # attempt's files, which the host writes and would follow a planted link out of. (Files it
    # already has open in this attempt it can still write to.)
    work = run_dir / f"work.{secrets.token_hex(8)}"
    work.mkdir()
    (work / ".home").mkdir()
    shutil.copytree(task_folder, work / "task")
    shutil.copytree(base_harness, work / "harness")
    (work / "deliverable").mkdir()
    suffix = PROMPT_SUFFIX
    if reference is not None:
        reference_names = _copy_reference(reference, work / "reference", rubric)
        suffix += REFERENCE_NOTE
    _install_harness(work / "harness", work)

    # Never the shared background server: it would run outside the sandbox.
    server_port = _free_port()
    argv = [
        "/bin/sh", "-c", _LAUNCH, "sh",
        shutil.which(config.OPENCODE_BIN), str(server_port), model,
        instructions + suffix,
    ]
    extra_env = {k: os.environ[k] for k in _provider_keys(model) if k in os.environ}
    extra_env.update(
        {
            "OPENCODE_CONFIG_CONTENT": _opencode_config(work, model, relay),
            "OPENCODE_PASSWORD": secrets.token_urlsafe(32),
            # The real home is unreadable; OpenCode's config and state live in `work`.
            "HOME": str(work / ".home"),
            "XDG_CONFIG_HOME": str(work / ".occonfig"),
            "XDG_CACHE_HOME": str(work / ".occache"),
            "XDG_DATA_HOME": str(work / ".ocdata"),
            "XDG_STATE_HOME": str(work / ".ocstate"),
        }
    )
    # The task's directory holds its rubric next to the task folder.
    hidden = [task_folder.resolve().parent, run_dir, *private]
    venv = _solver_venv(hidden)
    if venv is not None:
        extra_env["VIRTUAL_ENV"] = str(venv)
        extra_env["PATH"] = f"{venv / 'bin'}{os.pathsep}{os.environ.get('PATH', os.defpath)}"
        # A login shell rebuilds PATH from the system's files; these are read after them.
        line = f"export PATH={shlex.quote(str(venv / 'bin'))}:\"$PATH\"\n"
        for profile in (".zprofile", ".bash_profile", ".profile"):
            (work / ".home" / profile).write_text(line, encoding="utf-8")
    argv, env = sandbox.wrap_solver(
        argv,
        work,
        extra_env,
        local_ports=[port],
        serve_ports=[server_port],
        private=hidden,
        readable=[] if venv is None else [venv],
    )
    try:
        if relay is not None:
            relay.__enter__()
        result = run_bounded(
            argv,
            cwd=work,
            output_dir=run_dir,
            env=env,
            timeout=timeout,
            drain_grace=drain_grace,
            max_bytes=max_bytes,
            stdout_name="stream.jsonl",
        )
    finally:
        # A command the solver started in its own session outlives the process group. This
        # catches ordinary leftovers, not one determined to stay (see sandbox.py).
        try:
            sandbox.kill_leftovers(work)
        finally:
            if relay is not None:
                relay.__exit__(None, None, None)
            work.rename(run_dir / "work")
    if relay is not None:
        # From the ledger: the totals of every run so far, not this run's alone.
        result["api_usage"] = {**relay.budget.used(), "refused": relay.refused[:20]}
        _atomic_json(run_dir / "result.json", result)
    if reference is not None:
        # Marks a score as obtained with more help than the official setup gives.
        result["reference_files"] = reference_names
        _atomic_json(run_dir / "result.json", result)
    if result["status"] == "success":
        reason = None
        if _reports_error(run_dir / "stream.jsonl"):
            reason = "the solver reported an error"
        elif not _deliverables(run_dir):
            reason = "no deliverable"
        if reason:
            result.update(status="failed", failure_reason=reason)
            _atomic_json(run_dir / "result.json", result)
    return result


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
        adapter = JobBenchAdapter(args.dataset_root)
        task_folder = adapter.task_files(args.task_id)
    except (ValueError, FileNotFoundError) as exc:
        return fail(EXIT_USAGE, str(exc))
    except Exception as exc:
        return fail(EXIT_INTERNAL, f"{type(exc).__name__}: {exc}")
    if not args.model.strip():
        return fail(EXIT_USAGE, "model is required")
    try:
        # An openai/ model goes through the relay; run_rollout says if that is not set up.
        if not args.model.startswith("openai/"):
            _model_port(args.model)
    except ValueError as exc:
        return fail(EXIT_USAGE, str(exc))

    try:
        result = run_rollout(
            task_folder,
            args.run_dir,
            model=args.model,
            base_harness=args.harness,
            timeout=args.timeout,
            drain_grace=args.drain_grace,
            max_bytes=args.max_bytes,
            private=adapter.private_dirs(),
        )
    except FileExistsError as exc:
        return fail(EXIT_USAGE, str(exc))
    except Exception as exc:
        return fail(EXIT_INTERNAL, f"{type(exc).__name__}: {exc}")

    code = exit_code(result, args.run_dir)
    if code != EXIT_OK:
        reason = (
            result["incomplete_reason"]
            or result.get("failure_reason")
            or f"returncode {result['returncode']}"
        )
        return fail(code, f"{result['status']}: {reason}")
    return code


if __name__ == "__main__":
    sys.exit(main())

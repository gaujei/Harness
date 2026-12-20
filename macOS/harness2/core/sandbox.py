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

"""Permission boundary for OpenCode sessions run by the proposer.

Verified 2026-12-03 against the Homebrew OpenCode v2.4.1 with `--auto`:

- The `OPENCODE_PERMISSION` environment variable is NOT honored: with it set, the model still
  wrote outside the working directory and ran shell commands there.
- A `permission` block inside `OPENCODE_CONFIG_CONTENT` IS honored. With
  `{"edit":"allow","bash":"deny","external_directory":{"*":"deny","<cwd>/**":"allow"}}`:
  writes inside the working directory succeed, writes outside are blocked, and shell commands
  are rejected.

Proposer sessions only need to read and edit files inside their working directory, so shell
access is denied for them. Rollouts that must execute code are not proposer sessions.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import pwd
import shutil
import signal
import subprocess
import time
from collections.abc import Iterable
from pathlib import Path

SCHEMA_URL = "https://opencode.ai/config.json"


def permission_block(cwd: Path | str, *, shell: bool = False) -> dict:
    """The OpenCode `permission` block that confines a session to `cwd`.

    `shell` allows shell commands. They are not bound by the rest of this block, so pass it
    only for a session that runs inside `solver_profile`, which is what then confines it.
    """
    root = str(Path(cwd).resolve())
    return {
        "edit": "allow",
        "bash": "allow" if shell else "deny",
        # Web access is a read of the outside world: deny it too (not the write boundary).
        "webfetch": "deny",
        "websearch": "deny",
        "external_directory": {"*": "deny", root: "allow", f"{root}/**": "allow"},
    }


def provider_block(base_url: str, model_ids: Iterable[str]) -> dict:
    """The OpenCode `provider` block that points OpenCode at an OpenAI-compatible endpoint."""
    ids = list(model_ids)
    if not ids:
        raise ValueError("at least one model id is required")
    return {
        "lmstudio": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "LM Studio (local)",
            "options": {"baseURL": base_url},
            "models": {mid: {"name": mid} for mid in ids},
        }
    }


def private_dirs(work: Path | str) -> dict[str, str]:
    """HOME and the XDG folders for one run, all inside its own working folder."""
    work = Path(work)
    names = {
        "HOME": ".home",
        "XDG_CONFIG_HOME": ".occonfig",
        "XDG_CACHE_HOME": ".occache",
        "XDG_DATA_HOME": ".ocdata",
        "XDG_STATE_HOME": ".ocstate",
    }
    for folder in names.values():
        (work / folder).mkdir(parents=True, exist_ok=True)
    (work / ".occonfig" / "opencode").mkdir(exist_ok=True)  # exists before writing is locked
    return {variable: str(work / folder) for variable, folder in names.items()}


def provider_lock(model: str) -> dict:
    """Config keys that allow only the provider of `model` (provider/id).

    One layer only: OpenCode lets an earlier config file (a project `opencode.json`, the global
    one) or a plugin override this, so callers must also keep such files out of the model's
    reach. The proposer does (project config off, settings folders read-only). The JobBench
    solver cannot: the evolved harness brings its own `.opencode/` and the solver has a shell,
    so there the barrier is the solver sandbox (no network but the local model and the relay,
    no keys). `substrate.opencode.run_env` has neither and no caller.

    Without them OpenCode may fall back to another provider it has a login for, a paid one
    included, when the model is not found or for side tasks such as titles. No model means no
    provider at all.
    """
    provider, _, model_id = model.partition("/")
    if not (provider and model_id):
        return {"enabled_providers": []}
    return {"enabled_providers": [provider], "model": model, "small_model": model}


def sandbox_config(
    cwd: Path | str, base_url: str, model_ids: Iterable[str], *, model: str | None = None
) -> str:
    """The full `OPENCODE_CONFIG_CONTENT` value for one proposer session."""
    return json.dumps(
        {
            "$schema": SCHEMA_URL,
            **(provider_lock(f"lmstudio/{model}") if model else {"enabled_providers": ["lmstudio"]}),
            "provider": provider_block(base_url, model_ids),
            "permission": permission_block(cwd),
        }
    )


# ---------------------------------------------------------------------------
# OS-level write boundary (macOS `sandbox-exec`).
#
# The OpenCode permission block above is not enough on its own: a proposer session was able
# to write to the parent of its working directory with an absolute path (2026-12-03). The
# Seatbelt profile below is enforced by the kernel, so it also covers shell commands and any
# path the model chooses. Verified 2026-12-03: writes inside the working directory succeed;
# writes outside it and to its parent fail with "Operation not permitted"; OpenCode still runs.
# ---------------------------------------------------------------------------

SANDBOX_EXEC = "/usr/bin/sandbox-exec"


class SandboxUnavailable(RuntimeError):
    """Raised instead of running an OpenCode session without the OS-level boundary."""


def _quote(path: Path | str) -> str:
    """A path as a Seatbelt string literal."""
    escaped = str(path).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def os_profile(work: Path | str) -> str:
    """Seatbelt profile: deny all file writes except under `work` and a few device nodes.

    `work` itself cannot be removed or renamed, so it cannot be swapped for a symlink that
    would redirect what the host later reads from it.
    """
    root = _quote(Path(work).resolve())
    return (
        "(version 1)\n"
        "(allow default)\n"
        "(deny file-write*)\n"
        f"(allow file-write* (subpath {root}))\n"
        f"(deny file-write-unlink (literal {root}))\n"
        '(allow file-write* (literal "/dev/null") (literal "/dev/tty") '
        '(literal "/dev/dtracehelper"))\n'
    )


def _owner_opencode_dirs() -> list[Path]:
    """Where the owner's own OpenCode keeps settings, logins and state (not the run's copies)."""
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)  # not $HOME, which a caller may have changed
    return [home / part / "opencode" for part in (".config", ".local/share", ".local/state", ".cache")]


def os_wrap_argv(
    argv: list[str],
    work: Path | str,
    *,
    local_ports: Iterable[int] = (),
    serve_ports: Iterable[int] = (),
    program: str | None = None,
) -> list[str]:
    """Run `argv` under `solver_profile` plus the limits for a proposer session.

    On top of what a solver gets: the model cannot write the run's OpenCode settings (`.home`,
    `.occonfig`), where a config or plugin would undo `provider_lock`, and nothing in the run
    can read the owner's own OpenCode folders, which hold the paid logins. `program` (default
    `argv[0]`) stays readable even if it is installed under a home folder. Refuses if
    sandbox-exec is missing.
    """
    root = Path(work).resolve()
    name = program or argv[0]
    locked = " ".join(f"(subpath {_quote(root / part)})" for part in (".home", ".occonfig"))
    hidden = " ".join(f"(subpath {_quote(path.resolve())})" for path in _owner_opencode_dirs())
    profile = solver_profile(
        work,
        local_ports=local_ports,
        serve_ports=serve_ports,
        readable=[Path(shutil.which(name) or name).absolute()],
    )
    rules = f"(deny file-write* {locked})\n(deny file-read* {hidden})\n"
    return _sandboxed(argv, profile + rules)


def _sandboxed(argv: list[str], profile: str) -> list[str]:
    if not Path(SANDBOX_EXEC).is_file():
        raise SandboxUnavailable(
            f"{SANDBOX_EXEC} not found; refusing to run an OpenCode session without the "
            "OS-level write boundary"
        )
    return [SANDBOX_EXEC, "-p", profile, *argv]


def os_env(env: dict[str, str], work: Path | str) -> dict[str, str]:
    """Point TMPDIR inside `work`: the sandbox allows writes only there, and OpenCode needs a
    temp directory."""
    tmp = Path(work) / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    out = dict(env)
    out["TMPDIR"] = str(tmp)
    return out


# Variables a solver may inherit. Everything else (API keys, tokens, cloud credentials, ...) is
# dropped: the solver runs model-written code, so it must not see the operator's secrets.
SOLVER_ENV_ALLOW = (
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TERM", "LANG", "TZ", "COLORTERM",
    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
)
SOLVER_ENV_ALLOW_PREFIX = ("LC_",)


def scrub_env(env: dict[str, str]) -> dict[str, str]:
    """Keep only the allow-listed variables of `env`."""
    return {
        k: v
        for k, v in env.items()
        if k in SOLVER_ENV_ALLOW or k.startswith(SOLVER_ENV_ALLOW_PREFIX)
    }


def private_roots() -> list[Path]:
    """Directories a solver may never read: every user's home and mounted volumes."""
    homes = [Path.home(), Path(pwd.getpwuid(os.getuid()).pw_dir)]
    return [*dict.fromkeys(p.resolve() for p in homes), Path("/Users"), Path("/Volumes")]


def _run_mark(work: Path | str) -> str:
    """A service name that only the sandbox of `work` may look up."""
    digest = hashlib.sha256(os.fsencode(Path(work).resolve())).hexdigest()
    return f"harness2.run.{digest[:32]}"


# The only devices a solver may open. Everything else under /dev is closed to it, above all the
# terminals: they belong to the user, so it could otherwise read what is typed into any of
# them, passwords included. /dev/tty is left out for the same reason. /dev/fd only reaches the
# files a process already has open.
SOLVER_DEVICES = ("/dev/null", "/dev/zero", "/dev/random", "/dev/urandom", "/dev/dtracehelper")


def solver_profile(
    work: Path | str,
    *,
    local_ports: Iterable[int] = (),
    serve_ports: Iterable[int] = (),
    private: Iterable[Path | str] = (),
    readable: Iterable[Path | str] = (),
) -> str:
    """`os_profile` plus the limits for a solver, which runs model-written code.

    It cannot read file contents under `private_roots()` or under `private`, except inside
    `work`. It has no network apart from outgoing connections to `local_ports` on this
    machine, and `serve_ports`, on which it may also listen (for a server of its own). It cannot look up any system service: such services act outside the sandbox and
    would hand it the clipboard, keychain items or preference files it cannot read itself.
    Apple Events, opening applications and creating launchd jobs are denied as well. Of the
    devices it can open only `SOLVER_DEVICES`, and it cannot connect to hardware drivers
    through IOKit. It can
    signal and inspect only processes in its own sandbox, so it cannot stop other programs or
    read the host's environment. Other places, such as /private/tmp, stay readable, and so
    does the home of another account kept outside /Users. `readable` directories may be read
    although they are hidden otherwise; they stay read-only, and the caller vouches that they
    hold nothing private.
    """
    hidden = [*private_roots(), *(Path(p).resolve() for p in private)]
    serve_ports = [int(p) for p in serve_ports]
    listen = [
        f'(allow {operation} (local ip "localhost:{port}"))'
        for port in serve_ports
        for operation in ("network-bind", "network-inbound")
    ]
    devices = " ".join(f"(literal {_quote(d)})" for d in SOLVER_DEVICES)
    rules = [
        "(deny file-read-data " + " ".join(f"(subpath {_quote(p)})" for p in hidden) + ")",
        # Later rules win, so this re-opens `work` even when it is under a hidden directory.
        f"(allow file-read-data (subpath {_quote(Path(work).resolve())}))",
        *(f"(allow file-read-data (subpath {_quote(Path(p).resolve())}))" for p in readable),
        '(deny file-read-data file-write* file-ioctl (subpath "/dev"))',
        f'(allow file-read-data file-write* file-ioctl {devices} (subpath "/dev/fd"))',
        "(deny network*)",
        *(
            f'(allow network-outbound (remote ip "localhost:{int(p)}"))'
            for p in (*local_ports, *serve_ports)
        ),
        *listen,
        "(deny appleevent-send)",
        "(deny lsopen)",
        "(deny job-creation)",
        # Drivers, the keyboard's among them. Programs working on files need none of them.
        # Changing a driver's settings needs no open connection, so it is named too, and
        # `iokit-open*` does not cover `iokit-open-service`.
        "(deny iokit-open*)",
        "(deny iokit-open-service)",
        "(deny iokit-set-properties)",
        "(deny user-preference-read)",
        "(deny mach-lookup)",
        # No service has this name, so this grants nothing. It is how `kill_leftovers`
        # recognises the processes of this run.
        f"(allow mach-lookup (global-name {_quote(_run_mark(work))}))",
        "(deny signal)",
        "(allow signal (target same-sandbox))",
        "(deny process-info*)",
        "(allow process-info* (target same-sandbox))",
        # kern.procargs2 returns another process's arguments and environment.
        '(deny sysctl-read (sysctl-name-prefix "kern.proc"))',
    ]
    return os_profile(work) + "".join(f"{rule}\n" for rule in rules)


def wrap_solver(
    argv: list[str],
    work: Path | str,
    extra_env: dict[str, str] | None = None,
    *,
    local_ports: Iterable[int] = (),
    serve_ports: Iterable[int] = (),
    private: Iterable[Path | str] = (),
    readable: Iterable[Path | str] = (),
) -> tuple[list[str], dict[str, str]]:
    """Wrap a solver launch (OpenCode or codex, via a benchmark runner) in `solver_profile`.

    Returns the sandboxed argv and a scrubbed environment (allow-list only, plus `extra_env`
    given explicitly by the caller) whose TMPDIR is inside `work`. Raises SandboxUnavailable
    when sandbox-exec is missing, so the solver never runs unconfined.
    """
    env = scrub_env(dict(os.environ))
    env.update(extra_env or {})
    profile = solver_profile(
        work, local_ports=local_ports, serve_ports=serve_ports, private=private,
        readable=readable,
    )
    return _sandboxed(argv, profile), os_env(env, work)


# ---------------------------------------------------------------------------
# Cleaning up after a solver.
#
# Killing the solver's process group is not enough: a process can start its own session and
# outlive the run, still able to change the work directory while it is being read. Every
# descendant keeps the sandbox, though, and cannot leave it or apply another, so the kernel can
# tell which processes belong to a run: the sandboxed ones that may look up the run's own
# service name (see `_run_mark`) but not other names. What a process may write says too little:
# another sandboxed program can have been given the same directory.
#
# This is best effort. The processes are listed and then examined one by one, so one that keeps
# forking and exiting is gone before it is looked at, and survives. It stays confined, but
# nothing may assume a work directory is quiet: read it as if it were still being changed.
# ---------------------------------------------------------------------------

_FILTER_GLOBAL_NAME = 2


def _in_run(pid: int, mark: str) -> bool:
    """Whether `pid` runs under the solver profile that carries `mark`."""
    lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    quiet = ctypes.c_int.in_dll(lib, "SANDBOX_CHECK_NO_REPORT").value
    check = lib.sandbox_check
    # Only the fixed parameters: ctypes then passes the name as a variadic argument.
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    check.restype = ctypes.c_int

    def may_look_up(name: str) -> bool:
        kind = _FILTER_GLOBAL_NAME | quiet
        return check(pid, b"mach-lookup", kind, ctypes.c_char_p(name.encode())) == 0

    return check(pid, None, quiet) == 1 and may_look_up(mark) and not may_look_up(mark + ".not")


def _own_pids() -> list[int]:
    listing = subprocess.run(
        ["/bin/ps", "-x", "-o", "pid="], capture_output=True, text=True, check=True
    )
    return [int(p) for p in listing.stdout.split() if int(p) != os.getpid()]


def kill_leftovers(work: Path | str, *, timeout: float = 10.0) -> int:
    """Kill the processes found running in the solver sandbox of `work`; return how many.

    They are stopped first, so that none can start another while the rest are being found.
    A process that keeps replacing itself can go unnoticed. Raises RuntimeError if processes
    are still being found after `timeout`.
    """
    mark = _run_mark(work)
    killed: set[int] = set()
    deadline = time.monotonic() + timeout
    while True:
        found = [p for p in _own_pids() if _in_run(p, mark)]
        if not found:
            return len(killed)
        if time.monotonic() > deadline:
            raise RuntimeError(f"processes of the run in {work} could not be stopped: {found}")
        for sig in (signal.SIGSTOP, signal.SIGKILL):
            for pid in found:
                try:
                    os.kill(pid, sig)
                    killed.add(pid)
                except ProcessLookupError:
                    pass
            if sig == signal.SIGSTOP:  # catch what was started before the stop took effect
                found = [p for p in _own_pids() if _in_run(p, mark)]
        time.sleep(0.05)

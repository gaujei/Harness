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

"""Improver sessions with file access in an isolated context workspace.

macOS adaptation notes:
    - Fully ported from upstream (Google LLC).
    - `ChannelSpec` imported from `spec.py` (CORE-SPEC-01).
    - Google Cloud Vertex API calls removed; not supported on macOS (upstream-only).
    - Helper functions (_parse_json, _opencode_stdout, _call_fingerprint) fully ported.

Claude CLI reads the mission from stdin and returns a JSON result. It uses the
user's subscription login, with built-in tools disabled by default and an
allow-listed environment.
OpenCode reads output/answer.md or the final message. The prompt is passed as the final
argv element, not on stdin, and empty replies raise an error.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import signal
import secrets
import stat
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .. import config
from . import opencode_server, sandbox
from .spec import ChannelSpec

SYSTEM_ARG_MAX = 120_000
_CLI_SYSTEM_HINT = "Follow the SYSTEM INSTRUCTIONS block at the top of the message."
_CLAUDE_ENV_EXTRA = (
    "HOME", "USER", "LOGNAME", "SHELL", "PATH", "LANG", "LC_ALL", "TERM", "TMPDIR",
    "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
    "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE",
)
_CLAUDE_AUTH_KEYS = ("apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "gcpAuthRefresh")
_CLAUDE_AUTH_PREFIXES = ("ANTHROPIC_", "OPENAI_", "AWS_", "GOOGLE_", "CLAUDE_CODE_USE_")
_RUN_TOKEN = "HARNESS2_RUN_TOKEN"

# macOS adaptation: concurrency control (no external config dependency)
MAX_CONCURRENCY = 4  # Default; can be overridden via environment variable
try:
    _max = int(__import__("os").environ.get("HARNESS2_PROPOSER_CONCURRENCY", str(MAX_CONCURRENCY)))
    MAX_CONCURRENCY = _max if _max > 0 else 4
except (ValueError, OSError):
    pass

_SEM = threading.BoundedSemaphore(MAX_CONCURRENCY) if MAX_CONCURRENCY > 0 else None


def _obj(d: dict, key: str) -> dict:
    """`d[key]` when it is a dict, else {}."""
    v = d.get(key)
    return v if isinstance(v, dict) else {}


def _token_pids(token: str, timeout: float) -> list[int]:
    """Find this user's processes carrying the launch token."""
    try:
        listing = subprocess.run(
            ["/bin/ps", "-axwwE", "-o", "pid=,uid=,command="],
            env={"LC_ALL": "C"}, capture_output=True, text=True, errors="replace",
            check=True, timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"could not inspect run processes with ps: {exc}") from exc
    marker = f"{_RUN_TOKEN}={token}"
    own_pid, own_uid = os.getpid(), os.geteuid()
    found = []
    for line in listing.stdout.splitlines():
        fields = line.split(maxsplit=2)
        if len(fields) == 3 and marker in fields[2].split():
            pid, uid = map(int, fields[:2])
            if pid > 0 and pid != own_pid and uid == own_uid:
                found.append(pid)
    return found


def _kill_token_leftovers(cwd: Path, token: str) -> None:
    deadline = time.monotonic() + 10.0
    found = []
    while (remaining := deadline - time.monotonic()) > 0:
        found = _token_pids(token, remaining)
        if not found:
            return
        denied = []
        for sig in (signal.SIGSTOP, signal.SIGKILL):
            for pid in found:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    if sig == signal.SIGKILL:
                        denied.append(pid)
        if denied:
            raise RuntimeError(f"processes of the run in {cwd} could not be stopped: {denied}")
        time.sleep(0.05)
    raise RuntimeError(f"processes of the run in {cwd} could not be stopped: {found}")


def _run_contained(
    argv: list[str],
    cwd: Path,
    env: dict[str, str],
    wall: float,
    *,
    input: str | None = None,
    sandboxed: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run in a new session and clean up its process group and marked descendants."""
    stdin = subprocess.DEVNULL if input is None else subprocess.PIPE
    encoding = {} if input is None else {"encoding": "utf-8", "errors": "replace"}
    token = secrets.token_hex(16)
    child_env = {**env, _RUN_TOKEN: token}
    if not sandboxed:
        # Refuse an unsandboxed launch when descendant inspection is unavailable.
        _token_pids(token, 10.0)
    try:
        with subprocess.Popen(
            argv, cwd=cwd, env=child_env, text=True, stdin=stdin,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
            **encoding,
        ) as p:
            try:
                out, err = p.communicate(input=input, timeout=wall)
            finally:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(p.pid, signal.SIGKILL)
                if sandboxed:
                    sandbox.kill_leftovers(cwd)
    finally:
        _kill_token_leftovers(cwd, token)
    return subprocess.CompletedProcess(argv, p.returncode, out, err)


def _claude_subscription_error(cwd: Path, env: dict[str, str]) -> str:
    for key in ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"):
        if key in os.environ:
            return f"Claude CLI requires subscription login: {key} is set"

    try:
        roots = [Path.home() / ".claude"]
    except RuntimeError:
        return "Claude CLI requires subscription login: could not determine the home directory"
    if alternate := env.get("CLAUDE_CONFIG_DIR"):
        roots.append(cwd / alternate)
    for root in dict.fromkeys(roots):
        for name in ("settings.json", "settings.local.json"):
            path = root / name
            prefix = f"Claude CLI requires subscription login: {path}"
            try:
                with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), encoding="utf-8") as f:
                    if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                        return f"{prefix} is not a regular settings file"
                    settings = json.load(f, parse_constant=_reject_json_constant)
            except FileNotFoundError:
                if path.is_symlink():
                    return f"{prefix} could not be read"
                continue
            except OSError:
                return f"{prefix} could not be read"
            except (ValueError, RecursionError):
                return f"{prefix} contains invalid JSON"
            if not isinstance(settings, dict):
                return f"{prefix} must contain a JSON object"
            for key in _CLAUDE_AUTH_KEYS:
                if key in settings:
                    return f"{prefix} contains {key}"
            overrides = settings.get("env", {})
            if not isinstance(overrides, dict):
                return f"{prefix} must contain a JSON object for env"
            for key in overrides:
                if key.startswith(_CLAUDE_AUTH_PREFIXES) or key.endswith(("_API_KEY", "_AUTH_TOKEN")):
                    return f"{prefix} contains a credential or provider override in env ({key})"
    return ""


def _read_answer(cwd: Path) -> str:
    """Read ``cwd/output/answer.md`` without following symlinks.

    The model that ran in *cwd* is untrusted, so the host must not follow
    a symbolic link when reading its output.  Returns the file contents or
    ``""`` when the path is missing, a symlink, or not a regular file.
    """
    try:
        dir_fd = os.open(
            str(cwd / "output"),
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
        )
    except OSError:
        return ""
    try:
        fd = os.open(
            "answer.md",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=dir_fd,
        )
    except OSError:
        os.close(dir_fd)
        return ""
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return ""
        parts: list[bytes] = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            parts.append(chunk)
        return b"".join(parts).decode("utf-8", errors="replace")
    except OSError:
        return ""
    finally:
        os.close(fd)
        os.close(dir_fd)


class ProposerError(RuntimeError):
    """A call did not produce a usable reply. Never swallowed into an empty string."""

    def __init__(self, message: str, *, attempts: int = 0, cost_usd: float = 0.0):
        super().__init__(message)
        self.attempts = attempts
        self.cost_usd = cost_usd


@dataclass
class Reply:
    """One session: what came back, what it cost, and where the audit trail is."""

    label: str
    text: str
    ok: bool
    cost_usd: float = 0.0
    wall_s: float = 0.0
    attempts: int = 0
    cached: bool = False
    channel: str = ""
    error: str = ""
    audit: Path | None = None
    workspace: Path | None = None

    def __bool__(self) -> bool:
        return self.ok


@dataclass
class Proposer:
    """Runs agentic sessions on one channel, with an audit trail and a cache.

    macOS adaptation notes:
        - `project` and `region` fields kept for API compatibility (unused on macOS).
        - `env()` returns a minimal environment dict (no Google Cloud credentials).
    """

    spec: ChannelSpec
    audit_dir: Path | None = None
    attempts: int = 2
    project: str = "macos-adaptation"  # Placeholder; unused on macOS
    region: str = "us-central1"  # Placeholder; unused on macOS
    _calls: list[Reply] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.spec.model.strip():
            raise ValueError("Set HARNESS2_IMPROVER_MODEL before starting model sessions")

    def env(self) -> dict[str, str]:
        """Return environment for subprocess calls.

        macOS adaptation: returns a scrubbed host environment, keeping only
        provider-specific keys for the current model.  No Google Cloud or
        Vertex variables are injected (upstream-only settings are not carried over).
        Claude CLI uses the user's subscription login with provider overrides removed.

        ``project`` and ``region`` fields are kept for API compatibility with
        the upstream dataclass signature, but are **unused on macOS**.
        """
        if self.spec.kind == "claude_cli":
            host = dict(os.environ)
            env = sandbox.scrub_env(host)
            env.update({key: host[key] for key in _CLAUDE_ENV_EXTRA if key in host})
            return env
        return config.scrub_env(keep=config.provider_keys(self.spec.model))

    def call(
        self,
        mission: str,
        context_dir: Path | str | None,
        label: str,
        *,
        system: str = "",
        timeout: int | None = None,
        max_attempts: int | None = None,
        harvest: str | None = None,
    ) -> Reply:
        """Run one session. Raises ProposerError if no usable reply after `attempts`.

        `harvest` names a subpath of the session's working directory to copy out before that
        directory is destroyed -- e.g. "context/harness", which is how an edited tree comes back.
        """
        cache_key = _call_fingerprint(label, mission, system, context_dir)
        backend = self._opencode
        if self.spec.kind == "claude_cli":
            backend = self._claude_cli
            settings = json.dumps(
                (
                    cache_key, self.spec.kind, self.spec.model, self.spec.effort,
                    self.spec.skip_permissions,
                )
            )
            cache_key = hashlib.sha256(settings.encode()).hexdigest()[:16]
        cached = self._cached(label, cache_key, require_workspace=bool(harvest))
        if cached is not None:
            self._calls.append(cached)
            return cached

        wall = int(timeout or self.spec.timeout)
        tries = max(1, int(self.attempts if max_attempts is None else max_attempts))
        last = ""
        spent_usd = 0.0
        t0 = time.time()
        for attempt in range(1, tries + 1):
            if attempt > 1:
                time.sleep(10 * (attempt - 1))
            tmp = Path(tempfile.mkdtemp(prefix="harness2-prop-"))
            try:
                if context_dir and Path(context_dir).is_dir():
                    shutil.copytree(context_dir, tmp / "context", dirs_exist_ok=True)
                with _SEM if _SEM is not None else contextlib.nullcontext():
                    text, cost, err = backend(tmp, mission, system, wall)
                if math.isfinite(cost) and cost >= 0:
                    spent_usd += min(cost, 1e6)
                if not text.strip():
                    last = err or "empty reply"
                    continue
                r = Reply(
                    label=label,
                    text=text,
                    ok=True,
                    cost_usd=spent_usd,
                    wall_s=round(time.time() - t0, 1),
                    attempts=attempt,
                    channel=self.spec.kind,
                )
                if harvest:
                    r.workspace = self._harvest(tmp, harvest, label, cache_key)
                    if r.workspace is None:
                        _drop_workspace(self._paths(label, cache_key))
                self._write_audit(r, mission, system, cache_key)
                self._calls.append(r)
                return r
            except subprocess.TimeoutExpired:
                last = f"timeout after {wall}s"
            except Exception as exc:
                last = f"{type(exc).__name__}: {exc}"
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        r = Reply(
            label=label,
            text="",
            ok=False,
            wall_s=round(time.time() - t0, 1),
            attempts=tries,
            channel=self.spec.kind,
            error=last,
            cost_usd=spent_usd,
        )
        self._calls.append(r)
        self._write_audit(r, mission, system, cache_key)
        raise ProposerError(
            f"[{label}] {self.spec.kind}/{self.spec.model}: {last}",
            attempts=tries,
            cost_usd=spent_usd,
        )

    def _model_arg(self) -> str:
        """The `--model` value OpenCode expects: `lmstudio/<full LM Studio id>`.

        The LM Studio id itself contains a slash, so only the leading `lmstudio/` is added.
        """
        return f"lmstudio/{self.spec.model}"

    def _opencode_argv(self, prompt: str, *, opencode_bin: str, port: int) -> list[str]:
        """argv for one non-interactive OpenCode run: a server of its own on `port`, then `run`
        against it (see opencode_server.LAUNCH). No `--dir`: this build does not accept it;
        the working directory is the subprocess `cwd`."""
        # No `--variant`: OpenCode v2.4.1 rejects it ("Unrecognized flag"). The effort level is
        # kept in the audit record only (see _write_audit), since a local model has no variants.
        return [
            "/bin/sh", "-c", opencode_server.LAUNCH, "sh",
            opencode_bin, str(port), self._model_arg(), prompt, "--auto",
        ]

    def _opencode_env(self, cwd: Path, config_json: str) -> dict[str, str]:
        """Environment for one OpenCode run: scrubbed host env, the sandbox config injected via
        `OPENCODE_CONFIG_CONTENT`, and OpenCode's home, config and state kept inside `cwd`, so
        the owner's own settings and logins are not read.

        `config_json` comes from `sandbox.sandbox_config()`. The permission block in it is what
        confines the session; `OPENCODE_PERMISSION` is not used because it is not honored.
        """
        e = sandbox.scrub_env(dict(os.environ))  # allow-list: no keys, tokens or OPENCODE_*
        e.update(
            {
                "OPENCODE_CONFIG_CONTENT": config_json,
                # a config file the model writes into its folder must not be picked up
                "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
                **sandbox.private_dirs(cwd),
            }
        )
        return e

    def _claude_cli(
        self, cwd: Path, mission: str, system: str, wall: int
    ) -> tuple[str, float, str]:
        """Run Claude CLI once and return (text, cost_usd, err).

        Let subprocess.TimeoutExpired propagate to call().
        """
        env = self.env()
        if error := _claude_subscription_error(cwd, env):
            return "", 0.0, error
        cmd = [
            _claude_path(), "-p", "--output-format", "json",
            "--model", self.spec.model, "--effort", self.spec.effort,
        ]
        if self.spec.skip_permissions:
            cmd.insert(1, "--dangerously-skip-permissions")
        else:
            cmd += ["--tools", ""]
        stdin = mission
        if system:
            if len(system.encode("utf-8")) > SYSTEM_ARG_MAX:
                stdin = f"# SYSTEM INSTRUCTIONS\n\n{system}\n\n# END\n\n{mission}"
                cmd += ["--append-system-prompt", _CLI_SYSTEM_HINT]
            else:
                cmd += ["--append-system-prompt", system]

        p = _run_contained(cmd, cwd, env, wall, input=stdin, sandboxed=False)
        try:
            payload = json.loads(p.stdout, parse_constant=_reject_json_constant)
        except (ValueError, RecursionError):
            payload = None

        cost = 0.0
        if isinstance(payload, dict):
            raw_cost = payload.get("total_cost_usd")
            if type(raw_cost) in (int, float):
                with contextlib.suppress(OverflowError):
                    amount = float(raw_cost)
                    if math.isfinite(amount) and amount >= 0:
                        cost = amount

        if p.returncode != 0:
            result_text = ""
            if isinstance(payload, dict) and payload.get("is_error") is True:
                r = payload.get("result")
                if isinstance(r, str) and r.strip():
                    result_text = f" | CLI result: {r.strip()[:200]}"
            return "", cost, f"rc={p.returncode}: {p.stderr[-300:]}{result_text}"
        if not isinstance(payload, dict):
            return "", cost, "not a JSON reply"

        text = payload.get("result")
        if not isinstance(text, str) or not text.strip():
            text = payload.get("text")
        subtype = payload.get("subtype")
        success_subtype = subtype in (None, "success")
        if not success_subtype or payload.get("is_error"):
            cause = "is_error" if success_subtype else subtype
            detail = f" {text[:200]}" if isinstance(text, str) and text.strip() else ""
            return "", cost, f"CLI error: {cause}{detail}"
        if not isinstance(text, str) or not text.strip():
            return "", cost, "CLI error: missing or invalid reply text"
        return text, cost, ""

    def _opencode(self, cwd: Path, mission: str, system: str, wall: int) -> tuple[str, float, str]:
        """Execute a non-interactive OpenCode session and parse the reply.

        Returns ``(text, cost, err)`` where *err* is empty on success.
        """
        from ..platform import lmstudio

        cwd = Path(cwd)

        # Step 1: Write MISSION.md
        if system:
            (cwd / "MISSION.md").write_text(
                system + "\n\n---\n\n" + mission, encoding="utf-8"
            )
        else:
            (cwd / "MISSION.md").write_text(mission, encoding="utf-8")

        # Step 2: Create output/ directory
        (cwd / "output").mkdir(exist_ok=True)

        # Step 2.5: Verify the local model server is reachable before contacting it
        try:
            _local_port = opencode_server.local_port(config.LOCAL_BASE_URL)
        except ValueError as exc:
            raise ProposerError(str(exc)) from exc

        # Step 3: Get model list; fail fast if model not served
        model_ids = lmstudio.list_model_ids()
        if self.spec.model not in model_ids:
            raise ProposerError(
                f"model {self.spec.model} not served at {config.LOCAL_BASE_URL}"
            )

        # Step 4: Generate config JSON with sandbox permissions, build argv and env
        config_json = sandbox.sandbox_config(
            cwd, config.LOCAL_BASE_URL, model_ids, model=self.spec.model
        )
        prompt = (
            "Read MISSION.md first. Do what it asks. "
            "Reply with the requested output as your final message "
            "AND save it verbatim to output/answer.md."
        )
        opencode_bin = shutil.which(config.OPENCODE_BIN) or config.OPENCODE_BIN
        port = opencode_server.free_port()
        argv = self._opencode_argv(prompt, opencode_bin=opencode_bin, port=port)
        env = self._opencode_env(cwd, config_json)
        env["OPENCODE_PASSWORD"] = secrets.token_urlsafe(32)
        # OS boundary (see sandbox.py): writes only in `cwd`, no home folders, no network but
        # the local model and this run's own server. Raises SandboxUnavailable when
        # sandbox-exec is missing, so nothing runs unconfined.
        argv = sandbox.os_wrap_argv(
            argv,
            cwd,
            local_ports=[_local_port],
            serve_ports=[port],
            program=opencode_bin,
        )
        env = sandbox.os_env(env, cwd)

        # Step 6: Execute subprocess
        p = _run_contained(argv, cwd, env, wall)

        # Step 7: Cost (local should be 0)
        cost = _opencode_cost(p.stdout)

        # Step 8a: A non-zero exit is a failure even when stdout holds text. A usage/help
        # screen printed on a rejected flag must never be taken as the model's answer.
        if p.returncode != 0:
            tail = (_strip_oc_banner(p.stderr) or p.stdout or "")[-300:]
            return ("", cost, f"rc={p.returncode}: {tail}")

        # Step 8: Parse stdout; return early on error
        text, err = _opencode_stdout(p.stdout)
        if err:
            return ("", cost, err)

        # Step 9: Read output/answer.md; fall back to text or error
        answer = _read_answer(cwd)
        if answer.strip():
            return (answer, cost, "")

        if text:
            return (text, cost, "")

        stderr_text = _strip_oc_banner(p.stderr)
        tail = stderr_text[-300:]
        return ("", cost, f"rc={p.returncode}: {tail}")

    def _harvest(self, tmp: Path, sub: str, label: str, cache_key: str = "") -> Path | None:
        """Copy `tmp/<sub>` somewhere durable before the session directory is removed."""
        dest = Path(self.audit_dir or tempfile.mkdtemp(prefix="harness2-harvest-"))
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
        if cache_key:
            safe = f"{safe}.{cache_key}"
        dest = dest / f"{safe}.workspace"
        shutil.rmtree(dest, ignore_errors=True)
        result = _copytree_safe(tmp, dest, sub)
        if not result:
            return None
        return dest

    def _paths(self, label: str, cache_key: str = "") -> dict[str, Path] | None:
        if not self.audit_dir:
            return None
        d = Path(self.audit_dir)
        d.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
        if cache_key:
            safe = f"{safe}.{cache_key}"
        return {k: d / f"{safe}.{k}.md" for k in ("mission", "system", "response")} | {
            "meta": d / f"{safe}.meta.json",
            "workspace": d / f"{safe}.workspace",
        }

    def _cached(
        self, label: str, cache_key: str = "", *, require_workspace: bool = False
    ) -> Reply | None:
        p = self._paths(label, cache_key)
        if not p or not p["response"].is_file():
            return None
        if require_workspace and not p["workspace"].is_dir():
            return None
        txt = p["response"].read_text(encoding="utf-8", errors="replace")
        if not txt.strip():
            return None
        return Reply(
            label=label,
            text=txt,
            ok=True,
            cost_usd=0.0,
            cached=True,
            channel=self.spec.kind,
            audit=p["response"],
            workspace=p["workspace"] if p["workspace"].is_dir() else None,
        )

    def _write_audit(self, r: Reply, mission: str, system: str, cache_key: str = "") -> None:
        p = self._paths(r.label, cache_key)
        if not p:
            return
        p["mission"].write_text(mission, encoding="utf-8")
        if system:
            p["system"].write_text(system, encoding="utf-8")
        p["response"].write_text(r.text, encoding="utf-8")
        p["meta"].write_text(
            json.dumps(
                {
                    "label": r.label,
                    "ok": r.ok,
                    "channel": r.channel,
                    "model": self.spec.model,
                    "effort": self.spec.effort,
                    "attempts": r.attempts,
                    "wall_s": r.wall_s,
                    "cost_usd": r.cost_usd,
                    "error": r.error,
                    "skip_permissions": self.spec.skip_permissions,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        r.audit = p["response"]


def _reject_json_constant(constant: str) -> None:
    raise ValueError(f"Invalid JSON constant: {constant}")


def _claude_path() -> str:
    """Resolve the Claude CLI executable on PATH."""
    return shutil.which("claude") or "claude"


def _drop_workspace(paths: dict[str, Path] | None) -> None:
    """Remove a stale harvested workspace so a later cache read cannot serve it."""
    if paths:
        shutil.rmtree(paths["workspace"], ignore_errors=True)


def _copytree_safe(src: Path, dest: Path, sub: str = "") -> bool:
    """Copy a directory under *src* without following source symlinks.

    Return ``False`` if the source directory cannot be opened or if the copy
    fails. Remove the destination on copy failure.
    """
    relative = PurePosixPath(sub)
    if relative.is_absolute() or ".." in relative.parts:
        return False

    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def _recurse(src_fd: int, dest_dir: Path) -> None:
        for name in os.listdir(src_fd):
            st = os.stat(name, dir_fd=src_fd, follow_symlinks=False)
            if stat.S_ISDIR(st.st_mode):
                child_dest = dest_dir / name
                child_dest.mkdir(exist_ok=True)
                child_fd = os.open(name, dir_flags, dir_fd=src_fd)
                try:
                    _recurse(child_fd, child_dest)
                finally:
                    os.close(child_fd)
            elif stat.S_ISREG(st.st_mode):
                fd = os.open(
                    name,
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                    dir_fd=src_fd,
                )
                try:
                    mode = os.fstat(fd).st_mode
                    if not stat.S_ISREG(mode):
                        raise OSError(f"source entry is no longer a regular file: {name!r}")
                    parts: list[bytes] = []
                    while True:
                        chunk = os.read(fd, 1024 * 1024)
                        if not chunk:
                            break
                        parts.append(chunk)
                    dest_file = dest_dir / name
                    dest_file.write_bytes(b"".join(parts))
                    dest_file.chmod((mode & 0o777) | 0o600)
                finally:
                    os.close(fd)
            # Skip symlinks, FIFOs, sockets, devices, etc.

    try:
        src_fd = os.open(src, dir_flags)
    except OSError:
        return False

    try:
        for component in relative.parts:
            previous_fd = src_fd
            src_fd = os.open(component, dir_flags, dir_fd=previous_fd)
            os.close(previous_fd)

        try:
            dest.mkdir(parents=True, exist_ok=True)
            _recurse(src_fd, dest)
        except OSError:
            shutil.rmtree(dest, ignore_errors=True)
            return False
    except OSError:
        return False
    finally:
        os.close(src_fd)
    return True


def _parse_json(stdout: str) -> dict:
    """The claude CLI's one JSON object, tolerating banners and trailing noise around it.

    Not for opencode stdout, which is a JSONL event stream: use `_opencode_stdout`.
    """
    s = (stdout or "").strip()
    if not s:
        return {}
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        for line in reversed(s.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    continue
        i, j = s.find("{"), s.rfind("}")
        if 0 <= i < j:
            try:
                return json.loads(s[i : j + 1])
            except json.JSONDecodeError:
                pass
    return {"result": s}


_OC_BANNER = re.compile(
    r"^(?:Performing one time database migration[^\n]*|sqlite-migration:[^\n]*"
    r"|Database migration complete\.)[ \t]*$",
    re.M,
)


def _strip_oc_banner(s: str) -> str:
    """Drop the migration banner lines from OpenCode output. No-op when they are absent."""
    return _OC_BANNER.sub("", s or "")


def _opencode_stdout(stdout: str) -> tuple[str, str]:
    """Fold `opencode run --format json` into (final assistant text, error text).

    The stream is one raw event per line and assistant prose lives at part.text of a `text`
    event. All text events are joined, so a trailing terminator event cannot swallow the
    answer; `error` events become the error string. Plain-text stdout is returned as-is.
    """
    texts: list[str] = []
    errors: list[str] = []
    saw_json = False
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        saw_json = True
        part = _obj(ev, "part")
        ptype = part.get("type") or ev.get("type")
        if ptype == "text":
            t = part.get("text")
            if isinstance(t, str) and t.strip():
                texts.append(t)
        elif ptype == "error":
            e = ev.get("error")
            if isinstance(e, dict):
                msg = str(_obj(e, "data").get("message") or e.get("name") or "").strip()
            else:
                msg = str(e or "").strip()
            if msg:
                errors.append(msg)
    if not saw_json:
        return _strip_oc_banner(stdout).strip(), ""
    return "\n\n".join(texts), "; ".join(errors)[-300:]


def _opencode_cost(stdout: str) -> float:
    """Sum `part.cost` over the step_finish events of an `opencode run --format json` stream."""
    total = 0.0
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        part = _obj(ev, "part")
        if (part.get("type") or ev.get("type")) in ("step-finish", "step_finish"):
            c = part.get("cost")
            if isinstance(c, (int, float)):
                total += float(c)
    return round(total, 6)


def _call_fingerprint(label: str, mission: str, system: str, context_dir: Path | str | None) -> str:
    """Content-address one call, including its evidence and its mode/task workspace path.

    The resolved path is part of the key: the two modes can have byte-identical k=1 evidence
    and must still be independent draws.
    """
    h = hashlib.sha256()
    for value in (label, mission, system):
        h.update(value.encode("utf-8", errors="replace"))
        h.update(b"\0")
    if context_dir:
        root = Path(context_dir)
        h.update(str(root.resolve()).encode("utf-8", errors="replace"))
        h.update(b"\0")
        if root.is_dir():
            for p in sorted(root.rglob("*")):
                if not p.is_file() or "__pycache__" in p.parts:
                    continue
                h.update(str(p.relative_to(root)).encode("utf-8", errors="replace"))
                h.update(b"\0")
                try:
                    with p.open("rb") as fh:
                        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                            h.update(chunk)
                except OSError as exc:
                    h.update(f"<unreadable:{type(exc).__name__}:{exc}>".encode())
                h.update(b"\0")
    return h.hexdigest()[:16]


__all__ = [
    "SYSTEM_ARG_MAX",
    "MAX_CONCURRENCY",
    "_obj",
    "ProposerError",
    "Reply",
    "Proposer",
    "_drop_workspace",
    "_parse_json",
    "_read_answer",
    "_strip_oc_banner",
    "_opencode_stdout",
    "_opencode_cost",
    "_call_fingerprint",
]

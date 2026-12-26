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

"""Improver sessions with file access in an isolated context workspace.

Windows adaptation notes:
    - Fully ported from upstream (Google LLC).
    - `ChannelSpec` imported from `spec.py` (CORE-SPEC-01).
    - Google Cloud Vertex API calls replaced with Windows-compatible stubs.
    - `Proposer.call()` runs the upstream main loop; backends are `_claude_cli` and `_opencode`.
    - Helper functions (_parse_json, _opencode_stdout, _call_fingerprint) fully ported.

OpenCode reads output/answer.md or the final message; the Claude CLI reads the
final message. Prompts use stdin, and empty replies raise an error.
"""

from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .spec import ChannelSpec

SYSTEM_ARG_MAX = 120_000
_CLI_SYSTEM_HINT = "Follow the SYSTEM INSTRUCTIONS block at the top of the message."

def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


MAX_CONCURRENCY = _env_int("HARNESS2_PROPOSER_CONCURRENCY", 2)  # upstream default: 2
_SEM = threading.BoundedSemaphore(MAX_CONCURRENCY) if MAX_CONCURRENCY > 0 else None

# Secrets scrubbed from the child environment (upstream config.SCRUB_ENV, minus GitHub tokens,
# which must survive). Patterns catch the rest of the *_API_KEY and *_SECRET* family.
# `*_TOKEN` is deliberately NOT a pattern: only the named provider tokens are dropped.
_SCRUB_NAMES = frozenset(
    {
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "OPENAI_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_GENERATIVE_AI_API_KEY",
        "OPENROUTER_API_KEY",
        "AWS_ACCESS_KEY_ID",
        "AWS_SESSION_TOKEN",
        "AWS_BEARER_TOKEN_BEDROCK",
        "SLACK_BOT_TOKEN",
        "SLACK_WEBHOOK_URL",
        "JIRA_API_TOKEN",
        "HARNESS2_BRIDGE_KEY",
        "ANTHROPIC_BEDROCK_BASE_URL",
        "CLAUDE_CODE_USE_BEDROCK",
    }
)
_SCRUB_PATTERNS = ("*_API_KEY", "*_SECRET*")

# The provider credentials an OpenCode `provider/...` model needs; claude_cli gets none.
_PROVIDER_KEYS = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"),
    "google": ("GOOGLE_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY", "GEMINI_API_KEY"),
    "amazon-bedrock": ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK"),
}
_ALL_PROVIDER_KEYS = frozenset(k for keys in _PROVIDER_KEYS.values() for k in keys)


def _obj(d: dict, key: str) -> dict:
    """`d[key]` when it is a dict, else {}."""
    v = d.get(key)
    return v if isinstance(v, dict) else {}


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

    Windows adaptation notes:
        - `project` and `region` fields kept for API compatibility (unused on Windows).
        - `env()` returns a minimal environment dict (no Google Cloud credentials).
        - `call()` runs the upstream main loop; backends are `_claude_cli` and `_opencode`.
    """

    spec: ChannelSpec
    audit_dir: Path | None = None
    attempts: int = 2
    project: str = field(default_factory=lambda: os.environ.get("HARNESS2_VERTEX_PROJECT", ""))
    region: str = "us-central1"
    _calls: list[Reply] = field(default_factory=list)
    # Injected so tests never really wait between retries (upstream calls time.sleep directly).
    _sleep: Callable[[float], None] = field(default=time.sleep, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.spec.model.strip():
            raise ValueError("Set HARNESS2_IMPROVER_MODEL before starting model sessions")

    def env(self) -> dict[str, str]:
        """Child-process environment: a copy of os.environ with secrets removed.

        claude_cli keeps no provider credential; other kinds keep only the credentials their
        own model needs. Vertex variables are added only when HARNESS2_VERTEX_PROJECT is set.
        """
        if self.spec.kind == "claude_cli":
            keep: frozenset[str] = frozenset()
        else:
            keep = frozenset(_PROVIDER_KEYS.get(self.spec.model.split("/", 1)[0], ()))
        drop = set(_SCRUB_NAMES) | _ALL_PROVIDER_KEYS
        e = dict(os.environ)
        for k in list(e):
            if k.upper() in drop or any(fnmatch.fnmatchcase(k.upper(), p) for p in _SCRUB_PATTERNS):
                if k not in keep:
                    del e[k]
        if self.spec.kind == "claude_cli":
            e["ANTHROPIC_MODEL"] = self.spec.model
            if self.project:
                e.update(
                    {
                        "CLAUDE_CODE_USE_VERTEX": "1",
                        "ANTHROPIC_VERTEX_PROJECT_ID": self.project,
                        "CLOUD_ML_REGION": self.region,
                    }
                )
        elif self.project:
            e.update(
                {
                    "GOOGLE_VERTEX_PROJECT": self.project,
                    "GOOGLE_VERTEX_LOCATION": self.region,
                    "VERTEXAI_LOCATION": self.region,
                }
            )
        return e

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
                self._sleep(10 * (attempt - 1))
            tmp = Path(tempfile.mkdtemp(prefix="harness2-prop-", dir=_sandbox_root()))
            try:
                if context_dir and Path(context_dir).is_dir():
                    shutil.copytree(context_dir, tmp / "context", dirs_exist_ok=True)
                with _SEM if _SEM is not None else contextlib.nullcontext():
                    text, cost, err = (
                        self._claude_cli if self.spec.kind == "claude_cli" else self._opencode
                    )(tmp, mission, system, wall)
                spent_usd += cost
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

    def _claude_cli(
        self, cwd: Path, mission: str, system: str, wall: int
    ) -> tuple[str, float, str]:
        """Run `claude -p --output-format json` once. Returns (text, cost_usd, err).

        Raises subprocess.TimeoutExpired when the wall clock runs out (call() handles it).
        """
        cli = _claude_path()
        cmd = [cli, "-p", "--output-format", "json", "--effort", self.spec.effort]
        if self.spec.skip_permissions:
            cmd.insert(1, "--dangerously-skip-permissions")
        # A .cmd/.bat shim runs through cmd.exe, which reads & % " in argv: system goes to stdin.
        via_shim = cli.lower().endswith((".cmd", ".bat"))
        stdin = mission
        if system:
            if via_shim or len(system) > SYSTEM_ARG_MAX:
                stdin = f"# SYSTEM INSTRUCTIONS\n\n{system}\n\n# END\n\n{mission}"
                cmd += ["--append-system-prompt", _CLI_SYSTEM_HINT]
            else:
                cmd += ["--append-system-prompt", system]
        p = _run_child(cmd, cwd, self.env(), wall, stdin)
        stdout = (p.stdout or "").strip()
        payload = _parse_json(stdout)
        # _parse_json falls back to {"result": raw} when stdout is not JSON; that is not a reply.
        is_json = payload.get("result") != stdout
        text = str(payload.get("result") or payload.get("text") or "")
        if p.returncode != 0 and not is_json:
            text = ""
        err = ""
        if payload.get("is_error") or payload.get("subtype") not in (None, "success"):
            err = f"CLI error: {payload.get('subtype')} {text[:200]}"
            text = ""
        elif p.returncode != 0 and not text.strip():
            err = f"rc={p.returncode}: {(p.stderr or '')[-300:]}"
        return text, float(payload.get("total_cost_usd") or 0.0), err

    def _opencode(self, cwd: Path, mission: str, system: str, wall: int) -> tuple[str, float, str]:
        """Run `bun run ... src/index.ts run` once. Returns (text, cost_usd, err).

        Raises FileNotFoundError when bun or the OpenCode checkout is missing (call() records it).
        Raises subprocess.TimeoutExpired when the wall clock runs out (call() handles it).
        """
        cwd = Path(cwd)
        bun = _bun_path()
        oc = _opencode_dir()
        (cwd / "MISSION.md").write_text(
            (f"{system}\n\n---\n\n" if system else "") + mission, encoding="utf-8"
        )
        out = cwd / "output"
        out.mkdir(exist_ok=True)
        (cwd / "opencode.json").write_text(
            json.dumps({"agent": {"build": {"steps": self.spec.steps}}}), encoding="utf-8"
        )
        prompt = (
            "Read MISSION.md first. Do what it asks. Reply with the requested output as "
            "your final message AND save it verbatim to output/answer.md."
        )

        env = self.env()
        # as_posix(): a Windows backslash inside this JSON would be read as an escape.
        posix = cwd.as_posix()
        env["OPENCODE_PERMISSION"] = json.dumps(
            {"external_directory": {"*": "deny", posix: "allow", f"{posix}/**": "allow"}}
        )
        env["XDG_DATA_HOME"] = str(cwd / ".ocdata")
        env["XDG_STATE_HOME"] = str(cwd / ".ocstate")
        if _sandbox_mode() == "appcontainer":
            # Sandboxed only: keep OpenCode off the user's global config and cache folders.
            env["XDG_CONFIG_HOME"] = str(cwd / ".occfg")
            env["XDG_CACHE_HOME"] = str(cwd / ".occache")

        cmd = [
            str(bun),
            "run",
            "--cwd",
            str(oc / "packages" / "opencode"),
            "--conditions=browser",
            "src/index.ts",
            "run",
            prompt,
            "--dir",
            str(cwd),
            "--model",
            self.spec.model,
            "--format",
            "json",
        ]
        if self.spec.effort:
            cmd += ["--variant", self.spec.effort]
        p = _run_child(cmd, cwd, env, wall, "")  # empty stdin: never let bun wait on a console
        stdout = p.stdout or ""
        cost = _opencode_cost(stdout)
        text, err = _opencode_stdout(stdout)
        if err:
            return "", cost, err
        ans = out / "answer.md"
        if ans.is_file():
            saved = ans.read_text(encoding="utf-8", errors="replace")
            if saved.strip():
                return saved, cost, ""
        if text.strip():
            return text, cost, ""
        tail = _strip_oc_banner(p.stderr or "").strip()[-300:]
        return "", cost, f"rc={p.returncode}: {tail or 'empty reply'}"

    def _harvest(self, tmp: Path, sub: str, label: str, cache_key: str = "") -> Path | None:
        """Copy `tmp/<sub>` somewhere durable before the session directory is removed."""
        src = tmp / sub
        if not src.is_dir():
            return None
        dest = Path(self.audit_dir or tempfile.mkdtemp(prefix="harness2-harvest-"))
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
        if cache_key:
            safe = f"{safe}.{cache_key}"
        dest = dest / f"{safe}.workspace"
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(src, dest)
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


def _drop_workspace(paths: dict[str, Path] | None) -> None:
    """Remove a stale harvested workspace so a later cache read cannot serve it."""
    if paths:
        shutil.rmtree(paths["workspace"], ignore_errors=True)


def _claude_path() -> str:
    """The claude CLI to run: HARNESS2_CLAUDE_PATH if it is set, else `claude` on PATH.

    Read at call time (not import time). The value is stripped and a matching pair of
    surrounding double quotes is removed. A set value that is not a file (including a
    directory) raises FileNotFoundError naming HARNESS2_CLAUDE_PATH; it does not fall back
    to PATH, so a wrong setting is not hidden.
    """
    raw = (os.environ.get("HARNESS2_CLAUDE_PATH") or "").strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        raw = raw[1:-1]
    if raw:
        if Path(raw).is_file():
            return raw
        raise FileNotFoundError(
            f"claude not found: HARNESS2_CLAUDE_PATH={raw} is not a file; set it to the "
            "claude executable or unset it to use `claude` on PATH"
        )
    return shutil.which("claude") or "claude"


def _bun_path() -> Path:
    """The bun executable: HARNESS2_BUN_PATH if it names a file, else `bun` on PATH.

    Read at call time (not import time) so a changed environment is seen. Raises
    FileNotFoundError naming HARNESS2_BUN_PATH when neither exists.
    """
    env_path = (os.environ.get("HARNESS2_BUN_PATH") or "").strip()
    if env_path and Path(env_path).is_file():
        return Path(env_path)
    found = shutil.which("bun")
    if found and Path(found).is_file():
        return Path(found)
    raise FileNotFoundError(
        f"bun not found: HARNESS2_BUN_PATH={env_path or '(unset)'} is not a file and `bun` "
        "is not on PATH; install bun or set HARNESS2_BUN_PATH to the bun executable"
    )


def _sandbox_mode() -> str:
    return os.environ.get("HARNESS2_SANDBOX", "").strip().lower()


def _sandbox_root() -> Path | None:
    """Own working folder for sandboxed sessions, so no ancestor is the user's home folder.

    Default: sandbox-work/ inside this project's win/ folder; override with HARNESS2_SANDBOX_ROOT.
    None = system temp (default mode).
    """
    if _sandbox_mode() != "appcontainer":
        return None
    default = Path(__file__).resolve().parents[2] / "sandbox-work"
    root = Path(os.environ.get("HARNESS2_SANDBOX_ROOT") or default)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _run_child(
    cmd: list[str], cwd: Path, env: dict[str, str], wall: int, stdin_text: str
) -> subprocess.CompletedProcess:
    """Run a model child process. HARNESS2_SANDBOX=appcontainer routes it through sandbox_win.

    Default (unset or "off") is the original direct subprocess.run. Sandbox failures raise and
    never fall back to an unsandboxed run. Any other value is rejected.
    """
    mode = _sandbox_mode()
    if mode in ("", "off"):
        return subprocess.run(
            cmd,
            input=stdin_text,
            cwd=cwd,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",  # cmd.exe may print its own messages in a local code page
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=wall,
        )
    if mode != "appcontainer":
        raise ValueError(f"HARNESS2_SANDBOX must be 'appcontainer' or 'off', got {mode!r}")
    from harness2.core import sandbox_win

    rc, out, err = sandbox_win.run_sandboxed(cmd, Path(cwd), env, wall, stdin_text)
    return subprocess.CompletedProcess(cmd, rc, out, err)


def _opencode_dir() -> Path:
    """The OpenCode checkout to run through bun: HARNESS2_OPENCODE_DIR (default ~/workspaces/opencode).

    Raises FileNotFoundError naming the path and HARNESS2_OPENCODE_DIR when src/index.ts is absent.
    """
    oc = Path(os.environ.get("HARNESS2_OPENCODE_DIR") or str(Path.home() / "workspaces" / "opencode"))
    if not (oc / "packages" / "opencode" / "src" / "index.ts").is_file():
        raise FileNotFoundError(
            f"no OpenCode checkout at {oc}: packages/opencode/src/index.ts is missing; "
            "point HARNESS2_OPENCODE_DIR at an OpenCode checkout"
        )
    return oc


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
    "_strip_oc_banner",
    "_opencode_stdout",
    "_opencode_cost",
    "_call_fingerprint",
]

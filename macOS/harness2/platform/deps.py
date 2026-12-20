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

"""Local dependency checks for the macOS port: Python, OpenCode, the sandbox, and LM Studio.

Used by `harness2 check` and `harness2 setup`. Every check returns a `Check`; nothing here
installs anything.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import lmstudio

PY_MIN = (3, 12)
PY_BELOW = (3, 14)  # supported range is >=3.12, <3.14 (pyproject.toml)


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True
    # True when the thing is simply not there (not installed, no server): "not connected", as
    # opposed to present but broken. The sandbox is never marked so; its absence is a failure.
    missing: bool = False

    @property
    def state(self) -> str:
        """`ok`, `absent` (not connected) or `failed`: facts only, never a colour."""
        if self.ok:
            return "ok"
        return "absent" if self.missing else "failed"


def check_python(version: tuple[int, int] | None = None) -> Check:
    v = tuple(version or sys.version_info[:2])
    ok = PY_MIN <= v < PY_BELOW
    return Check("python", ok, f"{v[0]}.{v[1]} (need >=3.12, <3.14)")


def check_opencode(binary: str | None = None) -> Check:
    import harness2.config as config

    name = binary or config.OPENCODE_BIN
    path = shutil.which(name) or (name if Path(name).is_file() else None)
    if path is None:
        # A program the owner named and that is not there is a mistake (failed); the default
        # name simply not being installed is "not connected" (absent).
        chosen = bool(binary) or bool(os.environ.get("HARNESS2_OPENCODE_BIN"))
        return Check(
            "opencode", False, f"not found: {name!r} (set HARNESS2_OPENCODE_BIN)", missing=not chosen
        )
    try:
        p = subprocess.run(
            [path, "--version"], capture_output=True, text=True, timeout=15, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return Check("opencode", False, f"{path}: {type(exc).__name__}: {exc}")
    version = (p.stdout or p.stderr).strip().splitlines()[:1]
    if p.returncode != 0:
        return Check("opencode", False, f"{path}: exited {p.returncode}")
    return Check("opencode", True, f"{path} ({version[0] if version else 'version unknown'})")


def check_sandbox(path: str | None = None) -> Check:
    from ..core import sandbox

    target = path or sandbox.SANDBOX_EXEC
    if Path(target).is_file():
        return Check("sandbox-exec", True, target)
    return Check("sandbox-exec", False, f"missing: {target} (macOS only; proposer will not run)")


def check_lm_studio(base_url: str | None = None) -> Check:
    import harness2.config as config

    base = base_url or config.LOCAL_BASE_URL
    states = lmstudio.model_states(base)
    if states is None:
        return Check(
            "lm-studio",
            False,
            f"no server at {safe_url(base)} (start it in LM Studio: Developer → Start Server)",
            missing=True,
        )
    loaded = sorted(m for m, s in states.items() if s == "loaded")
    detail = f"{safe_url(base)}: {len(states)} model(s) known, loaded: {', '.join(loaded) or 'none'}"
    return Check("lm-studio", True, detail)


def check_model(model: str | None = None, base_url: str | None = None) -> Check | None:
    """Only relevant when a model is configured; returns None otherwise."""
    import harness2.config as config

    wanted = model if model is not None else config.IMPROVER_MODEL
    if not wanted:
        return None
    base = base_url or config.LOCAL_BASE_URL
    served = lmstudio.list_model_ids(base)
    if wanted in served:
        return Check("model", True, f"{wanted} is served")
    # No server at all is "not connected"; a running server without this model is a wrong ID.
    reachable = bool(served) or lmstudio.model_states(base) is not None
    return Check(
        "model",
        False,
        f"{wanted} is not served by LM Studio (check the model ID)",
        missing=not reachable,
    )


def local_checks(
    *,
    base_url: str | None = None,
    model: str | None = None,
    opencode_bin: str | None = None,
    sandbox_path: str | None = None,
) -> list[Check]:
    checks = [
        check_python(),
        check_opencode(opencode_bin),
        check_sandbox(sandbox_path),
        check_lm_studio(base_url),
    ]
    m = check_model(model, base_url)
    if m is not None:
        checks.append(m)
    checks.extend(external_checks())
    return checks


def _is_http_url(address: str) -> bool:
    try:
        parts = urlsplit(address)
        parts.port  # raises ValueError for a port that is not a number in range
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


def external_checks() -> list[Check]:
    """The optional programs and settings outside this package; looks at files only.

    None is required: absent is "not connected". A place the owner named that is not there
    is "failed". Nothing is run and no connection is made.
    """
    import harness2.config  # noqa: F401  (loads .env)

    home = Path.home()

    def named(variable: str, default: Path) -> tuple[Path, bool]:
        value = os.environ.get(variable, "")
        return (Path(value), True) if value else (default, False)

    checks = []
    for name, variable, default, inside in (
        ("bun", "HARNESS2_BUN_PATH", home / ".bun" / "bin" / "bun", ""),
        ("opencode-source", "HARNESS2_OPENCODE_DIR", home / "workspaces" / "opencode",
         "packages/opencode/src/index.ts"),
        ("lms", "HARNESS2_LMS_BIN", home / ".lmstudio" / "bin" / "lms", ""),
        ("llm", "HARNESS2_LLM_BIN", home / ".local" / "bin" / "llm", ""),
    ):
        place, chosen = named(variable, default)
        target = place / inside if inside else place
        found = target.is_file()
        detail = str(target) if found else f"not found: {target} (set {variable})"
        checks.append(Check(name, found, detail, required=False, missing=not found and not chosen))

    dist, chosen = named("HARNESS2_CODEX_DIST", home / ".local" / "share" / "codex-dist")
    installed = (dist / "codex").is_file()
    lacking = [] if installed else ["the codex program (HARNESS2_CODEX_DIST)"]
    lacking += [v for v in ("HARNESS2_CODEX_BASE_URL", "HARNESS2_CODEX_API_KEY") if not os.environ.get(v)]
    address = os.environ.get("HARNESS2_CODEX_BASE_URL", "")
    bad_address = bool(address) and not _is_http_url(address)
    detail = (f"missing: {', '.join(lacking)}" if lacking
              else safe_url(address))  # never the key
    if bad_address:
        detail = "HARNESS2_CODEX_BASE_URL is not an http(s) address"
    wrong = bad_address or (chosen and not installed)
    ok = not lacking and not bad_address
    checks.append(Check("codex", ok, detail, required=False, missing=not ok and not wrong))
    return checks


def print_report(checks: list[Check]) -> int:
    """Print one line per check; return 0 when every required check passed, else 1."""
    for c in checks:
        mark = "ok  " if c.ok else ("FAIL" if c.required else "warn")
        print(f"  [{mark}] {c.name}: {c.detail}")
    return 0 if all(c.ok or not c.required for c in checks) else 1


def scrub_home(text: str) -> str:
    """Show the home folder as `~` so a report carries no user name.

    Only the whole folder is replaced (`/Users/ab`, not the start of `/Users/abc`), ignoring
    case and a `/private` prefix.
    """
    home = str(Path.home())
    if not home or home == "/":
        return text
    pattern = rf"(?<![\w.-])(?:/private)?{re.escape(home)}(?![\w.-])"
    return re.sub(pattern, "~", text, flags=re.IGNORECASE)


def safe_url(url: str) -> str:
    """A connection address without credentials, query or a remote host name."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return "<unreadable address>"
    if not parts.scheme or not host:
        return "<unreadable address>"
    if host not in ("127.0.0.1", "::1", "localhost"):
        host = "<remote host>"
    elif ":" in host:
        host = f"[{host}]"
    return f"{parts.scheme}://{host}{f':{port}' if port else ''}{parts.path}"


def report_json(checks: list[Check]) -> dict:
    """The checks as plain facts for another program: name, state, required, detail."""
    return {
        "schema_version": "1",
        "module_id": "harness2",
        "checks": [
            {"name": c.name, "state": c.state, "required": c.required, "detail": scrub_home(c.detail)}
            for c in checks
        ],
    }


def exit_code(checks: list[Check]) -> int:
    """0 when every required check passed, else 1; an absent optional item never fails."""
    return 0 if all(c.ok or not c.required for c in checks) else 1

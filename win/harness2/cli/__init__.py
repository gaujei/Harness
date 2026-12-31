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

"""Command-line entry point: `harness2 <command> [args]`.

Windows adaptation notes:
    - `demo` is fully implemented (deterministic, no model needed).
    - `status`, `switch`, `unload`, `check-env` drive the local LM Studio / Ollama setup.
    - `run`, `judge`, `report`, `setup`, `check`, `bridge` forward to their stub modules, which
      keep the upstream argparse interface but need the benchmark modules before they can work.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

__all__ = ["main"]

# Subcommand -> module whose `main(argv)` implements it.
_FORWARDED = {
    "run": "run_sweep",
    "judge": "judge",
    "report": "report",
    "setup": "setup",
    "check": "check",
    "demo": "demo",
    "bridge": "bridge",
}
_LOCAL = ("status", "switch", "unload", "check-env")


class _CodedParser(argparse.ArgumentParser):
    """Argument errors go to stderr with a fixed code: `invalid_argument: <message>`; exit 2."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: invalid_argument: {message}\n")


def _cmd_status() -> int:
    from ..platform import check_development_environment
    from ..platform.model_manager import get_status, lms_installed, ollama_installed

    print("== environment ==")
    for key, value in check_development_environment().items():
        print(f"  {key}: {mask_home(value)}")
    status = get_status()
    print("== models ==")
    lms_ok = lms_installed()
    ollama_ok = ollama_installed()
    if lms_ok:
        print(f"  LM Studio: 可用，已載入 {len(status.lmstudio_models)}")
    else:
        print("  LM Studio: 未安裝")
    if ollama_ok:
        print(f"  Ollama: 可用，已載入 {len(status.ollama_models)}")
    else:
        print("  Ollama: 未安裝")
    if not status.has_models:
        print("  none loaded")
    for m in status.lmstudio_models + status.ollama_models:
        print(f"  [{m.provider}] {m.name}")
    return 0 if (lms_ok or ollama_ok) else 1


def _cmd_switch(alias: str) -> int:
    from ..platform.model_manager import list_available_models, switch_model

    if alias not in list_available_models():
        print(
            f"unknown_model_alias: unknown model alias {alias!r}; choose from {list_available_models()}",
            file=sys.stderr,
        )
        return 2
    ok, message = switch_model(alias)
    print(message)
    return 0 if ok else 1


def _cmd_unload() -> int:
    from ..platform.model_manager import unload_all

    ok = unload_all()
    print("all models unloaded" if ok else "failed to unload models")
    return 0 if ok else 1


def mask_home(text: str) -> str:
    """Replace the user's home folder prefix with `%USERPROFILE%` so shared output hides the account name."""
    raw = str(Path.home()).rstrip("\\/")
    try:
        resolved = str(Path(raw).resolve()).rstrip("\\/")
    except OSError:
        resolved = raw
    # Normalise slashes and case, and try both the literal and the resolved (junction-free) home.
    norm = text.replace("/", "\\")
    for home in dict.fromkeys((raw, resolved)):
        # Skip a bare drive root (e.g. "C:") or empty home: masking it would hide unrelated paths.
        if len(home) <= 2:
            continue
        lhome, low = home.replace("/", "\\").lower(), norm.lower()
        if low == lhome:
            return "%USERPROFILE%"
        if low.startswith(lhome) and norm[len(home)] == "\\":
            return "%USERPROFILE%" + norm[len(home):]
    return text


def _cmd_check_env() -> int:
    from ..platform import check_development_environment

    for key, value in check_development_environment().items():
        print(f"{key}: {mask_home(value)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Dispatch `harness2 <command>`; returns the process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    # Help text contains non-ASCII (e.g. "Harness²"); a cp950/legacy console must not crash on it.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(
        prog="harness2",
        description="Harness² (Windows): recursive agent harnessing with local models.",
        epilog="Run `harness2 <command> --help` for a command's options. "
        "Use `harness2 --version` to print the version and exit.",
    )
    commands = sorted([*_FORWARDED, *_LOCAL])
    parser.add_argument("command", nargs="?", choices=commands, metavar="command",
                        help="one of: " + ", ".join(commands))
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    if argv[0] == "--version":
        from .. import __version__

        print(f"harness2-windows {__version__}")
        return 0
    if argv[0] not in commands:
        parser.error(
            f"invalid_command: invalid command {argv[0]!r} (choose from {', '.join(commands)})"
        )
    command, rest = argv[0], argv[1:]

    if command in _FORWARDED:
        module = importlib.import_module(f".{_FORWARDED[command]}", __name__)
        return int(module.main(rest) or 0)

    sub = _CodedParser(prog=f"harness2 {command}")
    if command == "switch":
        sub.add_argument("alias", help="model alias (e.g. moe, 35b, 27b, o64, ollama)")
    args = sub.parse_args(rest)
    if command == "status":
        return _cmd_status()
    if command == "switch":
        return _cmd_switch(args.alias)
    if command == "unload":
        return _cmd_unload()
    return _cmd_check_env()


if __name__ == "__main__":
    raise SystemExit(main())

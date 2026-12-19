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

"""Command-line entry point: `harness2 <command> [args]`.

macOS adaptation notes:
    - `demo` is fully implemented (deterministic, no model needed).
    - `status` and `check-env` inspect the local LM Studio / Ollama setup.
    - `switch` and `unload` refuse (exit 2): manual model load/unload is disabled by policy.
    - `run`, `judge`, `report`, `setup`, `check`, `bridge` forward to their stub modules, which
      keep the upstream argparse interface but need the benchmark modules before they can work.
"""

from __future__ import annotations

import argparse
import importlib
import sys

__all__ = ["main"]

# Subcommand -> module whose `main(argv)` implements it.
_FORWARDED = {
    "run": "run_sweep",
    "judge": "judge",
    "report": "report",
    "metrics": "metrics",
    "setup": "setup",
    "check": "check",
    "demo": "demo",
    "bridge": "bridge",
    "pack": "pack",
    "uninstall": "uninstall",
}
_LOCAL = ("status", "switch", "unload", "check-env")
# Manual model load/unload is disabled by the 2026-12-07 local-model rule: models load on demand
# when a request names them. These commands refuse instead of touching LM Studio.
_REFUSED = {
    "switch": "switch is disabled: models load on demand by request id; do not load or unload manually",
    "unload": "unload is disabled: models load on demand by request id; do not load or unload manually",
}


def _cmd_status() -> int:
    from ..platform import check_development_environment

    print("== environment ==")
    for key, value in check_development_environment().items():
        print(f"  {key}: {value}")
    # LM Studio is asked directly: the `llm` helper's output disagrees with the server
    # (it reported "none loaded" while a model was loaded), so it is no longer the source.
    from ..platform import lmstudio
    import harness2.config as config

    print("== models (LM Studio) ==")
    states = lmstudio.model_states(config.LOCAL_BASE_URL)
    if states is None:
        print(f"  no server at {config.LOCAL_BASE_URL} (start it in LM Studio)")
    else:
        loaded = [m for m, s in sorted(states.items()) if s == "loaded"]
        print(f"  loaded: {', '.join(loaded) if loaded else 'none'}")
        print(f"  known to LM Studio: {len(states)}")

    from ..platform.model_manager import LLM_PATH

    print("== `llm` helper (not used: switch and unload are disabled) ==")
    if LLM_PATH.exists():
        print(f"  found: {LLM_PATH}")
    else:
        print(f"  not found at {LLM_PATH}")
    return 0


def _cmd_check_env() -> int:
    from ..platform import check_development_environment

    for key, value in check_development_environment().items():
        print(f"{key}: {value}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Dispatch `harness2 <command>`; returns the process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="harness2",
        description="Harness² (macOS): recursive agent harnessing with local models.",
        epilog="Run `harness2 <command> --help` for a command's options.",
    )
    commands = sorted([*_FORWARDED, *_LOCAL])
    parser.add_argument("command", nargs="?", choices=commands, metavar="command",
                        help="one of: " + ", ".join(commands))
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    if argv[0] not in commands:
        parser.error(f"invalid command {argv[0]!r} (choose from {', '.join(commands)})")
    command, rest = argv[0], argv[1:]

    if command in _FORWARDED:
        module = importlib.import_module(f".{_FORWARDED[command]}", __name__)
        return int(module.main(rest) or 0)

    if command in _REFUSED:
        print(_REFUSED[command], file=sys.stderr)
        return 2
    if command == "status":
        return _cmd_status()
    return _cmd_check_env()


if __name__ == "__main__":
    raise SystemExit(main())

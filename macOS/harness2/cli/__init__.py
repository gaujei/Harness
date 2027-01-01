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
import contextlib
import importlib
import sys
from types import ModuleType, SimpleNamespace
from typing import Iterator, NoReturn

from .. import __version__

__all__ = ["main"]

# Subcommand -> module whose `main(argv)` implements it.
_FORWARDED = {
    "run": "run_sweep",
    "judge": "judge",
    "report": "report",
    "backend-report": "backend_report",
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
    # LM Studio is asked directly: the server is the source of truth.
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

    return 0


def _cmd_check_env() -> int:
    from ..platform import check_development_environment

    for key, value in check_development_environment().items():
        print(f"{key}: {value}")
    return 0


def _encodable(text: str, stream: object) -> str:
    """`text` as `stream` can write it: what the stream's encoding lacks becomes `?`.

    A stream that names no encoding (`None` included) leaves the text as it is.
    """
    encoding = getattr(stream, "encoding", None)
    if not isinstance(encoding, str):
        return text
    errors = getattr(stream, "errors", None)
    try:
        text.encode(encoding, errors if isinstance(errors, str) else "strict")
    except UnicodeEncodeError:
        return text.encode(encoding, errors="replace").decode(encoding, errors="replace")
    except LookupError:  # a codec or error-handler name Python does not know: leave the text as is
        pass
    return text


def _visible(text: str) -> str:
    """`text` with every non-printable character written as its escape (ESC becomes `\\x1b`)."""
    # A message can quote what the user typed; a raw control character in it (a terminal escape
    # sequence, NUL, DEL) would act on the terminal instead of being shown.
    return "".join(ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii")
                   for ch in text)


class _Parser(argparse.ArgumentParser):
    """Parser whose usage errors carry the `usage_error:` code packaging/install.sh uses."""

    def error(self, message: str) -> NoReturn:
        # The usage line, then exactly one `usage_error: <sentence>` line on stderr; exit 2.
        # Line breaks are folded into spaces first; what is still non-printable is then escaped.
        self.print_usage(sys.stderr)
        self.exit(2, f"usage_error: {_visible(' '.join(str(message).splitlines()))}\n")

    def print_help(self, file=None) -> None:
        # argparse does the writing, so its rules hold: with no stdout (`harness2 --help >&-` leaves
        # sys.stdout as None) the help goes to stderr instead of vanishing. The text is first fitted
        # to the stream that will receive it: `²` on an ASCII-only stream (PYTHONIOENCODING=ascii)
        # must not raise UnicodeEncodeError.
        file = sys.stdout if file is None else file
        target = file or sys.stderr  # the stream `_print_message` writes to; None if there is none
        self._print_message(_encodable(self.format_help(), target), file)


@contextlib.contextmanager
def _forwarded_usage_errors(module: ModuleType, command: str) -> Iterator[None]:
    """While active, `module` builds its parsers as `_Parser`s, named `harness2 <command>`.

    Only the `argparse` name inside `module` is swapped (and put back afterwards); the real
    `argparse` module is not touched. A module's own `harness2.cli.<module>` prog is renamed too
    (it is not a command one can type); any other explicit `prog` is kept.
    """

    class _ForwardedParser(_Parser):
        # `add_subparsers` makes its sub-parsers with `type(self)`, so they are this class too.
        def __init__(self, *args, **kwargs) -> None:
            if not args:  # `prog` is the first positional
                prog = kwargs.get("prog")
                # Sub-parsers arrive as "harness2 <command> <name>" (a space, not a dot): no match.
                if prog is None or (isinstance(prog, str) and prog.startswith("harness2.cli.")):
                    kwargs["prog"] = f"harness2 {command}"
            super().__init__(*args, **kwargs)

    original = module.argparse
    public = {name: value for name, value in vars(original).items() if not name.startswith("_")}
    module.argparse = SimpleNamespace(**{**public, "ArgumentParser": _ForwardedParser})
    try:
        yield
    finally:
        module.argparse = argparse  # the real module, not `original`: a concurrent call may hold a stand-in


def main(argv: list[str] | None = None) -> int:
    """Dispatch `harness2 <command>`; returns the process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = _Parser(
        prog="harness2",
        description="Harness² (macOS): recursive agent harnessing with local models.",
        epilog="Run `harness2 <command> --help` for a command's options.",
    )
    commands = sorted([*_FORWARDED, *_LOCAL])
    parser.add_argument("command", nargs="?", choices=commands, metavar="command",
                        help="one of: " + ", ".join(commands))
    parser.add_argument("--version", action="store_true", help="print 'harness2-mac <version>' and exit")
    if argv and argv[0] == "--version":
        args = parser.parse_args(argv)
        if args.command is not None:  # `--version demo` must not be read as "--version, then demo"
            parser.error("--version takes no other argument")
        if args.version:
            print(f"harness2-mac {__version__}")
            return 0
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    if argv[0] not in commands:
        parser.error(f"invalid command {argv[0]!r} (choose from {', '.join(commands)})")
    command, rest = argv[0], argv[1:]

    if command in _FORWARDED:
        module = importlib.import_module(f".{_FORWARDED[command]}", __name__)
        with _forwarded_usage_errors(module, command):
            return int(module.main(rest) or 0)

    if command in _REFUSED:
        print(_REFUSED[command], file=sys.stderr)
        return 2
    if rest:  # status / check-env take no arguments; do not run them while ignoring what was typed
        parser.error(f"{command} takes no arguments (got {' '.join(rest)!r})")
    if command == "status":
        return _cmd_status()
    return _cmd_check_env()


if __name__ == "__main__":
    raise SystemExit(main())

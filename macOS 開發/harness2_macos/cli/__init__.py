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

"""macOS-specific CLI commands for Harness²."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for macOS-specific commands."""
    parser = argparse.ArgumentParser(
        prog="harness2-macos",
        description="Harness² macOS Adaptation CLI",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Status command
    status_parser = subparsers.add_parser(
        "status",
        help="Show current model and environment status",
    )

    # Switch model command
    switch_parser = subparsers.add_parser(
        "switch",
        help="Switch to a specific model",
    )
    switch_parser.add_argument(
        "model",
        choices=["moe", "35b", "27b", "o64", "ollama"],
        help="Model alias to load",
    )

    # Unload command
    subparsers.add_parser(
        "unload",
        help="Unload all models",
    )

    # Check environment command
    subparsers.add_parser(
        "check-env",
        help="Check macOS development environment",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Main entry point for the macOS CLI."""
    parser = create_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    # Import platform-specific modules
    from harness2_macos.platform import (
        check_development_environment,
        get_macos_version,
        is_macos,
    )
    from harness2_macos.platform.model_manager import (
        check_llm_available,
        get_status,
        switch_model,
        unload_all,
    )

    if args.command == "status":
        return _cmd_status()
    elif args.command == "switch":
        return _cmd_switch(args.model)
    elif args.command == "unload":
        return _cmd_unload()
    elif args.command == "check-env":
        return _cmd_check_env()

    parser.print_help()
    return 0


def _cmd_status() -> int:
    """Handle the 'status' command."""
    if not is_macos():
        print("Error: This command is only available on macOS.", file=sys.stderr)
        return 1

    print("=" * 60)
    print("Harness² macOS Status")
    print("=" * 60)

    # Platform info
    print(f"\nPlatform: {platform.platform()}")
    print(f"macOS Version: {'.'.join(str(v) for v in get_macos_version())}")

    # Model status
    from harness2_macos.platform.model_manager import get_status, check_llm_available

    if check_llm_available():
        status = get_status()
        print(f"\nLLM tool: {status.llm_path}")
        print(f"Total models loaded: {status.total_loaded}")

        if status.lmstudio_models:
            print("\nLM Studio models:")
            for model in status.lmstudio_models:
                print(f"  - {model.name}")

        if status.ollama_models:
            print("\nOllama models:")
            for model in status.ollama_models:
                print(f"  - {model.name}")

        if not status.has_models:
            print("\nNo models currently loaded.")
    else:
        print("\nLLM tool not found at ~/.local/bin/llm")

    return 0


def _cmd_switch(model: str) -> int:
    """Handle the 'switch' command."""
    from harness2_macos.platform.model_manager import switch_model

    success, message = switch_model(model)
    print(message)
    return 0 if success else 1


def _cmd_unload() -> int:
    """Handle the 'unload' command."""
    from harness2_macos.platform.model_manager import unload_all

    success = unload_all()
    print("All models unloaded." if success else "Failed to unload models.")
    return 0 if success else 1


def _cmd_check_env() -> int:
    """Handle the 'check-env' command."""
    env_info = check_development_environment()
    print("=" * 60)
    print("macOS Development Environment Check")
    print("=" * 60)

    for key, value in env_info.items():
        label = key.replace("_", " ").title()
        print(f"  {label}: {value}")

    return 0


# Import platform at module level for _cmd_status
import platform  # noqa: E401

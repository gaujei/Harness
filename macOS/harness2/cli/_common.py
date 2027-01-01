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

"""Shared plumbing for the CLIs: adapter construction and the on-disk conventions.

macOS adaptation notes:
    - Stub module: full adapter construction requires benchmark modules (jobbench,
      workbuddy, lab) which are not yet ported on macOS.
    - Constants (BENCHES, WB_SUBSETS, SUBSTRATES) and argparse helpers are preserved
      for CLI argument parsing; actual adapter creation raises NotImplementedError.
    - The conventions (runs_root, library_root, summary_namespace) are defined here
      once, because run_sweep writes them and judge/report read them back.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BENCHES = ("demo", "jb", "wb", "lab")  # demo and jb are supported on macOS (BENCH-B)
SUPPORTED_BENCHES = ("demo", "jb")
WB_SUBSETS = ("office", "web", "code")
SUBSTRATES = ("oc", "cx")

MODES_DEFAULT = "parallel"
MODES_HELP = (
    "parallel | sequential (agg / seq accepted: the on-disk tokens); "
    "comma list, e.g. 'parallel' or 'parallel,sequential'"
)


class HelpFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    """Defaults in the help text, module docstring kept verbatim as the description."""


def usage_error(message) -> int:
    text = " ".join(str(message).splitlines())
    text = "".join(
        ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii")
        for ch in text
    )
    print("usage_error: " + text, file=sys.stderr)
    return 2


def make_adapter(
    bench: str, subset: str | None, substrate: str, split_file: Path | None = None,
    *, root: Path | None = None, dataset: Path | None = None,
):
    """Construct a supported local adapter using the same factory as the CLI."""
    if bench not in BENCHES:
        raise ValueError(f"unknown bench {bench!r}; expected one of {BENCHES}")
    if substrate not in SUBSTRATES:
        raise ValueError(f"unknown substrate {substrate!r}; expected one of {SUBSTRATES}")
    if bench not in SUPPORTED_BENCHES or substrate != "oc":
        raise ValueError(f"unsupported local combination: {bench}/{substrate}")
    if subset is not None:
        raise ValueError("--subset is not supported for demo or jb")
    if root is None:
        from .. import config

        root = config.ROOT
    adapter = build_adapter(bench, root, dataset)
    return with_split(adapter, bench, split_file) if split_file is not None else adapter


class _SplitAdapter:
    """Delegate benchmark operations while selecting tasks from a fixed partition."""

    def __init__(self, adapter, benchmark: str, path: Path):
        from ..benchmarks.tasks import load_splits

        self._adapter = adapter
        available = {task: adapter.domain_of(task) for task in adapter.tasks("all")}
        self._splits = load_splits(available, path, benchmark=benchmark)

    def __getattr__(self, name):
        return getattr(self._adapter, name)

    def tasks(self, split="all"):
        if split not in self._splits:
            raise ValueError(f"unknown split {split!r}")
        return list(self._splits[split])


def with_split(adapter, benchmark: str, path: Path):
    return _SplitAdapter(adapter, benchmark, path)


def cell_error(bench: str, substrate: str, subset: str | None) -> str | None:
    if bench in ("demo", "jb"):
        if substrate == "cx":
            return "--substrate cx is not supported for demo or jb."
        if subset is not None:
            return "--subset is not supported for demo or jb."
    return None


def not_supported(bench: str) -> str | None:
    """The message for a bench this port cannot run, or None when it can."""
    if bench in SUPPORTED_BENCHES:
        return None
    return (
        f"--bench {bench} is upstream-only on macOS (needs the upstream dataset/ tree); "
        f"use one of: {', '.join(SUPPORTED_BENCHES)}."
    )


def build_adapter(bench: str, root: Path, dataset: Path | None = None):
    """The adapter of a supported bench, keeping its runs under `<root>/runs`.

    Raises FileNotFoundError when the JobBench dataset is not on disk.
    """
    if bench == "demo":
        from ..demo import DemoAdapter

        return DemoAdapter(root)
    if bench == "jb":
        from ..benchmarks.jobbench import JobBenchAdapter

        adapter = JobBenchAdapter(dataset, runs_root=root / "runs")
        if not Path(adapter._dataset_root).is_dir():
            raise FileNotFoundError(
                f"no JobBench dataset at {adapter._dataset_root}; pass --dataset"
            )
        return adapter
    raise ValueError(f"unsupported bench {bench!r}")


def build_proposer(bench: str, adapter, root: Path):
    """The proposer of a bench: scripted for the demo, the proposer channel's model for jb."""
    if bench == "demo":
        from ..demo import DemoProposer

        return DemoProposer(adapter.spec.channels["proposer"])
    from ..core.proposer import Proposer

    return Proposer(adapter.spec.channels["proposer"], audit_dir=root / "audit")


def add_dataset_arg(p: argparse._ActionsContainer) -> None:
    p.add_argument(
        "--dataset",
        type=Path,
        default=None,
        help="jb only: the dataset directory holding <profession>/<task>/ "
        "(default: the job-bench-eval dependency's dataset/main)",
    )


def runs_root_for(adapter: None, /) -> Path:
    """macOS stub: scheduler state placeholder."""
    return Path.home() / ".local" / "share" / "harness2" / "runs"


def library_root_for(adapter: None, k: int, *, seed: int | None, tag: str = "") -> Path:
    """macOS stub: per-(benchmark, substrate, k, seed, tag) experience-library root."""
    variant = "oc"
    if seed is not None:
        variant += f"-s{int(seed)}"
    if tag:
        variant += f"-{tag}"
    return Path.home() / ".local" / "share" / "harness2" / "library" / variant


def summary_namespace(adapter: None, k: int, *, seed: int | None, tag: str = "") -> str:
    """macOS stub: the namespace whose task dirs hold summary.json."""
    return f"oc-agg-{k}" + (f"-s{int(seed)}" if seed is not None else "")


def add_cell_args(p: argparse._ActionsContainer) -> None:
    """The (benchmark, substrate) cell selectors; `p` may be a parser or an argument group."""
    p.add_argument(
        "--bench",
        required=True,
        choices=BENCHES,
        help="demo | jb (supported) | wb | lab (upstream-only)",
    )
    p.add_argument(
        "--subset", default=None, choices=WB_SUBSETS, help="WB only: office | web | code"
    )
    p.add_argument(
        "--substrate",
        default="oc",
        choices=SUBSTRATES,
        help="task-executor substrate: oc (opencode) | cx (codex)",
    )


def add_modes_arg(p: argparse._ActionsContainer) -> None:
    p.add_argument("--mode", "--modes", dest="modes", default=MODES_DEFAULT, help=MODES_HELP)


def add_run_identity_args(p: argparse._ActionsContainer) -> None:
    """The run-identity knobs that enter the namespace."""
    p.add_argument(
        "--k", type=int, default=1, help="scale: R=4k rollouts, P=3k improver sessions per task"
    )
    p.add_argument(
        "--seed", type=int, default=None, help="stream-order seed; omit for sorted task order"
    )
    add_modes_arg(p)


def parse_modes(raw: str) -> tuple[str, ...]:
    """'parallel,sequential' (or the on-disk tokens 'agg,seq') -> tokens in MODES order."""
    names = [s.strip() for s in raw.split(",") if s.strip()]
    if not names:
        raise ValueError(
            f"--modes takes a comma list of parallel | sequential (agg | seq), got {raw!r}"
        )
    # macOS stub: return tokens directly without schedule dependency
    valid_tokens = {"parallel": "agg", "sequential": "seq", "agg": "agg", "seq": "seq"}
    tokens = set()
    for name in names:
        token = valid_tokens.get(name.strip())
        if token is None:
            raise ValueError(f"--modes: unknown mode {name!r} (got {raw!r})")
        tokens.add(token)
    return tuple(t for t in ("agg", "seq") if t in tokens)


def mode_label(token: str) -> str:
    """Human name for an on-disk token ('agg' -> 'parallel'); unknown tokens pass through."""
    return {"agg": "parallel", "seq": "sequential"}.get(token, token)

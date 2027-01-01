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

"""Render the score report for one cell from cached judged.json rows — read-only.

macOS adaptation notes (CLI-B, simplified port per BENCH-B):
    - Supported: `--bench demo` and `--bench jb`. Reads `runs/<ns>/judged.json` written by `harness2 judge`
      for each requested k, prints `core.report.render`, and writes the same text to
      `<output>/report.txt`.
    - Costs and fallback counts come from the sweep's `summary.json` files, read-only. The only
      file written is `report.txt` under the output root; no sweep data is changed.
    - `--bench wb|lab` are upstream-only and exit with status 2.
    - Exit status 1 when any requested k has no judged rows.

    harness2 report --bench demo --k 1,2
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path

from ..core import judge as judge_core
from ..core import report as report_core
from . import _common as C
from . import judge as judge_cli
from .coverage_format import format_coverage
from .observation_state_format import format_observation_states

TITLES = {"demo": "Demo", "jb": "JobBench"}
_SCORED_FIELDS = {f.name for f in fields(judge_core.Scored)}


def _parse_ks(raw: str) -> list[int]:
    try:
        ks = [int(s) for s in raw.split(",") if s.strip()]
    except ValueError:
        raise ValueError(
            f"--k takes a comma list of positive integers, got {raw!r}"
        ) from None
    if not ks or any(k < 1 for k in ks):
        raise ValueError(f"--k takes a comma list of positive integers, got {raw!r}")
    if len(ks) != len(set(ks)):
        raise ValueError("--k must not contain duplicate values")
    return ks


def _costs(ns_dir: Path, k: int, modes: tuple[str, ...]) -> tuple[dict, dict]:
    """Fallback counts and spend per (mode, k), summed over the sweep's summary.json files."""
    fell_back: dict[tuple[str, int], int] = {}
    usd: dict[tuple[str, int], float] = {}
    for path in sorted(ns_dir.glob("*/summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for mode in modes:
            record = (summary.get("modes") or {}).get(mode) or {}
            key = (mode, k)
            fell_back[key] = fell_back.get(key, 0) + len(record.get("fell_back") or [])
            spent = sum(float(s.get("usd") or 0.0) for s in record.get("stages") or [])
            chosen = (summary.get("selections") or {}).get(mode) or {}
            spent += float(chosen.get("usd") or 0.0)
            usd[key] = usd.get(key, 0.0) + spent
    return fell_back, usd


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="harness2.cli.report", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    g = p.add_argument_group("run identity (names the sweeps)")
    g.add_argument("--k", default="1", help="comma list of scales to report, e.g. 1,2,3")
    g.add_argument(
        "--seed",
        type=int,
        default=None,
        help="stream-order seed of the sweep; omit for the seedless namespace",
    )
    C.add_modes_arg(g)
    p.add_argument(
        "--output", type=Path, default=Path("runs/sweep"), help="the sweep root run_sweep wrote"
    )
    args = p.parse_args(argv)

    refusal = C.not_supported(args.bench)
    if refusal:
        return C.usage_error(refusal)
    cell_error = C.cell_error(args.bench, args.substrate, args.subset)
    if cell_error:
        return C.usage_error(cell_error)
    try:
        modes = C.parse_modes(args.modes)
    except ValueError as exc:
        return C.usage_error(exc)
    try:
        ks = _parse_ks(args.k)
    except ValueError as exc:
        return C.usage_error(str(exc))

    root = args.output.expanduser().resolve()
    summaries: list[report_core.Summary] = []
    missing: list[int] = []
    for k in ks:
        ns_dir = judge_cli.namespace_dir(root, k, args.seed, args.bench)
        judged = ns_dir / judge_cli.JUDGED
        if not judged.is_file():
            missing.append(k)
            continue
        try:
            raw_rows = judge_cli._read_rows(judged)
        except (OSError, ValueError, RecursionError) as exc:
            print(f"cannot read judged data: {exc}", file=sys.stderr)
            return 2
        try:
            rows = [
                judge_core.Scored(**{f: r[f] for f in _SCORED_FIELDS if f in r})
                for r in raw_rows
                if r.get("mode") in modes
            ]
            fell_back, usd = _costs(ns_dir, k, modes)
            summaries += report_core.summarise(rows, fell_back=fell_back, usd=usd)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
            print(f"invalid report data: {exc}", file=sys.stderr)
            return 2

    if not summaries:
        print(
            f"no judged rows for k={','.join(map(str, ks))}; run `harness2 judge` first",
            file=sys.stderr,
        )
        return 1

    seed_note = f", seed {args.seed}" if args.seed is not None else ""
    text = report_core.render(summaries, title=f"{TITLES[args.bench]} sweep{seed_note}", bench=args.bench)
    # The root may contain a sweep from a different run identity.
    try:
        sweep = json.loads((root / "sweep.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        sweep = None
    if (isinstance(sweep, dict) and sweep.get("benchmark") == args.bench
            and sweep.get("seed") == args.seed and type(sweep.get("k")) is int
            and sweep["k"] in ks):
        scoped = dict(sweep)
        scoped["modes"] = list(modes)
        coverage = "\n".join(filter(None, (
            format_coverage(scoped), format_observation_states(scoped, modes),
        )))
        if coverage:
            label = f"\nSweep k={sweep['k']}\n" if len(ks) > 1 else ""
            text += "\n\n" + label + coverage
    out = root / "report.txt"
    out.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\n{out}")
    if missing:
        print(f"missing judged rows for k={','.join(map(str, missing))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

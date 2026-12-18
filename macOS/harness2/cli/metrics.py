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

"""Write one metrics file for a finished, judged sweep — read-only on the sweep data.

Reads `runs/<ns>/judged.json` (from `harness2.cli.judge`) and the sweep's `summary.json` files,
and adds `harness2.<run-id>.metrics.json` to `--metrics-dir`. Nothing is run, no model is used,
no service is started, and no existing file is changed or deleted. There is no default
directory: it must be a folder outside any git checkout, chosen by the person running this.

    python3 -m harness2.cli.metrics --bench demo --k 1 --metrics-dir ~/some/metrics-folder
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import fields
from pathlib import Path

from .. import __version__
from ..core import judge as judge_core
from ..core import metrics_export
from . import _common as C
from . import judge as judge_cli

_SCORED_FIELDS = {f.name for f in fields(judge_core.Scored)}


def _ledgers_and_fallbacks(ns_dir: Path, modes: tuple[str, ...]) -> tuple[list[dict], int]:
    """Per-task ledger dicts and the fall-back count over the sweep's summary.json files."""
    ledgers: list[dict] = []
    fell_back = 0
    for path in sorted(ns_dir.glob("*/summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for mode in modes:
            record = (summary.get("modes") or {}).get(mode) or {}
            fell_back += len(record.get("fell_back") or [])
            if isinstance(record.get("ledger"), dict):
                ledgers.append(record["ledger"])
    return ledgers, fell_back


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="harness2.cli.metrics", description=__doc__, formatter_class=C.HelpFormatter
    )
    C.add_cell_args(p.add_argument_group("cell"))
    g = p.add_argument_group("run identity (names the sweep)")
    g.add_argument("--k", type=int, default=1, help="scale of the sweep to export")
    g.add_argument("--seed", type=int, default=None, help="stream-order seed of the sweep")
    C.add_modes_arg(g)
    p.add_argument(
        "--output", type=Path, default=Path("runs/sweep"), help="the sweep root run_sweep wrote"
    )
    p.add_argument(
        "--metrics-dir",
        type=Path,
        required=True,
        help="where to add the file; must be outside any git checkout (no default)",
    )
    p.add_argument("--run-id", default=None, help="lowercase letters, digits, _ or -; default: from time")
    p.add_argument("--baseline-run-id", default=None, help="run to compare against, if any")
    p.add_argument("--proposer-model", default=None, help="model code recorded as a condition")
    p.add_argument("--selector-model", default=None, help="model code recorded as a condition")
    p.add_argument("--judge-model", default=None, help="model code recorded as a condition")
    args = p.parse_args(argv)

    refusal = C.not_supported(args.bench)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    try:
        modes = C.parse_modes(args.modes)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    root = args.output.expanduser().resolve()
    ns_dir = judge_cli.namespace_dir(root, args.k, args.seed, args.bench)
    judged = ns_dir / judge_cli.JUDGED
    if not judged.is_file():
        print(f"no judged rows for k={args.k}; run harness2.cli.judge first", file=sys.stderr)
        return 1
    rows = [
        judge_core.Scored(**{f: r[f] for f in _SCORED_FIELDS if f in r})
        for r in json.loads(judged.read_text(encoding="utf-8"))
        if r.get("mode") in modes
    ]
    if not rows:
        print("no judged rows for the requested modes", file=sys.stderr)
        return 1
    sweep_file = root / "sweep.json"
    sweep = json.loads(sweep_file.read_text(encoding="utf-8")) if sweep_file.is_file() else None
    ledgers, fell_back = _ledgers_and_fallbacks(ns_dir, modes)

    now = int(time.time())
    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S", time.gmtime(now))
    run_id = f"{args.bench}-k{args.k}-{run_id}" if args.run_id is None else run_id
    mode_name = modes[0] if len(modes) == 1 else "both"
    try:
        doc = metrics_export.build(
            run_id=run_id,
            module_version=__version__,
            rows=rows,
            k=args.k,
            mode=mode_name,
            benchmark=args.bench,
            sweep=sweep,
            ledgers=ledgers,
            fell_back=fell_back if ledgers else None,
            models={
                "proposer": args.proposer_model,
                "selector": args.selector_model,
                "judge": args.judge_model,
            },
            seed=args.seed,
            baseline_run_id=args.baseline_run_id,
            now=now,
        )
        path = metrics_export.write(args.metrics_dir, doc)
    except (ValueError, FileExistsError) as exc:
        print(f"not written: {exc}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

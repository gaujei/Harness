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
no service is started, and no existing file is changed or deleted. Only the newest 50 metrics
files stay in the folder: older ones are moved to the Trash. There is no default directory: it
must be a folder outside any git checkout, chosen by the person running this.

    python3 -m harness2.cli.metrics --bench demo --k 1 --metrics-dir ~/some/metrics-folder
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import MISSING, fields
from pathlib import Path

from .. import __version__
from ..core import judge as judge_core
from ..core import metrics_export
from . import _common as C
from . import judge as judge_cli

_SCORED_FIELDS = {f.name for f in fields(judge_core.Scored)}
_NEEDED = {f.name for f in fields(judge_core.Scored) if f.default is MISSING and f.default_factory is MISSING}


def _read_json(path: Path):
    """Parse a JSON file; anything unreadable as JSON, deep nesting included, is bad input."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except RecursionError:
        raise ValueError(f"{path.name} is nested too deeply") from None


def _load(path: Path, kind: type):
    """Read a JSON file whose top level must be a `kind`; any other shape is bad input."""
    data = _read_json(path)
    if not isinstance(data, kind):
        raise ValueError(f"{path.name} is not a JSON {kind.__name__}")
    return data


# Per-ledger ceilings that keep the arithmetic finite. A total over many tasks can still pass the
# 2**53 limit of the metrics format; the document check then refuses it and nothing is written.
_MAX_USD = 4e9
_MAX_COUNT = 2**31


def _number(value: object, what: str) -> float:
    """A money amount: a real finite number between 0 and a sane ceiling (missing means 0)."""
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} is not a number")
    if not 0 <= value <= _MAX_USD:  # also false for nan
        raise ValueError(f"{what} is outside 0..{_MAX_USD:g}")
    return float(value)


def _whole(value: object, what: str) -> int:
    """A whole count from 0 up to a sane ceiling (missing means 0)."""
    if value is None:
        return 0
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{what} is not a whole number")
    if not 0 <= value <= _MAX_COUNT:
        raise ValueError(f"{what} is outside 0..{_MAX_COUNT}")
    return value


def _score(value: object, what: str) -> int | float | None:
    """A judge's points. Some benchmarks weigh their criteria, so fractions are real data."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{what} is not a number")
    if not 0 <= value <= _MAX_COUNT:  # also false for nan
        raise ValueError(f"{what} is outside 0..{_MAX_COUNT}")
    return value


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} is not text")
    return value


def _object(value: object, what: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{what} is not a JSON object")
    return value


def _read_summaries(ns_dir: Path, mode: str, graded_tasks: set[str]) -> tuple[list[dict], int, list[str]]:
    """One mode's ledgers (with the selector's spend added as `selection_usd`), its fall-back
    count and the domains, read from the sweep's summary.json files.

    `fell_back` and `domains` are restricted to summaries whose task_id is in `graded_tasks`;
    ledgers are still all returned (build() filters them by graded task ids).
    """
    ledgers: list[dict] = []
    fell_back = 0
    domains: list[str] = []
    for path in sorted(ns_dir.glob("*/summary.json")):
        summary = _load(path, dict)
        record = _object(_object(summary.get("modes"), "modes").get(mode), f"modes.{mode}")
        # Compute task_id only after record is validated; read ledger task_id only if it's a dict.
        ledger = record.get("ledger")
        if isinstance(ledger, dict):
            raw_task_id = ledger.get("task_id")
        else:
            raw_task_id = None
        summary_id = str(summary.get("task_id") or path.parent.name)
        task_id = str(raw_task_id or summary_id)
        # A5b: if ledger has a non-empty task_id, it must match the summary's task_id.
        if isinstance(ledger, dict) and isinstance(raw_task_id, str) and raw_task_id and raw_task_id != summary_id:
            raise ValueError(
                f"ledger task_id {str(raw_task_id)!r} does not match summary task {summary_id!r} in {path}"
            )
        if task_id in graded_tasks:
            if summary.get("domain"):
                domains.append(str(summary["domain"]))
        listed = record.get("fell_back") or []
        if not isinstance(listed, list):
            raise ValueError("fell_back is not a JSON array")
        if task_id in graded_tasks:
            fell_back += len(listed)
        if isinstance(record.get("ledger"), dict):
            chosen = _object(_object(summary.get("selections"), "selections").get(mode), f"selections.{mode}")
            ledgers.append(
                {
                    **record["ledger"],
                    "task_id": task_id,
                    "usd": _number(record["ledger"].get("usd"), "ledger usd"),
                    "R": _whole(record["ledger"].get("R"), "ledger R"),
                    "P": _whole(record["ledger"].get("P"), "ledger P"),
                    "selection_usd": _number(chosen.get("usd"), "selection usd"),
                }
            )
    return ledgers, fell_back, domains


def _is_this_sweep(sweep: object, args, modes: tuple[str, ...]) -> bool:
    """Whether sweep.json describes exactly the one mode being exported.

    The file is written once for the whole root and covers every mode of its sweep, so its wall
    time can only stand for a single mode when the file names that mode and no other. A file
    that does not list its modes, or lists them in an odd shape, is never used.
    """
    if not isinstance(sweep, dict):
        return False
    listed = sweep.get("modes")
    return (
        sweep.get("k") == args.k
        and sweep.get("seed") == args.seed
        and sweep.get("benchmark") == args.bench
        and len(modes) == 1
        and isinstance(listed, list)
        and listed == [modes[0]]
    )


def _sweep_has_failures(sweep: object, args, modes: tuple[str, ...]) -> bool:
    """Whether sweep.json recorded failures for this run.

    The file counts only if it is a dict whose k, seed, benchmark match args and whose
    modes list contains every exported mode. Failures are recorded when domains is a list
    and any entry that is a dict has an "error" key or a "failed" value that is an int > 0.
    """
    if not isinstance(sweep, dict):
        return False
    listed = sweep.get("modes")
    if (
        sweep.get("k") != args.k
        or sweep.get("seed") != args.seed
        or sweep.get("benchmark") != args.bench
        or not isinstance(listed, list)
        or not all(m in listed for m in modes)
    ):
        return False
    domains = sweep.get("domains")
    if not isinstance(domains, list):
        return False
    for entry in domains:
        if not isinstance(entry, dict):
            continue
        if "error" in entry:
            return True
        failed = entry.get("failed")
        if isinstance(failed, int) and not isinstance(failed, bool) and failed > 0:
            return True
    return False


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
    cell_error = C.cell_error(args.bench, args.substrate, args.subset)
    if cell_error:
        print(cell_error, file=sys.stderr)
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
    try:
        return _export(args, modes, root, ns_dir, judged)
    except (ValueError, OSError) as exc:
        # Unreadable or odd input files and refused documents end here; anything else is a program
        # error and keeps its traceback. This covers building and writing too, so a ValueError
        # raised by a bug in those steps is also reported as "not written".
        print(f"not written: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


def _export(args, modes, root: Path, ns_dir: Path, judged: Path) -> int:
    rows = _load(judged, list)
    if not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{judged.name} holds rows that are not JSON objects")
    wanted = [r for r in rows if r.get("mode") in modes]
    if any(not _NEEDED <= r.keys() for r in wanted):
        raise ValueError(f"{judged.name} holds rows without all of: {', '.join(sorted(_NEEDED))}")
    for r in wanted:
        for name in ("task_id", "mode", "label", "run_id"):
            _text(r[name], f"row {name}")
        r["k"] = _whole(r["k"], "row k")
        for name in ("chosen_is_base", "all_pass"):
            if not isinstance(r.get(name, False), bool):
                raise ValueError(f"row {name} is not true or false")
        r["n_passed"] = _score(r.get("n_passed"), "row n_passed")
        r["n_criteria"] = _score(r.get("n_criteria"), "row n_criteria")
        # the tolerance lets a sum of fractional weights round just past its own maximum
        if r["n_passed"] is not None and r["n_criteria"] is not None and r["n_passed"] > r["n_criteria"] * (1 + 1e-9):
            raise ValueError("row n_passed is larger than n_criteria")
    all_rows = [judge_core.Scored(**{f: r[f] for f in _SCORED_FIELDS if f in r}) for r in wanted]
    missing = [m for m in modes if not any(r.mode == m for r in all_rows)]
    if missing:
        print(f"no judged rows for mode(s): {', '.join(missing)}", file=sys.stderr)
        return 1
    sweep_file = root / "sweep.json"
    sweep = _read_json(sweep_file) if sweep_file.is_file() else None  # any valid JSON
    has_failures = _sweep_has_failures(sweep, args, modes) if sweep is not None else False
    if sweep is not None and not _is_this_sweep(sweep, args, modes):
        sweep = None

    now = int(time.time())
    base_id = args.run_id or f"{args.bench}-k{args.k}-{time.strftime('%Y%m%d-%H%M%S', time.gmtime(now))}"
    suffix = len(modes) > 1
    # Build and check every file first, then write: a refusal leaves nothing behind.
    docs = []
    for mode in modes:
        mode_rows = [r for r in all_rows if r.mode == mode]
        graded_task_ids = {r.task_id for r in mode_rows if r.graded}
        ledgers, fell_back, domains = _read_summaries(ns_dir, mode, graded_task_ids)
        missing = graded_task_ids - {str(g.get("task_id", "")) for g in ledgers}
        if ledgers and missing:
            print(
                f"warning: no ledger for graded task(s) {sorted(missing)}; cost, rollouts_r and sessions_p are left out",
                file=sys.stderr,
            )
        baseline = args.baseline_run_id
        docs.append(
            metrics_export.build(
                run_id=f"{base_id}-{mode}" if suffix else base_id,
                module_version=__version__,
                rows=mode_rows,
                k=args.k,
                mode=mode,
                benchmark=args.bench,
                sweep=sweep,
                status="aborted" if has_failures else "done",
                domains=domains,
                ledgers=ledgers,
                fell_back=fell_back if ledgers else None,
                models={
                    "proposer": args.proposer_model,
                    "selector": args.selector_model,
                    "judge": args.judge_model,
                },
                seed=args.seed,
                baseline_run_id=f"{baseline}-{mode}" if baseline and suffix else baseline,
                now=now,
            )
        )
    taken = [d["run_id"] for d in docs if metrics_export.target_path(args.metrics_dir, d["run_id"]).exists()]
    if taken:
        print(f"not written: metrics file already exists (files are only added): {', '.join(taken)}", file=sys.stderr)
        return 1
    written: list[Path] = []
    try:
        for d in docs:
            written.append(metrics_export.write(args.metrics_dir, d))
    except (ValueError, OSError) as exc:
        if not written:
            raise
        # files are only ever added, so the ones already written stay; say which they are
        # docs are written in order, so what was not written is everything after the last success
        not_written = [d["run_id"] for d in docs[len(written):]]
        print(
            f"only partly written: {type(exc).__name__}: {exc}; already written: "
            f"{', '.join(str(path) for path in written)}"
            + f"; not written: {', '.join(not_written)}",
            file=sys.stderr,
        )
        return 1
    for path in written:
        print(path)
    try:
        moved = metrics_export.trim(args.metrics_dir, protect=written)
    except OSError as exc:
        print(f"not all old metrics files were moved: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 0
    if moved:
        print(f"moved {len(moved)} old metrics files to the Trash", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

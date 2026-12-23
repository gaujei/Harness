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

"""One metrics file per finished sweep, in the format of the mesh "metrics and comparison" draft.

The file is `harness2.<run_id>.metrics.json`: read-only data for a viewer, never an instruction.
It holds aggregates over the sweep's tasks (one data point per metric); per-task values, task
content, trajectories, paths and error text are never written. Values are integers; a value
that was not measured is left out, never written as 0.

Nothing here runs a sweep, starts a service or deletes anything. The writer refuses an existing
file (files are only added) and a directory inside a git checkout. `trim` moves this module's
files beyond the newest KEEP_FILES to the Trash; it deletes nothing.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
import time
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import report as report_core
from .judge import Scored

SCHEMA_VERSION = "1"
MODULE_ID = "harness2"
MAX_BYTES = 1 << 20
KEEP_FILES = 50
MAX_METRICS = 32
MAX_KEYS = 64
MAX_TEXT = 64  # code points, for parameter_set / conditions values
MAX_SUMMARY = 120
_RUN_ID = re.compile(r"[a-z0-9_-]{1,64}")
_NAME = re.compile(r"[a-z0-9_]{1,64}")
# An identifier: one name, or `org/name`, with an optional quantisation tail `@q4_k_m`. No
# second slash, no `@host.tld`, no leading slash, so it cannot hold an e-mail or a path.
_PART = r"[A-Za-z0-9][A-Za-z0-9._:+-]*"
# The quantisation tail looks like `q4_k_m`, `iq3`, `f16`, `bf16`: letters then a digit.
_IDENT = re.compile(rf"{_PART}(/{_PART})?(@[A-Za-z]{{1,3}}[0-9][A-Za-z0-9_]{{0,12}})?")
_PATHISH = {"users", "home", "volumes", "private", "var", "tmp", "etc", "opt", "usr", "root"}

# Shapes that must never reach a metrics file, whatever field they are in. A model code cannot
# be told apart from every host name by form alone; this refuses the evident shapes only.
_PRIVATE_PATTERNS = (
    re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}"),  # IPv4 address
    # e-mail, `user@host`; a quantisation tail such as `model@q4_k_m` is the one thing allowed
    re.compile(r"[^\s@]+@(?![A-Za-z]{1,3}[0-9][A-Za-z0-9_]{0,12}(?:\s|$))[^\s@]+"),
    re.compile(r"(?i)(?:^|[\s=:/])[a-z]:[\\/]"),  # drive path `C:/x`, `D:\x`
    re.compile(r"(?:^|[\s=:])(?:/|~|\.\.?/)[^\s]"),  # absolute or home path
    re.compile(r"(?i)\b(?:users|home|volumes|private|var|etc|opt|usr|tmp)/[^\s]"),  # path of a folder
    re.compile(r"\\\\|[A-Za-z0-9]\\[A-Za-z0-9]"),  # back-slash path
    re.compile(r"(?i)(?:^|[^a-z0-9])localhost(?:$|[^a-z0-9])"),
    re.compile(r"(?i)\.(?:local|lan|internal|home|corp|intranet|com|net|org|io|dev|cloud)(?:$|[^a-z0-9])"),
    re.compile(r"(?i)\.(?:json|txt|py|md|log|ya?ml|toml|sh|env|pem|key)$"),
    re.compile(r"(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|glpat-[A-Za-z0-9_-]{12,}"),
    re.compile(r"AKIA[0-9A-Z]{12,}|xox[a-z]-[A-Za-z0-9-]{8,}|AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"[A-Za-z0-9+/_=-]{40,}"),  # a long unbroken secret-looking run
    re.compile(r"-----BEGIN"),
)


def _private_shape(text: str) -> bool:
    return any(p.search(text) for p in _PRIVATE_PATTERNS)


def _check_private(value: str, where: str) -> None:
    if _private_shape(value):
        raise ValueError(f"{where}: looks like private data (address, path, key or host name)")
MAX_POINTS = 2000
MAX_INT = 2**53
_DIRECTIONS = ("higher_better", "lower_better", "none")
_SOURCES = ("detected", "probe", "derived", "manual")

METHOD_JUDGE = "h2.judge.v1"
METHOD_JUDGE_V2 = "h2.judge.v2"
METHOD_LEDGER = "h2.ledger.v1"
METHOD_SCHEDULE = "h2.schedule.v1"
RATE_SCALE = 1_000_000
SCORE_SCALE = 1000


def task_set_fp(task_ids: Sequence[str]) -> str:
    """Identity of a task set: the sorted task ids hashed, so no id text is stored."""
    joined = "\n".join(sorted(set(task_ids)))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:32]


def _text(value: object, field: str) -> str:
    """An identifier-like value: refused, never cut, when it does not fit the format."""
    s = str(value)
    if len(s) > MAX_TEXT:
        raise ValueError(f"{field}: longer than {MAX_TEXT} characters")
    if not _IDENT.fullmatch(s) or ".." in s or s.split("/", 1)[0].lower() in _PATHISH:
        raise ValueError(f"{field}: not an identifier (a name, `org/name`, or `name@quant`)")
    _check_private(s, field)
    return s


def _domain(domains: Sequence[str]) -> str:
    """One label for the sweep's domains: the name, `multi`, or `unknown`; never free text."""
    names = sorted({str(d) for d in domains})
    if not names:
        return "unknown"
    if len(names) > 1:
        return "multi"
    label = re.sub(r"[^A-Za-z0-9._+-]+", "_", names[0]).strip("_")
    if not label or len(label) > MAX_TEXT or _private_shape(names[0]) or _private_shape(label):
        return "d-" + hashlib.sha256(names[0].encode("utf-8")).hexdigest()[:16]
    return label


def _platform() -> str:
    return "Windows" if sys.platform.startswith("win") else "macOS"


def _metric(
    name: str,
    unit: str,
    direction: str,
    value: int,
    *,
    now: int,
    sample_size: int,
    method_id: str,
    source: str = "detected",
    scale: int = 1,
) -> dict:
    return {
        "name": name,
        "unit": unit,
        "direction": direction,
        "scale": scale,
        "source": source,
        "method_id": method_id,
        "sample_size": int(sample_size),
        "downsampled": "no",
        "points": [{"t": now, "step": 1, "value": int(value)}],
    }


def _wall_ms(sweep: Mapping | None) -> int | None:
    try:
        start = datetime.fromisoformat(str((sweep or {})["started_at"]))
        end = datetime.fromisoformat(str((sweep or {})["finished_at"]))
        ms = int((end - start).total_seconds() * 1000)
    except (KeyError, ValueError, TypeError):
        return None
    return ms if ms >= 0 else None


def _thousandths(value: float) -> int:
    """A judge's points in thousandths, halves rounded up; weighted scores are fractions."""
    return int((Decimal(str(value)) * SCORE_SCALE).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def build(
    *,
    run_id: str,
    module_version: str,
    rows: Sequence[Scored],
    k: int,
    mode: str,
    benchmark: str,
    sweep: Mapping | None = None,
    domains: Sequence[str] = (),
    ledgers: Sequence[Mapping] = (),
    fell_back: int | None = None,
    models: Mapping[str, str] | None = None,
    seed: int | None = None,
    pool_policy: str | None = None,
    base_harness_fp: str | None = None,
    baseline_run_id: str | None = None,
    status: str = "done",
    summary: str = "",
    now: int | None = None,
    platform: str | None = None,
) -> dict:
    """The metrics document for one sweep. Aggregates only; unmeasured values are omitted."""
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError(f"run_id must be lowercase letters, digits, _ or -: {run_id!r}")
    if status not in ("running", "done", "aborted"):
        raise ValueError(f"unknown status: {status!r}")
    if any(r.k != k for r in rows):
        raise ValueError("rows of different k cannot share one metrics file")
    if any(r.mode != mode for r in rows):
        raise ValueError("one metrics file holds one mode; write a file per mode")
    if baseline_run_id is not None and not _RUN_ID.fullmatch(baseline_run_id):
        raise ValueError("baseline_run_id must look like a run_id")
    now = int(time.time()) if now is None else int(now)

    graded = [r for r in rows if r.graded]
    metrics: list[dict] = []
    n_tasks = len({r.task_id for r in graded})

    if graded:
        num = sum(_thousandths(r.n_passed) for r in graded)
        den = sum(_thousandths(r.n_criteria) for r in graded)
        n = n_tasks
        metrics.append(
            _metric("pass_num", "score", "higher_better", num, now=now, sample_size=n, method_id=METHOD_JUDGE_V2, scale=SCORE_SCALE)
        )
        metrics.append(
            _metric("pass_den", "score", "none", den, now=now, sample_size=n, method_id=METHOD_JUDGE_V2, scale=SCORE_SCALE)
        )
        if den > 0:
            metrics.append(
                _metric(
                    "pass_rate",
                    "ratio",
                    "higher_better",
                    num * RATE_SCALE // den,
                    now=now,
                    sample_size=n,
                    method_id=METHOD_JUDGE_V2,
                    source="derived",
                    scale=RATE_SCALE,
                )
            )
        metrics.append(
            _metric(
                "all_pass_tasks",
                "count",
                "higher_better",
                sum(1 for r in graded if r.all_pass),
                now=now,
                sample_size=n,
                method_id=METHOD_JUDGE,
            )
        )
        for name, kind in (("chose_final", "final"), ("chose_candidate", "candidate")):
            metrics.append(
                _metric(
                    name,
                    "count",
                    "none",
                    sum(1 for r in graded if report_core._kind(r) == kind),
                    now=now,
                    sample_size=n,
                    method_id=METHOD_SCHEDULE,
                )
            )
        metrics.append(
            _metric(
                "kept_base",
                "count",
                "none",
                sum(1 for r in graded if r.chosen_is_base),
                now=now,
                sample_size=n,
                method_id=METHOD_SCHEDULE,
            )
        )

    if rows:
        all_tasks = {r.task_id for r in rows}
        graded_tasks = {r.task_id for r in graded}
        ungraded = len(all_tasks - graded_tasks)
        metrics.append(
            _metric(
                "ungraded_tasks",
                "count",
                "lower_better",
                ungraded,
                now=now,
                sample_size=len(all_tasks),
                method_id=METHOD_JUDGE,
                source="derived",
            )
        )

    if ledgers:
        for g in ledgers:
            for key in ("usd", "selection_usd"):
                if not math.isfinite(float(g.get(key) or 0.0)):
                    raise ValueError(f"ledger {key} must be a finite number")
        graded_task_ids = {r.task_id for r in graded}
        graded_ledgers = [g for g in ledgers if str(g.get("task_id", "")) in graded_task_ids]
        ungraded_ledgers = [g for g in ledgers if str(g.get("task_id", "")) not in graded_task_ids]
        # If at least one graded task has no ledger, the three cost metrics would be understated;
        # treat as unmeasured (same as no graded ledgers at all).
        missing = graded_task_ids - {str(g.get("task_id", "")) for g in ledgers}
        if graded_ledgers and not missing:
            m = len({str(g.get("task_id", i)) for i, g in enumerate(graded_ledgers)})
            metrics.append(
                _metric(
                    "cost_usd_micro",
                    "usd_micro",
                    "lower_better",
                    # What the ledger records, plus the selector's spend, which it records outside.
                    sum(
                        round((float(g.get("usd") or 0.0) + float(g.get("selection_usd") or 0.0)) * 1_000_000)
                        for g in graded_ledgers
                    ),
                    now=now,
                    sample_size=m,
                    method_id=METHOD_LEDGER,
                )
            )
            metrics.append(
                _metric(
                    "rollouts_r",
                    "count",
                    "none",
                    sum(int(g.get("R") or 0) for g in graded_ledgers),
                    now=now,
                    sample_size=m,
                    method_id=METHOD_LEDGER,
                )
            )
            metrics.append(
                _metric(
                    "sessions_p",
                    "count",
                    "none",
                    sum(int(g.get("P") or 0) for g in graded_ledgers),
                    now=now,
                    sample_size=m,
                    method_id=METHOD_LEDGER,
                )
            )
        # ungraded_cost_usd_micro: summed cost of ledgers whose task is not graded.
        if ungraded_ledgers:
            m_un = len({str(g.get("task_id", i)) for i, g in enumerate(ungraded_ledgers)})
            metrics.append(
                _metric(
                    "ungraded_cost_usd_micro",
                    "usd_micro",
                    "lower_better",
                    sum(
                        round((float(g.get("usd") or 0.0) + float(g.get("selection_usd") or 0.0)) * 1_000_000)
                        for g in ungraded_ledgers
                    ),
                    now=now,
                    sample_size=m_un,
                    method_id=METHOD_LEDGER,
                )
            )

    if fell_back is not None:
        metrics.append(
            _metric(
                "fell_back",
                "count",
                "lower_better",
                int(fell_back),
                now=now,
                sample_size=len({r.task_id for r in graded}),
                method_id=METHOD_SCHEDULE,
            )
        )

    wall = _wall_ms(sweep)
    if wall is not None:
        # wall_ms is the elapsed time of the run_sweep invocation that wrote sweep.json (finished_at
        # minus started_at). It is one measurement, not per task, so its sample size is 1; tasks a
        # resumed run skipped, and judging time, are not part of it.
        metrics.append(
            _metric(
                "wall_ms",
                "ms",
                "lower_better",
                wall,
                now=now,
                sample_size=1,
                method_id=METHOD_SCHEDULE,
                source="derived",
            )
        )

    conditions: dict = {
        "domain": _domain(domains),
        "platform": _text(platform or _platform(), "platform"),
        "benchmark": _text(benchmark, "benchmark"),
        "k": int(k),
        "task_set_fp": task_set_fp([r.task_id for r in rows]),
    }
    for role in ("proposer", "selector", "judge"):
        conditions[f"{role}_model"] = _text((models or {}).get(role) or "unknown", f"{role}_model")

    parameter_set: dict = {"mode": _text(mode, "mode"), "code_version": _text(module_version, "code_version")}
    if seed is not None:
        parameter_set["seed"] = int(seed)
    if pool_policy:
        parameter_set["pool_policy"] = _text(pool_policy, "pool_policy")
    if base_harness_fp:
        parameter_set["base_harness_fp"] = _text(base_harness_fp, "base_harness_fp")

    doc: dict = {
        "schema_version": SCHEMA_VERSION,
        "module_id": MODULE_ID,
        "run_id": run_id,
        "module_version": _text(module_version, "module_version"),
        "created_at": now,
        "updated_at": now,
        "status": status,
        "summary": (summary or f"{benchmark} sweep, k={k}, mode={mode}")[:MAX_SUMMARY],
        "parameter_set": parameter_set,
        "conditions": conditions,
        "metrics": metrics,
    }
    if baseline_run_id:
        doc["baseline_run_id"] = baseline_run_id
    validate(doc)
    return doc


def _walk(value: object, where: str) -> None:
    if isinstance(value, float):
        raise ValueError(f"{where}: floating point is not allowed")
    if isinstance(value, Mapping):
        for key, item in value.items():
            if isinstance(key, str):
                _walk(key, f"{where} key")
            _walk(item, f"{where}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _walk(item, f"{where}[{index}]")
    elif isinstance(value, str):
        if any(ord(c) < 32 or ord(c) == 127 or unicodedata.category(c) in ("Cf", "Cs") for c in value):
            raise ValueError(f"{where}: control or invisible formatting character in string")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError(f"{where}: string is not valid UTF-8 text") from None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate(doc: Mapping) -> None:
    """Refuse a document that would break the strict format. Raises ValueError."""
    _walk(doc, "doc")
    if doc.get("schema_version") != SCHEMA_VERSION or doc.get("module_id") != MODULE_ID:
        raise ValueError("wrong schema_version or module_id")
    if not _RUN_ID.fullmatch(str(doc.get("run_id", ""))):
        raise ValueError("bad run_id")
    if "baseline_run_id" in doc and not _RUN_ID.fullmatch(str(doc["baseline_run_id"])):
        raise ValueError("bad baseline_run_id")
    if doc.get("status") not in ("running", "done", "aborted"):
        raise ValueError("bad status")
    for field in ("created_at", "updated_at"):
        if not _is_int(doc.get(field)) or not 0 <= doc[field] < MAX_INT:
            raise ValueError(f"{field} must be an integer Unix time in seconds")
    if doc["updated_at"] < doc["created_at"]:
        raise ValueError("updated_at is earlier than created_at")
    if not isinstance(doc.get("module_version"), str) or not 1 <= len(doc["module_version"]) <= MAX_TEXT:
        raise ValueError(f"module_version must be 1 to {MAX_TEXT} characters")
    if not isinstance(doc.get("summary"), str):
        raise ValueError("summary must be text")
    for section in ("parameter_set", "conditions"):
        body = doc.get(section)
        if not isinstance(body, Mapping):
            raise ValueError(f"{section} must be an object")
        if len(body) > MAX_KEYS:
            raise ValueError(f"{section}: more than {MAX_KEYS} keys")
        for key, value in body.items():
            if not isinstance(key, str) or not 1 <= len(key) <= MAX_KEYS:
                raise ValueError(f"{section}: key {key!r} must be 1 to {MAX_KEYS} characters")
            if not isinstance(value, (bool, int, str)):
                raise ValueError(f"{section}.{key}: only bool, int and str values are allowed")
            if isinstance(value, int) and not isinstance(value, bool) and abs(value) >= MAX_INT:
                raise ValueError(f"{section}.{key}: integer out of range")
            if isinstance(value, str) and len(value) > MAX_TEXT:
                raise ValueError(f"{section}.{key}: longer than {MAX_TEXT} characters")
    if len(doc["summary"]) > MAX_SUMMARY:
        raise ValueError("summary is too long")
    if any(ch in doc["summary"] for ch in "@/\\") or _private_shape(doc["summary"]):
        raise ValueError("summary: looks like private data (address, path, key or host name)")
    _check_private(doc["module_version"], "module_version")
    for section in ("parameter_set", "conditions"):
        for key, value in doc[section].items():
            _check_private(str(key), f"{section} key")
            if isinstance(value, str):
                _check_private(value, f"{section}.{key}")
    metrics = doc.get("metrics")
    if not isinstance(metrics, (list, tuple)):
        raise ValueError("metrics must be a list")
    if len(metrics) > MAX_METRICS:
        raise ValueError(f"more than {MAX_METRICS} metrics")
    names: set[str] = set()
    for metric in metrics:
        if not isinstance(metric, Mapping):
            raise ValueError("every metric must be an object")
        name = str(metric.get("name", ""))
        if not _NAME.fullmatch(name) or name in names:
            raise ValueError(f"bad or duplicate metric name: {name!r}")
        names.add(name)
        for field in ("unit", "method_id"):
            if not isinstance(metric.get(field), str) or not 1 <= len(metric[field]) <= MAX_TEXT:
                raise ValueError(f"{name}: {field} must be 1 to {MAX_TEXT} characters")
            _check_private(metric[field], f"{name}.{field}")
        if metric.get("direction") not in _DIRECTIONS or metric.get("source") not in _SOURCES:
            raise ValueError(f"{name}: bad direction or source")
        if not _is_int(metric.get("scale")) or not 1 <= metric["scale"] <= 10**9:
            raise ValueError(f"{name}: scale must be an integer from 1 to 1e9")
        if not _is_int(metric.get("sample_size")) or not 0 <= metric["sample_size"] < MAX_INT:
            raise ValueError(f"{name}: sample_size must be an integer >= 0")
        if metric.get("downsampled") not in ("yes", "no"):
            raise ValueError(f"{name}: downsampled must be yes or no")
        points = metric.get("points")
        if not isinstance(points, (list, tuple)):
            raise ValueError(f"{name}: points must be a list")
        if len(points) > MAX_POINTS:
            raise ValueError(f"{name}: more than {MAX_POINTS} points")
        last_step = None
        for point in points:
            if not isinstance(point, Mapping):
                raise ValueError(f"{name}: every point must be an object")
            if not all(_is_int(point.get(f)) for f in ("t", "step", "value")):
                raise ValueError(f"{name}: points need integer t, step and value")
            if any(abs(point[f]) >= MAX_INT for f in ("t", "step", "value")):
                raise ValueError(f"{name}: point value out of range")
            if last_step is not None and point["step"] < last_step:
                raise ValueError(f"{name}: steps must not decrease")
            last_step = point["step"]


def _inside_git_checkout(path: Path) -> bool:
    """Whether `path` is in a work tree (`.git` dir or file) or a bare repository."""
    for p in (path, *path.parents):
        if (p / ".git").exists():
            return True
        if all((p / name).exists() for name in ("HEAD", "objects", "refs")):
            return True
    return False


def _refuse_git_checkout(directory: Path) -> None:
    # GIT_DIR and GIT_WORK_TREE can make any folder a work tree, through git settings that are
    # easy to read wrongly; rather than guess which folder they mean, refuse while they are set.
    named = [name for name in ("GIT_DIR", "GIT_WORK_TREE") if os.environ.get(name)]
    if named:
        raise ValueError(
            f"metrics files must not be written inside a git checkout, and {' and '.join(named)} "
            "can make any folder one; unset and run again"
        )
    if _inside_git_checkout(directory):
        raise ValueError("metrics files must not be written inside a git checkout")


def target_path(out_dir: Path | str, run_id: str) -> Path:
    """The file `write` would create for `run_id` in `out_dir` (nothing is created)."""
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("bad run_id")
    return Path(out_dir).expanduser().resolve() / f"{MODULE_ID}.{run_id}.metrics.json"


def write(out_dir: Path | str, doc: Mapping) -> Path:
    """Write `harness2.<run_id>.metrics.json` atomically; never overwrite, never inside git.

    Only the last directory is created: the parent must already exist.
    """
    validate(doc)
    directory = Path(out_dir).expanduser().resolve()
    text = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    data = text.encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("metrics file would exceed 1 MiB")
    _refuse_git_checkout(directory)
    if not directory.parent.is_dir():
        raise ValueError(f"parent folder of the metrics directory does not exist: {directory.parent.name}")
    made = None if directory.exists() else directory
    directory.mkdir(exist_ok=True)
    # Check again: the folder may have been swapped for a link, or become a checkout, meanwhile.
    try:
        directory = directory.resolve()
        _refuse_git_checkout(directory)
    except (ValueError, OSError):
        if made is not None:
            with contextlib.suppress(OSError):  # the refusal, not the tidying, is the message
                made.rmdir()
        raise
    target = target_path(directory, doc["run_id"])
    tmp = directory / f".{target.name}.{os.getpid()}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(tmp, flags, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        # A hard link fails when the target exists, so an existing file is never replaced.
        os.link(tmp, target)
    except FileExistsError:
        if target.exists():
            raise FileExistsError(
                f"metrics file already exists (files are only added): {target.name}"
            ) from None
        raise
    except OSError:
        if made is not None:
            tmp.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                made.rmdir()
        raise
    finally:
        tmp.unlink(missing_ok=True)
    return target


def _own_file_age(path: Path) -> tuple[int, int] | None:
    """(`created_at`, modification time) of a metrics file this module wrote; else None.

    The time written inside the file comes first: copying or syncing a folder resets the other.
    """
    prefix, suffix = f"{MODULE_ID}.", ".metrics.json"
    name = path.name
    if not (name.startswith(prefix) and name.endswith(suffix)):
        return None
    if not _RUN_ID.fullmatch(name[len(prefix):-len(suffix)]):
        return None
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            return None
        doc = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(doc, dict) or doc.get("module_id") != MODULE_ID:
        return None
    created = doc.get("created_at")
    return (created if _is_int(created) else 0), info.st_mtime_ns


def _mount_root(path: Path) -> Path:
    while not os.path.ismount(path):
        path = path.parent
    return path


def _trash_for(directory: Path) -> Path:
    """The Trash on the same volume as `directory`: files can only be moved within a volume."""
    home_trash = Path.home() / ".Trash"
    if home_trash.is_dir() and home_trash.stat().st_dev == directory.stat().st_dev:
        return home_trash
    if directory.stat().st_dev == Path.home().stat().st_dev:
        raise NotADirectoryError("there is no Trash folder in the home folder")
    shared = _mount_root(directory) / ".Trashes"
    if not shared.is_dir():  # Finder makes it, with rights we could not give it: never ours to make
        raise NotADirectoryError("the volume holding the metrics folder has no Trash")
    trash = shared / str(os.getuid())
    trash.mkdir(mode=0o700, exist_ok=True)
    return trash


def trim(directory: Path | str, keep: int | None = None, protect: Sequence[Path] = ()) -> list[Path]:
    """Keep the newest `keep` (default KEEP_FILES) metrics files; move older ones to the Trash.

    Only files this module wrote are looked at. Files in `protect` always stay and count toward
    `keep`. Nothing is deleted: the old files go into a new folder in the Trash of their volume.
    OSError, saying how many were moved, is raised when not all could be. Returns the former
    paths of the files moved.
    """
    keep = KEEP_FILES if keep is None else keep
    directory = Path(directory).expanduser().resolve()
    protected = {Path(p).resolve() for p in protect}
    found = [(age, p.name, p) for p in directory.iterdir() if (age := _own_file_age(p)) is not None]
    room = max(keep - sum(p in protected for _, _, p in found), 0)
    old = sorted((f for f in found if f[2] not in protected), reverse=True)[room:]
    if not old:
        return []
    trash = _trash_for(directory)
    # a new folder each time, so nothing already in the Trash can be replaced
    bin_dir = Path(tempfile.mkdtemp(prefix="harness2-metrics-", dir=trash))
    moved: list[Path] = []
    for _, name, path in sorted(old):
        try:
            os.rename(path, bin_dir / name)
        except FileNotFoundError:
            continue  # someone else already took it away
        except OSError as exc:
            if not moved:
                with contextlib.suppress(OSError):
                    bin_dir.rmdir()  # ours and empty
            raise OSError(f"moved {len(moved)} of {len(old)}: {type(exc).__name__}: {exc}") from exc
        moved.append(path)
    if not moved:
        with contextlib.suppress(OSError):
            bin_dir.rmdir()  # everything had gone already
    return moved

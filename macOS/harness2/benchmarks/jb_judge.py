# Copyright 2026 Google LLC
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

"""Rubric scoring with JobBench's own judge program (``eval/judge.py`` in job-bench-eval).

macOS port of the scoring half of upstream's JobBench adapter. The judge program is not in this
repository: it comes from the job-bench-eval checkout, run with a Python that has its
dependencies (openai, pandas, openpyxl, mammoth, pdfplumber, python-pptx).

Differences from upstream: the judge model is reached through any OpenAI-compatible endpoint,
by default the local one, with no cloud credentials fetched; and the judge is given only a copy
of the deliverables, in an environment holding none of the host's variables but PATH.

A failed judge is ``None``, never a zero.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from .. import config

log = logging.getLogger(__name__)

MAX_WORKERS = 2  # one local model serves every request
MAX_RETRIES = 3
TIMEOUT_PER_RUBRIC = 600
TIMEOUT = 3600
MAX_RSS_BYTES = 4 * 1024**3  # the judge reads solver-written files outside any sandbox
CACHE_VERSION = 3  # change it when a stored report can no longer be trusted
# Judges running at once, however many selections are being scored: they share one model.
_slots = threading.BoundedSemaphore(2)

# What the judge needs to turn a deliverable into text. Without one of them it does not fail:
# it grades "[ERROR: ... not available]" as if it were the deliverable, a real zero.
_REQUIRED_MODULES = ("openai", "pandas", "openpyxl", "mammoth", "pdfplumber", "pptx")
# Older mammoth versions follow a Word file's links to read local files into the prompt.
_MIN_MAMMOTH = (1, 11, 0)
_environment_ok: dict[str, str | None] = {}

_FAILURE_PREFIXES = (
    "opus judge failed",
    "failed after",
    "failed to get judge response",
    "judge raised an exception:",
)


def model_id() -> str:
    """The judge model as the endpoint names it."""
    return config.JUDGE_MODEL.removeprefix("lmstudio/")


def _api_key() -> str:
    """The configured key. A server on this machine needs none, but the client wants one."""
    if config.JUDGE_API_KEY:
        return config.JUDGE_API_KEY
    local = urlsplit(config.JUDGE_BASE_URL).hostname in ("127.0.0.1", "localhost", "::1")
    return "local" if local else ""


def unavailable() -> str | None:
    """Why the judge cannot run, or None when it can."""
    if not config.JUDGE_MODEL:
        return "HARNESS2_JUDGE_MODEL is not set"
    program = _judge_program()
    if not program.is_file():
        return f"the JobBench judge is missing: {program}"
    if b"JUDGE_REASONING_EFFORT" not in program.read_bytes():
        return (
            f"{program} lacks upstream's patch (third_party/patches/job-bench-eval-judge.diff): "
            "a model that thinks can use all of the unpatched judge's output limit and answer nothing"
        )
    python = config.jb_judge_python()
    if not python.is_file():
        return f"the judge's Python is missing: {python} (set HARNESS2_JB_JUDGE_PYTHON)"
    if not _api_key():
        return "HARNESS2_JUDGE_API_KEY is not set, and the judge endpoint is not on this machine"
    return _check_environment(python)


_PROBE = """
import importlib, importlib.metadata as md, sys
missing = []
for name in sys.argv[1:]:
    try:
        importlib.import_module(name)
    except Exception:
        missing.append(name)
if missing:
    sys.exit("missing: " + ", ".join(missing))
version = tuple(int(p) for p in md.version("mammoth").split(".")[:3] if p.isdigit())
print(version)
"""


def _check_environment(python: Path) -> str | None:
    """Whether the judge's Python has what it needs; a good answer is remembered."""
    key = f"{python}:{python.stat().st_mtime_ns}"
    if key in _environment_ok:
        return _environment_ok[key]
    try:
        done = subprocess.run(
            [str(python), "-I", "-c", _PROBE, *_REQUIRED_MODULES],
            capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return f"the judge's Python {python} cannot be run: {exc}"
    if done.returncode != 0:
        return f"the judge's Python {python} is not set up: {done.stderr.strip()[-200:]}"
    try:
        version = eval_version(done.stdout)
    except ValueError:
        return f"the judge's Python {python} did not report mammoth's version"
    reason = None
    if version < _MIN_MAMMOTH:
        reason = f"mammoth {version} in {python} is too old; need >= {_MIN_MAMMOTH}"
    if reason is None:
        _environment_ok[key] = None
    return reason


def eval_version(text: str) -> tuple[int, ...]:
    """Parse the "(1, 11, 0)" the probe prints."""
    parts = text.strip().strip("()").split(",")
    return tuple(int(part) for part in parts if part.strip())


def _judge_program() -> Path:
    return config.jb_repo() / "eval" / "judge.py"


def cache_part() -> str:
    """What a stored report depends on besides the deliverables and the rubrics."""
    program = hashlib.sha256(_judge_program().read_bytes()).hexdigest() if (
        _judge_program().is_file()
    ) else ""
    return "\0".join(
        [str(CACHE_VERSION), model_id(), config.JUDGE_BASE_URL, config.JB_JUDGE_REASONING_EFFORT, program]
    )


def _rss(pid: int) -> int:
    """Resident memory of a process in bytes, 0 if it is gone."""
    try:
        done = subprocess.run(
            ["/bin/ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, timeout=10
        )
        return int(done.stdout.strip() or 0) * 1024
    except (subprocess.SubprocessError, OSError, ValueError):
        return 0


def _supervise(argv, *, env, cwd, max_rss: int, timeout: float, label: str):
    """Run argv, stopping it past `max_rss` bytes resident or `timeout` seconds. Returns
    (returncode, stdout, stderr), or None if it was stopped. Raises OSError if it could not
    start. At most two
    such programs run at once, the judges and the SQLite renderings together."""
    with _slots:
        try:
            proc = subprocess.Popen(
                argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
            )
        except OSError as exc:
            # Not the file's fault: the caller must not turn this into a verdict on it.
            raise OSError(f"{label} did not start: {exc}") from exc
        deadline = time.monotonic() + timeout
        while True:
            try:
                out, err = proc.communicate(timeout=0.25)
                return proc.returncode, out, err
            except subprocess.TimeoutExpired:
                reason = None
                if time.monotonic() > deadline:
                    reason = "took too long"
                elif _rss(proc.pid) > max_rss:
                    reason = f"used more than {max_rss >> 20} MiB"
                if reason:
                    proc.kill()
                    proc.communicate()
                    log.warning("%s stopped: it %s", label, reason)
                    return None


def run(output_dir: Path, rubrics: Path, details: Path, label: str) -> bool:
    """Run the judge on `output_dir`, which writes `details`. False if it did not finish.

    It is stopped if it grows past MAX_RSS_BYTES: its input is written by the solver.
    """
    argv = [
        str(config.jb_judge_python()), "-I", str(_judge_program()),
        "--output-dir", str(output_dir),
        "--rubrics-file", str(rubrics),
        "--details-file", str(details),
        "--judge-model", model_id(),
        "--api-base", config.JUDGE_BASE_URL,
        "--max-workers", str(MAX_WORKERS),
        "--max-retries", str(MAX_RETRIES),
        "--timeout-per-rubric", str(TIMEOUT_PER_RUBRIC),
        "--evaluated-model", label,
    ]
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "LANG": "en_US.UTF-8",
        "JUDGE_API_KEY": _api_key(),
        "JUDGE_REASONING_EFFORT": config.JB_JUDGE_REASONING_EFFORT,
    }
    try:
        done = _supervise(
            argv, env=env, cwd=output_dir, max_rss=MAX_RSS_BYTES, timeout=TIMEOUT,
            label=f"judge for {label}",
        )
    except OSError as exc:
        log.warning("%s", exc)
        return False
    if done is None:
        return False
    if done[0] != 0:
        log.warning("judge exited %d for %s: %s", done[0], label, done[2][-300:])
        return False
    return True


# Runs in a program of its own, because the file is the solver's: a few KB can unpack to
# gigabytes. The row is cut to a few characters per column inside SQLite, and the columns,
# value size, running time and output are capped.
_RENDER = r"""
import sqlite3, sys, time
from urllib.parse import quote
path, max_chars = sys.argv[1], int(sys.argv[2])
parts, size = ["=== Schema ==="], 0
con = sqlite3.connect("file:" + quote(path) + "?mode=ro&immutable=1", uri=True)
deadline = time.monotonic() + 20
con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
con.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 100)
con.set_progress_handler(lambda: int(time.monotonic() > deadline), 100_000)
try:
    parts += [r[0] for r in con.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")]
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for table in tables[:100]:
        quoted = '"' + table.replace('"', '""') + '"'
        parts.append("\n=== Table: " + table + " ===")
        try:
            names = [r[1] for r in con.execute("PRAGMA table_info(" + quoted + ")")][:100]
            cut = ", ".join(
                'substr(CAST("' + n.replace('"', '""') + '" AS TEXT), 1, 200)' for n in names
            ) or "1"
            total = con.execute("SELECT COUNT(*) FROM " + quoted).fetchone()[0]
            parts.append("-- total_rows: " + str(total) + "; shown at most 500")
            parts.append(",".join(names))
            for row in con.execute("SELECT " + cut + " FROM " + quoted + " LIMIT 500"):
                line = ",".join("" if v is None else str(v) for v in row)
                size += len(line)
                parts.append(line)
                if size > max_chars:
                    break
        except sqlite3.Error as exc:
            parts.append("[ERROR reading table " + table + ": " + str(exc)[:200] + "]")
        if size > max_chars:
            parts.append("... [truncated]")
            break
except sqlite3.Error as exc:
    parts.append("[ERROR: " + str(exc)[:200] + "]")
sys.stdout.write("\n".join(parts)[: max_chars + 10_000])
"""
RENDER_MAX_RSS = 1 << 30


def sqlite_text(path: Path, *, max_chars: int = 200_000) -> str:
    """A bounded text rendering of a SQLite file written by the solver.

    The judge prints every value of every table row in full, so a small file whose values
    expand when read would give it a prompt of any size.
    """
    from ..platform.pyexec import python_executable

    try:
        exe = python_executable()
    except RuntimeError as exc:
        log.warning("cannot render %s: %s", path.name, exc)
        raise OSError(str(exc)) from exc

    done = _supervise(
        [exe, "-I", "-c", _RENDER, str(path), str(max_chars)],
        env={"PATH": os.environ.get("PATH", os.defpath)}, cwd=path.parent,
        max_rss=RENDER_MAX_RSS, timeout=60, label=f"rendering of {path.name}",
    )
    if done is None or done[0] != 0:
        return "[ERROR: this SQLite file is too large or not readable to be shown]"
    return done[1]


def _judge_failed(got: dict) -> bool:
    """True when the JUDGE failed (a transport error, or an error-only report), as
    opposed to the run merely scoring badly."""
    err = got.get("error")
    if isinstance(err, str) and err.strip() and not (got.get("rubrics") or got.get("details")):
        return True
    for key in ("overall_reasoning", "reasoning", "error"):
        value = got.get(key)
        if isinstance(value, str) and "judge failed" in value.lower():
            return True
    reasons = (
        (r.get("result") or {}).get("overall_reasoning") or r.get("overall_reasoning")
        for r in (got.get("rubrics") or got.get("details") or [])
        if isinstance(r, dict)
    )
    return any(str(v or "").lower().startswith(_FAILURE_PREFIXES) for v in reasons)


def read_details(details: Path) -> dict | None:
    """The judge's report, if it is complete. A report of failure is moved aside, so that the
    judge starts over; a partial one is left for it to resume."""
    try:
        got = json.loads(details.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(got, dict):
        return None
    if _judge_failed(got):
        os.replace(details, details.with_name(details.name + ".judge_failed"))
        log.warning("the judge failed; see %s.judge_failed", details)
        return None
    rubrics, total = got.get("rubrics"), got.get("total_count")
    if isinstance(rubrics, list) and isinstance(total, int) and 0 < total and len(rubrics) < total:
        log.warning("partial judge report (%d/%d rubrics): %s", len(rubrics), total, details)
        return None
    return got


def parse_details(got: dict) -> dict | None:
    """Weighted total_score / max_score, with a labelled unweighted fallback."""
    try:
        results = [r.get("result") or {} for r in got.get("rubrics") or []]
        n_c = sum(int(r.get("criteria_count") or 0) for r in results)
        n_p = sum(int(r.get("criteria_passed") or 0) for r in results)
        total = float(got.get("total_score") or 0)
        mx = float(got.get("max_score") or 0)
    except (AttributeError, TypeError, ValueError):
        return None
    if not mx:
        if n_c <= 0:
            return None
        return {
            "n_passed": n_p,
            "n_criteria": n_c,
            "all_pass": n_p == n_c,
            "metric": "unweighted-fallback",
        }
    return {
        "n_passed": total,
        "n_criteria": mx,
        "all_pass": bool(n_c > 0 and n_p == n_c),
        "metric": "weighted",
        "criteria_passed": n_p,
        "criteria_count": n_c,
        "judge_model": str(got.get("judge_model") or ""),
    }


def no_output_score(rubrics: Path) -> dict | None:
    """A run that delivered nothing is a real zero, built from the rubric weights."""
    try:
        data = json.loads(rubrics.read_text(encoding="utf-8"))
        entries = data.get("rubrics") or data.get("evaluation_rubrics") or []
        mx, n_c = 0.0, 0
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            mx += float(entry.get("weight") or 0)
            criterion = entry.get("criterion", [])
            n_c += 1 if isinstance(criterion, str) else len(list(criterion))
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    if not mx:
        return None
    return {
        "n_passed": 0.0,
        "n_criteria": mx,
        "all_pass": False,
        "metric": "weighted",
        "criteria_passed": 0,
        "criteria_count": n_c,
        "no_output": True,
    }

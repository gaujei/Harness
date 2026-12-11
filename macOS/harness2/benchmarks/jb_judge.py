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

import json
import logging
import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from .. import config

log = logging.getLogger(__name__)

MAX_WORKERS = 2  # one local model serves every request
MAX_RETRIES = 3
TIMEOUT_PER_RUBRIC = 600
TIMEOUT = 3600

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
    if not _judge_program().is_file():
        return f"the JobBench judge is missing: {_judge_program()}"
    if not config.jb_judge_python().is_file():
        return (
            f"the judge's Python is missing: {config.jb_judge_python()} "
            "(set HARNESS2_JB_JUDGE_PYTHON)"
        )
    if not _api_key():
        return "HARNESS2_JUDGE_API_KEY is not set, and the judge endpoint is not on this machine"
    return None


def _judge_program() -> Path:
    return config.jb_repo() / "eval" / "judge.py"


def run(output_dir: Path, rubrics: Path, details: Path, label: str) -> bool:
    """Run the judge on `output_dir`, which writes `details`. False if it did not finish."""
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
        done = subprocess.run(
            argv, env=env, cwd=output_dir, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, errors="replace", timeout=TIMEOUT,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        log.warning("judge did not finish for %s: %s", label, exc)
        return False
    if done.returncode != 0:
        log.warning("judge exited %d for %s: %s", done.returncode, label, done.stderr[-300:])
        return False
    return True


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

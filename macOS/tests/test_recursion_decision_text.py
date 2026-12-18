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

"""Tests for recursion.decision_text and its use on the schedule decisions path.

Ported from the Windows port (D-9/D-10).

A failed stage's error text can quote a grader-verdict marker. decision_text redacts the
markers before the text is passed on as `decisions`. No real CLI runs: the schedule test stubs
the selection step.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from harness2.core import context
from harness2.core import recursion as R
from harness2.core import runmark, schedule, selection
from harness2.core.selection import Selection

MARKERS = context.GRADER_VERDICT_MARKERS
BASE = {"AGENTS.md": "base\n"}


def _stage(notes: str = "", error: str = "") -> R.Stage:
    return R.Stage(label="inv1", dim="x", tree=dict(BASE), notes=notes, error=error)


def test_decision_text_plain_notes_unchanged() -> None:
    assert R.decision_text(_stage(notes="kept the edit")) == "kept the edit"


def test_decision_text_falls_back_to_error() -> None:
    assert R.decision_text(_stage(error="write refused: bad path")) == "write refused: bad path"


@pytest.mark.parametrize("marker", MARKERS)
def test_decision_text_redacts_each_marker(marker: str) -> None:
    assert R.decision_text(_stage(error=f"before {marker} after")) == "before [redacted] after"


def test_decision_text_redacts_multiple() -> None:
    out = R.decision_text(_stage(error=" | ".join(MARKERS)))
    assert not any(marker in out for marker in MARKERS)
    assert out.count("[redacted]") == len(MARKERS)


def test_decision_text_empty() -> None:
    assert R.decision_text(_stage()) == ""


def test_decision_text_redacts_notes() -> None:
    out = R.decision_text(_stage(notes=f"model said {MARKERS[0]}"))
    assert not any(marker in out for marker in MARKERS)


def test_schedule_decisions_contain_no_marker(tmp_path: Path, monkeypatch) -> None:
    marker = MARKERS[0]
    bad = R.Stage(label="inv1", dim="x", tree=dict(BASE), error=f"edit quoted {marker}")
    mode_result = R.ModeResult(
        mode="sequential", task_id="t1", k=1, stages=[bad], trees={"base": dict(BASE)}
    )
    seen: dict = {}

    def fake_reflect(task_id, sel, candidates, **kwargs):
        seen.update(kwargs["decisions"])
        return {}

    monkeypatch.setattr(R, "run_mode", lambda *a, **kw: mode_result)
    monkeypatch.setattr(selection, "selection_pool", lambda *a, **kw: {})
    monkeypatch.setattr(
        selection,
        "trivial_selection",
        lambda task_id, k, mode, candidates, **kw: Selection(
            task_id=task_id, mode=mode, k=k, chosen_label="base", ok=True
        ),
    )
    monkeypatch.setattr(selection, "reflect_adoption", fake_reflect)
    monkeypatch.setattr(schedule, "_tree_is_base", lambda *a, **kw: True)
    monkeypatch.setattr(runmark, "fingerprint", lambda p: "fp")

    n = SimpleNamespace(
        task_dir=lambda root, task_id: tmp_path,
        run_id=lambda *a, **kw: "run",
    )
    mode_lib = SimpleNamespace(context_dir=lambda: tmp_path)
    res = schedule.TaskResult(task_id="t1", domain="d", k=1)

    schedule._run_one_mode(
        "sequential",
        "t1",
        1,
        [],
        adapter=None,
        prop=None,
        selector=None,
        n=n,
        runs_root=tmp_path,
        mode_lib=mode_lib,
        base_tree=dict(BASE),
        surface=None,
        pool_policy="finals",
        res=res,
    )

    assert seen == {"inv1": "edit quoted [redacted]"}
    assert not any(m in value for value in seen.values() for m in MARKERS)

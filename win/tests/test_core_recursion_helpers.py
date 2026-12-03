# Copyright 2026 Harness² Windows Adaptation Contributors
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

"""Tests for harness2/core/recursion.py helpers and data classes (WIN-TEST task 6).

Covers Stage, ModeResult, _accept_tree, _roll, _roll_many, _record_sessions and the run_mode
dispatch. The benchmark adapter is tests/fixtures/fake_adapter.FakeAdapter; no real CLI runs.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from harness2.core import recursion as R
from harness2.core.ledger import Ledger
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec
from tests.fixtures.fake_adapter import FakeAdapter


def _adapter(tmp_path: Path) -> FakeAdapter:
    ch = ChannelSpec(kind="opencode", model="test-model")
    spec = BenchSpec(
        name="test_bench",
        runs_root=tmp_path / "runs",
        install_mode="workspace_agents_md",
        prompts=BenchPrompts(work="drafting"),
        channels={"proposer": ch, "selector": ch},
    )
    return FakeAdapter(spec, tmp_path / "fake")


SKILL = "skills/doc_review/SKILL.md"
SKILL_BODY = "---\nname: doc_review\ndescription: review docs\n---\n# Doc review\n"


def _run_id(label: str) -> str:
    return f"run-{label}"


def test_mode_result_ok_and_to_dict() -> None:
    led = Ledger(mode="agg", task_id="t1", k=1)
    base_tree = {"AGENTS.md": "base\n"}
    ok_stage = R.Stage(label="agg1", dim="AGG", tree=base_tree, kept_base=True)
    bad_stage = R.Stage(label="agg2", dim="AGG", tree=base_tree, fell_back=True)
    failed_stage = R.Stage(
        label="agg3",
        dim="AGG",
        tree=base_tree,
        fell_back=True,
        execution_failed=True,
        error="x" * 500,
    )

    good = R.ModeResult(
        mode="agg", task_id="t1", k=1, stages=[ok_stage], finals=["agg1"], ledger=led
    )
    assert good.ok is True

    no_finals = R.ModeResult(mode="agg", task_id="t1", k=1, stages=[ok_stage])
    assert no_finals.ok is False

    with_errors = R.ModeResult(
        mode="agg", task_id="t1", k=1, stages=[ok_stage], finals=["agg1"], errors=["boom"]
    )
    assert with_errors.ok is False

    with_failed = R.ModeResult(
        mode="agg", task_id="t1", k=1, stages=[failed_stage], finals=["agg3"]
    )
    assert with_failed.ok is False

    mixed = R.ModeResult(
        mode="agg", task_id="t1", k=1, stages=[ok_stage, bad_stage], finals=["agg1"]
    )
    assert mixed.fell_back == ["agg2"]

    d = good.to_dict()
    assert d["finals"] == ["agg1"]
    assert "stages" in d
    assert d["ledger"] is not None and d["ledger"]["mode"] == "agg"
    assert d["kept_base"] == ["agg1"]

    d_fail = R.ModeResult(
        mode="agg", task_id="t1", k=1, stages=[failed_stage], finals=["agg3"]
    ).to_dict()
    assert len(d_fail["stages"][0]["error"]) <= 400
    assert d_fail["ledger"] is None


def test_accept_tree_kept_base_flag(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    surface = adapter.substrate.surface()
    fallback = {"AGENTS.md": "base\n"}

    same = dict(fallback)
    assert R._accept_tree(surface, adapter, same, fallback, "agg1") == (True, "")

    added = {**fallback, SKILL: SKILL_BODY}
    assert R._accept_tree(surface, adapter, added, fallback, "agg2") == (False, "")


def test_accept_tree_rejections(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    surface = adapter.substrate.surface()
    fallback = {"AGENTS.md": "base\n"}

    # A skill that invokes a script it does not ship is rejected. The table's "reserved script"
    # example does not fail in current code; see the characteristic check below.
    missing = {**fallback, SKILL: SKILL_BODY + "\nRun `python scripts/check_totals.py` first.\n"}
    kept, err = R._accept_tree(surface, adapter, missing, fallback, "agg1")
    assert err != ""
    assert "scripts/check_totals.py" in err

    # Characteristic: a reserved script name referenced by a skill is skipped, not rejected.
    reserved_ref = {**fallback, SKILL: SKILL_BODY + "\nRun `python scripts/read_doc.py` first.\n"}
    assert R._accept_tree(surface, adapter, reserved_ref, fallback, "agg1") == (False, "")

    # adapter.validate_tree raising ValueError is reported, not raised.
    adapter.validate_error = ValueError("bad tree")
    kept, err = R._accept_tree(surface, adapter, dict(fallback), fallback, "agg2")
    assert err != ""
    assert "bad tree" in err
    adapter.validate_error = None

    # A grader-verdict marker in a file body is rejected.
    graded = {**fallback, SKILL: SKILL_BODY + '\n"pass_rate": 0.9\n'}
    kept, err = R._accept_tree(surface, adapter, graded, fallback, "agg3")
    assert err != ""


def test_roll_success_records_rollout(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    work = tmp_path / "work"
    led = Ledger(mode="agg", task_id="t1", k=1)
    seen: list[object] = []
    orig_execute = adapter.execute

    def recording_execute(task_id, harness_dir, run_id, **kw):
        seen.append(harness_dir)
        return orig_execute(task_id, harness_dir, run_id, **kw)

    adapter.execute = recording_execute  # type: ignore[method-assign]

    tree = {"AGENTS.md": "x\n"}
    rv = R._roll(adapter, led, "t1", "agg1", tree, _run_id, work)
    assert rv.ok is True
    assert rv.delivered is True
    assert led.labels("rollout") == ["agg1"]
    assert (work / "harnesses" / "agg1" / "AGENTS.md").is_file()
    assert seen[-1] == work / "harnesses" / "agg1"

    rv_none = R._roll(adapter, led, "t1", "base", None, _run_id, work)
    assert seen[-1] is None
    assert rv_none.ok is True
    assert not (work / "harnesses" / "base").exists()


def test_roll_failures_are_recorded_not_raised(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    work = tmp_path / "work"
    led = Ledger(mode="agg", task_id="t1", k=1)

    adapter.execute_errors = {"run-agg1": RuntimeError("rollout died")}
    rv = R._roll(adapter, led, "t1", "agg1", None, _run_id, work)
    assert rv.ok is False
    assert rv.delivered is False
    assert "RuntimeError" in rv.error
    assert led.labels("rollout") == ["agg1"]

    missing = tmp_path / "does-not-exist"
    orig_execute = adapter.execute
    adapter.execute = lambda task_id, harness_dir, run_id, **kw: missing  # type: ignore[method-assign]
    rv2 = R._roll(adapter, led, "t1", "agg2", None, _run_id, work)
    assert rv2.ok is False
    assert rv2.delivered is False
    assert "missing run directory" in rv2.error
    assert led.labels("rollout") == ["agg1", "agg2"]
    adapter.execute = orig_execute  # type: ignore[method-assign]


def test_roll_many_ledger_order_stable(tmp_path: Path) -> None:
    labels = ["agg1", "agg2", "agg3", "agg4"]
    items = [(lbl, {"AGENTS.md": f"body {lbl}\n"}) for lbl in labels]

    adapter_a = _adapter(tmp_path / "a")
    led_a = Ledger(mode="agg", task_id="t1", k=1)
    res_a = R._roll_many(
        adapter_a, led_a, "t1", items, _run_id, tmp_path / "a" / "work", width=4
    )

    adapter_b = _adapter(tmp_path / "b")
    led_b = Ledger(mode="agg", task_id="t1", k=1)
    res_b = R._roll_many(
        adapter_b, led_b, "t1", items, _run_id, tmp_path / "b" / "work", width=1
    )

    def _summary(res):
        return {
            k: (v.label, v.run_id, v.ok, v.delivered, v.error) for k, v in sorted(res.items())
        }

    assert _summary(res_a) == _summary(res_b)
    assert led_a.labels("rollout") == labels
    assert led_b.labels("rollout") == labels


def test_roll_many_empty_and_zero_width(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    led = Ledger(mode="agg", task_id="t1", k=1)
    work = tmp_path / "work"
    assert R._roll_many(adapter, led, "t1", [], _run_id, work, width=4) == {}

    items = [("agg1", {"AGENTS.md": "a\n"})]
    out = R._roll_many(adapter, led, "t1", items, _run_id, work, width=0)
    assert set(out) == {"agg1"}
    assert out["agg1"].ok is True


def test_record_sessions_order(tmp_path: Path) -> None:
    led = Ledger(mode="seq", task_id="t1", k=1)
    stages = [
        R.Stage(label="inv1", dim="INV", tree={}, usd=0.5, attempts=2, cached=True),
        R.Stage(label="dom1", dim="DOM", tree={}, usd=0.25, attempts=1, cached=False),
    ]
    R._record_sessions(led, stages)
    assert led.labels("session") == ["inv1", "dom1"]
    inv, dom = led.entries
    assert inv.attempts == 2 and inv.cached is True
    assert dom.attempts == 1 and dom.cached is False


def test_run_mode_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, tuple, dict]] = []

    def fake_parallel(*a, **kw):
        calls.append(("agg", a, kw))
        return "P"

    def fake_sequential(*a, **kw):
        calls.append(("seq", a, kw))
        return "S"

    monkeypatch.setattr(R, "run_parallel", fake_parallel)
    monkeypatch.setattr(R, "run_sequential", fake_sequential)

    assert R.run_mode("agg", 1, x=2) == "P"
    assert R.run_mode("seq", 3, y=4) == "S"
    assert [c[0] for c in calls] == ["agg", "seq"]
    assert calls[0][1] == (1,) and calls[0][2] == {"x": 2}
    assert calls[1][1] == (3,) and calls[1][2] == {"y": 4}

    with pytest.raises(ValueError):
        R.run_mode("zzz", 1)
    assert len(calls) == 2


def test_harness_dir_rejects_bad_labels(tmp_path: Path) -> None:
    for label in ("", ".", "..", "bad\x00label"):
        with pytest.raises(ValueError, match="label"):
            R._harness_dir(tmp_path, label)


def test_harness_dir_plain_label_unchanged(tmp_path: Path) -> None:
    for label in ("base", "c1"):
        assert R._harness_dir(tmp_path, label) == tmp_path / "harnesses" / label


def test_harness_dir_absolute_and_drive_labels_stay_inside(tmp_path: Path) -> None:
    root = (tmp_path / "harnesses").resolve()
    for label in ("/abs/x", r"C:\abs\x", "C:x", "D:x"):
        assert R._harness_dir(tmp_path, label).resolve().is_relative_to(root)


def test_harness_dir_collision_is_known(tmp_path: Path) -> None:
    assert R._harness_dir(tmp_path, "a/b") == R._harness_dir(tmp_path, "a__b")


def test_roll_rejects_bad_label_without_tree(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    work = tmp_path / "work"
    led = Ledger(mode="agg", task_id="t1", k=1)
    with pytest.raises(ValueError, match="label"):
        R._roll(adapter, led, "t1", "..", None, _run_id, work)


# Labels are internal (inv1, agg1), not external input. Both separator variants are now
# contained under work_dir/harnesses/. The backslash form is only a separator on Windows.
@pytest.mark.parametrize(
    "label",
    [
        pytest.param(
            "..\\x",
            marks=pytest.mark.skipif(
                sys.platform != "win32", reason="backslash is a Windows separator"
            ),
            id="backslash",
        ),
        pytest.param("../x", id="slash"),
    ],
)
def test_roll_label_cannot_escape_workdir(tmp_path: Path, label: str) -> None:
    adapter = _adapter(tmp_path)
    work = tmp_path / "work"
    led = Ledger(mode="agg", task_id="t1", k=1)
    R._roll(adapter, led, "t1", label, {"AGENTS.md": "x\n"}, _run_id, work)
    outside = [
        p
        for p in work.rglob("*")
        if p.is_file() and "harnesses" not in p.relative_to(work).parts
    ]
    assert outside == []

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

"""TEST-A: core.recursion — mode dispatch, per-mode result records, and tree acceptance.

The full parallel and sequential runs call the proposer and are covered by the demo sweep;
this file pins the deterministic contract around them.
"""

import pytest

from harness2.core import recursion
from harness2.core import tree as harness_tree
from harness2.core.ledger import Ledger
from harness2.core.recursion import ModeResult, Stage, _accept_tree, run_mode
from harness2.demo import DemoAdapter
from harness2.substrate.opencode import OPENCODE_SURFACE


def _result(**kw) -> ModeResult:
    base = dict(mode="agg", task_id="t1", k=1)
    base.update(kw)
    return ModeResult(**base)


def test_ok_requires_finals_and_no_errors_or_failed_stages():
    assert not _result().ok  # no finals
    assert _result(finals=["agg1"]).ok
    assert not _result(finals=["agg1"], errors=["boom"]).ok
    failed = Stage(label="inv1", dim="INV", tree={}, execution_failed=True)
    assert not _result(finals=["agg1"], stages=[failed]).ok


def test_fell_back_lists_stage_labels():
    stages = [
        Stage(label="inv1", dim="INV", tree={}, fell_back=True),
        Stage(label="dom1", dim="DOM", tree={}),
    ]
    assert _result(stages=stages).fell_back == ["inv1"]


def test_to_dict_summarises_stages_and_ledger():
    stages = [
        Stage(label="inv1", dim="INV", tree={}, kept_base=True, usd=0.5, attempts=2,
              error="x" * 500),
        Stage(label="dom1", dim="DOM", tree={}, fell_back=True),
    ]
    led = Ledger(mode="agg", task_id="t1", k=1)
    led.rollout("base1")
    d = _result(finals=["agg1"], stages=stages, ledger=led).to_dict()
    assert d["ok"] is True
    assert d["fell_back"] == ["dom1"]
    assert d["kept_base"] == ["inv1"]
    assert d["stages"][0]["usd"] == 0.5 and d["stages"][0]["attempts"] == 2
    assert len(d["stages"][0]["error"]) == 400  # error text is clipped in the record
    assert d["ledger"]["R"] == 1
    assert _result().to_dict()["ledger"] is None


def test_run_mode_dispatches_on_token(monkeypatch):
    calls = []
    monkeypatch.setattr(recursion, "run_parallel", lambda *a, **kw: calls.append("agg") or "A")
    monkeypatch.setattr(recursion, "run_sequential", lambda *a, **kw: calls.append("seq") or "S")
    assert run_mode("agg", 1, x=2) == "A"
    assert run_mode("seq") == "S"
    assert calls == ["agg", "seq"]


def test_run_mode_rejects_unknown_token():
    with pytest.raises(ValueError, match="exactly two"):
        run_mode("parallel")


@pytest.fixture
def demo_adapter(tmp_path):
    return DemoAdapter(tmp_path / "demo")


def _base_tree(adapter):
    return harness_tree.read_tree(OPENCODE_SURFACE, adapter.base_harness())


def test_accept_unchanged_tree_is_kept_and_valid(demo_adapter):
    base = _base_tree(demo_adapter)
    kept, err = _accept_tree(OPENCODE_SURFACE, demo_adapter, dict(base), base, "inv1")
    assert kept is True
    assert err == ""


def test_accept_edited_valid_tree_is_not_kept_as_base(demo_adapter):
    base = _base_tree(demo_adapter)
    new = dict(base)
    new["scripts/summarize.py"] = base["scripts/summarize.py"] + "# edit\n"
    kept, err = _accept_tree(OPENCODE_SURFACE, demo_adapter, new, base, "inv1")
    assert kept is False
    assert err == ""


def test_accept_rejects_missing_required_script(demo_adapter):
    base = _base_tree(demo_adapter)
    new = {k: v for k, v in base.items() if k != "scripts/summarize.py"}
    _kept, err = _accept_tree(OPENCODE_SURFACE, demo_adapter, new, base, "inv1")
    assert "scripts/summarize.py" in err


def test_accept_rejects_grader_verdict_in_tree(demo_adapter):
    base = _base_tree(demo_adapter)
    new = dict(base)
    new["systemprompt.md"] = '{"pass_rate": 1.0}'
    _kept, err = _accept_tree(OPENCODE_SURFACE, demo_adapter, new, base, "inv1")
    assert "grader-verdict marker" in err


# Harness directory containment (ported from the Windows port's D-8 fix): a label such as
# "../x" must not place files outside work_dir/harnesses/.
def test_harness_dir_rejects_bad_labels(tmp_path):
    for label in ("", ".", "..", "bad\x00label"):
        with pytest.raises(ValueError, match="label"):
            recursion._harness_dir(tmp_path, label)


def test_harness_dir_plain_label_unchanged(tmp_path):
    for label in ("base", "c1", "inv1"):
        assert recursion._harness_dir(tmp_path, label) == tmp_path / "harnesses" / label


def test_harness_dir_absolute_labels_stay_inside(tmp_path):
    root = (tmp_path / "harnesses").resolve()
    for label in ("/abs/x", "../x", "a/../../x", r"C:\abs\x", "C:x"):
        assert recursion._harness_dir(tmp_path, label).resolve().is_relative_to(root)


def test_roll_label_cannot_escape_workdir(tmp_path, demo_adapter):
    work = tmp_path / "work"
    ledger = Ledger(mode="agg", task_id="t1", k=1)
    tree = _base_tree(demo_adapter)
    task_id = demo_adapter.task_ids()[0] if hasattr(demo_adapter, "task_ids") else "t1"
    recursion._roll(demo_adapter, ledger, task_id, "../x", tree, lambda label: "run-x", work)
    outside = [
        p
        for p in work.rglob("*")
        if p.is_file() and "harnesses" not in p.relative_to(work).parts
    ]
    assert outside == []
    assert not (tmp_path / "work" / "x").exists()


def test_roll_rejects_bad_label_without_tree(tmp_path, demo_adapter):
    ledger = Ledger(mode="agg", task_id="t1", k=1)
    with pytest.raises(ValueError, match="label"):
        recursion._roll(demo_adapter, ledger, "t1", "..", None, lambda label: "r", tmp_path / "work")

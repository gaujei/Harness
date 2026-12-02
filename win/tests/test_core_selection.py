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

"""Tests for harness2/core/selection.py (WIN-TEST task 5).

The selector `Proposer` is a fake that returns scripted replies or raises `ProposerError`;
the benchmark adapter is `tests/fixtures/fake_adapter.FakeAdapter`. No real CLI runs.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness2.core import selection as S
from harness2.core import tree as harness_tree
from harness2.core.judge import judge_selections
from harness2.core.library import Library, has_experience
from harness2.core.proposer import Reply, ProposerError
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec, RunView
from tests.fixtures.fake_adapter import FakeAdapter


class FakeProposer:
    """Returns scripted answers in order; a list item that is an exception is raised."""

    def __init__(self, answers=()) -> None:
        self.answers = list(answers)
        self.calls: list[str] = []

    def call(self, mission: str, root: Path, label: str) -> Reply:
        self.calls.append(label)
        item = self.answers.pop(0)
        if isinstance(item, BaseException):
            raise item
        return Reply(label=label, text=item, ok=True, cost_usd=0.5)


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


def _rv(adapter: FakeAdapter, label: str, *, delivered: bool = True) -> RunView:
    run_dir = adapter.root / "runs" / f"r-{label}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return RunView(
        label=label, run_id=f"r-{label}", run_dir=run_dir, ok=True, delivered=delivered
    )


def _cands(adapter: FakeAdapter, *labels: str) -> dict[str, RunView]:
    return {lbl: _rv(adapter, lbl) for lbl in labels}


def test_anon_ids_and_assign_ids_stable(tmp_path: Path) -> None:
    assert [S._anon_id(i) for i in (0, 25, 26, 27)] == ["A", "Z", "AA", "AB"]

    labels = ["agg1", "agg2", "base1", "agg3"]
    first = S.assign_ids(labels, task_id="t1", k=3, mode="agg")
    again = S.assign_ids(labels, task_id="t1", k=3, mode="agg")
    assert first == again

    other_mode = S.assign_ids(labels, task_id="t1", k=3, mode="seq")
    # The mapping may differ after a mode change, but it must still be a bijection onto the
    # input labels.
    assert set(other_mode.values()) == set(labels)
    assert set(first.values()) == set(labels)


def test_order_and_pool_construction(tmp_path: Path) -> None:
    items = ["x1", "g1", "x2", "g2"]
    ordered = S.order_graded_first(items, lambda x: x.startswith("g"))
    assert ordered == ["g1", "g2", "x1", "x2"]

    adapter = _adapter(tmp_path)
    rollouts = _cands(adapter, "agg1", "agg2", "agg3", "base1")
    agg_pool = S.selection_pool("agg", 2, rollouts, [rollouts["base1"]])
    assert set(agg_pool) == {"agg1", "agg2"}
    assert "base1" not in agg_pool

    seq_rollouts = _cands(adapter, "c1", "c2", "base1")
    seq_pool = S.selection_pool("seq", 2, seq_rollouts, [seq_rollouts["base1"]])
    assert set(seq_pool) == {"c1", "c2"}

    missing = S.selection_pool("seq", 2, _cands(adapter, "c1"), [])
    assert set(missing) == {"c1"}


def test_run_selection_happy_path(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    cands = _cands(adapter, "agg1", "agg2")
    prop = FakeProposer(["```choice\nA\n```\n<why>reason</why>"])
    work = tmp_path / "work"

    sel = S.run_selection(
        "t1", 2, "agg", cands, adapter=adapter, prop=prop, work_dir=work
    )

    assert sel.ok is True
    assert sel.chosen_label == sel.id_map["A"]
    assert sel.chosen_run_id == cands[sel.chosen_label].run_id
    assert sel.why == "reason"
    assert sel.usd == pytest.approx(0.5)

    record_path = work / "selection" / "agg2" / "selection.json"
    assert record_path.is_file()
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["chosen_run_dir"] == str(cands[sel.chosen_label].run_dir)


def test_run_selection_fallbacks(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    cands = _cands(adapter, "agg1", "agg2", "base1", "base2")

    # No ```choice block: falls back to the alphabetically first base label.
    sel = S.run_selection(
        "t1", 2, "mixed", cands, adapter=adapter,
        prop=FakeProposer(["no choice here"]), work_dir=tmp_path / "w1",
    )
    assert sel.fallback is True
    assert sel.chosen_label == "base1"
    assert sel.error

    # Id that is not in id_map: same fallback.
    sel = S.run_selection(
        "t1", 2, "mixed", cands, adapter=adapter,
        prop=FakeProposer(["```choice\nZ\n```"]), work_dir=tmp_path / "w2",
    )
    assert sel.fallback is True
    assert sel.chosen_label == "base1"
    assert "Z" in sel.error

    # ProposerError: fallback, and its cost is added to usd.
    sel = S.run_selection(
        "t1", 2, "mixed", cands, adapter=adapter,
        prop=FakeProposer([ProposerError("boom", cost_usd=0.25)]), work_dir=tmp_path / "w3",
    )
    assert sel.fallback is True
    assert sel.chosen_label == "base1"
    assert sel.usd == pytest.approx(0.25)
    assert "boom" in sel.error

    # finals pool with no base: the alphabetically smallest final, not insertion order.
    finals = _cands(adapter, "agg2", "agg10", "agg1")
    sel = S.run_selection(
        "t1", 2, "agg", finals, adapter=adapter,
        prop=FakeProposer(["no choice here"]), work_dir=tmp_path / "w4",
        pool_kind="finals",
    )
    assert sel.fallback is True
    assert sel.chosen_label == "agg1"


def test_run_selection_fallback_ok_false_and_not_judged(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    cands = _cands(adapter, "agg1", "base1")
    work = tmp_path / "work"
    sel = S.run_selection(
        "t1", 2, "mixed", cands, adapter=adapter,
        prop=FakeProposer([ProposerError("boom")]), work_dir=work,
    )
    # Pinned current behaviour (same as upstream): ok is only set True inside the try block,
    # so a successful fallback still reports ok=False and is skipped by judge_selections.
    assert sel.fallback is True
    assert sel.ok is False

    record = json.loads((work / "selection" / "mixed2" / "selection.json").read_text("utf-8"))
    assert record["ok"] is False

    scored = judge_selections(adapter, [record], parallel=1)
    assert len(scored) == 1
    assert scored[0].error == "selection did not complete successfully"


def test_run_selection_no_base_no_fallback(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    sel = S.run_selection(
        "t1", 2, "mixed", _cands(adapter, "agg1"), adapter=adapter,
        prop=FakeProposer(["no choice here"]), work_dir=tmp_path / "work",
    )
    assert sel.ok is False
    assert "no delivered base artifact" in sel.error


def test_run_selection_empty_pool(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    prop = FakeProposer([])
    sel = S.run_selection(
        "t1", 2, "agg", {"agg1": _rv(adapter, "agg1", delivered=False)},
        adapter=adapter, prop=prop, work_dir=tmp_path / "work",
    )
    assert sel.error == "no candidate produced an artifact"
    assert prop.calls == []


def test_run_selection_blocks_grader_verdicts(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    adapter.deliverable_text_map = {"r-agg1": "deterministic_eval_summary: leaked"}
    prop = FakeProposer(["```choice\nA\n```"])
    with pytest.raises(ValueError, match="grader verdict"):
        S.run_selection(
            "t1", 2, "agg", _cands(adapter, "agg1"), adapter=adapter,
            prop=prop, work_dir=tmp_path / "work",
        )
    assert prop.calls == []


@pytest.mark.parametrize(
    ("reply", "expect_a"),
    [
        ("```choice\n\n  A  \n\n```", True),
        ("```choice A```", True),
        ("```choice\na\n```", False),
        ("```choice\n../x\n```", False),
        ("```choice\nA\nB\n```", False),
    ],
)
def test_run_selection_choice_text_variants(tmp_path: Path, reply: str, expect_a: bool) -> None:
    adapter = _adapter(tmp_path)
    cands = _cands(adapter, "agg1", "agg2", "base1")
    sel = S.run_selection(
        "t1", 2, "mixed", cands, adapter=adapter,
        prop=FakeProposer([reply]), work_dir=tmp_path / "work",
    )
    if expect_a:
        assert sel.ok is True
        assert sel.chosen_label == sel.id_map["A"]
    else:
        assert sel.fallback is True
        assert sel.chosen_label == "base1"


def test_trivial_selection_single_final(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    work = tmp_path / "work"
    sel = S.trivial_selection(
        "t1", 1, "agg", _cands(adapter, "agg1"), adapter=adapter, work_dir=work
    )
    assert sel.trivial is True
    assert sel.ok is True
    assert sel.chosen_id == "A"

    record_path = work / "selection" / "agg1" / "selection.json"
    assert record_path.is_file()
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["chosen_run_dir"] == str(adapter.root / "runs" / "r-agg1")

    # Same position and same field names as run_selection's record.
    ref = S.run_selection(
        "t1", 1, "agg", _cands(adapter, "agg1"), adapter=adapter,
        prop=FakeProposer(["```choice\nA\n```"]), work_dir=tmp_path / "ref",
    )
    assert ref.ok is True
    ref_record = json.loads(
        (tmp_path / "ref" / "selection" / "agg1" / "selection.json").read_text("utf-8")
    )
    assert set(record) == set(ref_record)


def test_trivial_selection_bad_counts(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    with pytest.raises(ValueError):
        S.trivial_selection(
            "t1", 1, "agg", _cands(adapter, "agg1", "agg2"),
            adapter=adapter, work_dir=tmp_path / "work",
        )
    sel = S.trivial_selection("t1", 1, "agg", {}, adapter=adapter, work_dir=tmp_path / "work")
    assert sel.ok is False
    assert "no candidate" in sel.error


def test_reflect_adoption_parses_and_degrades(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    cands = _cands(adapter, "agg1", "agg2")
    work = tmp_path / "work"
    sel = S.run_selection(
        "t1", 2, "agg", cands, adapter=adapter,
        prop=FakeProposer(["```choice\nA\n```"]), work_dir=work,
    )
    assert sel.ok is True

    good = (
        "<experience>\ncue: c\nlesson: l\nevidence: e\nconfidence: high\n</experience>\n"
        "<edits>\nedit\n</edits>"
    )
    exp = S.reflect_adoption(
        "t1", sel, cands, adapter=adapter, prop=FakeProposer([good]), work_dir=work
    )
    assert all(exp[k] for k in ("cue", "lesson", "evidence"))
    assert has_experience(exp)

    surface = adapter.substrate.surface()
    lib = Library(root=tmp_path / "lib", domain="dom", surface=surface)
    tree = harness_tree.read_tree(surface, adapter.base_harness())
    assert lib.add("t1", tree, experience=exp) is not None

    # Degraded: a ProposerError, or a reply without <experience>, gives an unusable record.
    for answer in (ProposerError("down", cost_usd=0.1), "no experience block"):
        degraded = S.reflect_adoption(
            "t1", sel, cands, adapter=adapter,
            prop=FakeProposer([answer]), work_dir=tmp_path / f"w-{id(answer)}",
        )
        assert has_experience(degraded) is False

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

"""End-to-end tests for harness2/core/recursion.py run_sequential (WIN-TEST task 8).

Each step c1..ck is proposed from the harness the previous step produced. The proposer is a
fake `Proposer` that answers by stage label, so the run is deterministic. The benchmark adapter
is tests/fixtures/fake_adapter.FakeAdapter. No real CLI runs, and no shell is used.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from harness2.core import context
from harness2.core import recursion as R
from harness2.core.ledger import BudgetError
from harness2.core.proposer import ProposerError, Reply
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec, RunView
from tests.fixtures.fake_adapter import FakeAdapter, _surface

SKILL = "skills/doc_review/SKILL.md"
GOOD_SKILL = "---\nname: doc_review\ndescription: review docs\n---\n# Doc review\n"
BASE_TREE = {"AGENTS.md": "base\n"}
MARKER_NAME = "skills/deterministic_eval_summary/SKILL.md"
MARKER_BODY = "---\nname: deterministic_eval_summary\ndescription: x\n---\n# x\n"


class _PromptSubstrate:
    """The fake surface renamed to a real one, because prompts.propose only knows the codex and
    opencode surfaces. Everything else about the surface stays the fixture's."""

    name = "opencode"

    def surface(self):
        return replace(_surface(), name="opencode")


def _adapter(tmp_path: Path) -> FakeAdapter:
    ch = ChannelSpec(kind="opencode", model="test-model")
    spec = BenchSpec(
        name="test_bench",
        runs_root=tmp_path / "runs",
        install_mode="workspace_agents_md",
        prompts=BenchPrompts(work="drafting"),
        channels={"proposer": ch, "selector": ch},
    )
    return FakeAdapter(spec, tmp_path / "fake", substrate=_PromptSubstrate())


def _rv(adapter: FakeAdapter, label: str) -> RunView:
    run_dir = adapter.root / "runs" / f"r-{label}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return RunView(label=label, run_id=f"r-{label}", run_dir=run_dir, ok=True, delivered=True)


def _run_id(label: str) -> str:
    return f"run-{label}"


def _good_tree(stage: str) -> dict[str, str]:
    return {"AGENTS.md": "base\n", SKILL: GOOD_SKILL + f"\n<!-- {stage} -->\n"}


def _bad_marker_tree() -> dict[str, str]:
    """A grader marker in a file name (MARKER_NAME) and in file bodies."""
    return {
        "AGENTS.md": "base\n",
        MARKER_NAME: MARKER_BODY,
        SKILL: GOOD_SKILL + '\n"pass_rate": 0.9\n',
    }


class FakeProposer:
    """Answers by stage label. A value that is an exception is raised; a dict is written as
    the harness workspace; anything else gives a valid tree. Records each session's mission."""

    def __init__(self, answers=None, *, cached: bool = False, cost: float = 0.5) -> None:
        self.answers = dict(answers or {})
        self.cached = cached
        self.cost = cost
        self.calls: list[str] = []
        self.missions: dict[str, str] = {}

    def call(
        self, mission, root, label, *, system="", timeout=None, max_attempts=None, harvest=None
    ):
        stage = label.split(".")[0]
        self.calls.append(label)
        self.missions[label] = mission
        action = self.answers.get(stage)
        if isinstance(action, BaseException):
            raise action
        files = action if isinstance(action, dict) else _good_tree(stage)
        ws = root.parent / "replies" / label
        for rel, body in files.items():
            path = ws / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        return Reply(
            label=label,
            text="",
            ok=True,
            cost_usd=0.0 if self.cached else self.cost,
            attempts=0 if self.cached else 1,
            cached=self.cached,
            workspace=ws,
        )


def _run(tmp_path: Path, k: int, prop: FakeProposer, adapter=None, base_n=None, **kw):
    adapter = adapter if adapter is not None else _adapter(tmp_path)
    n = k if base_n is None else base_n
    base = [_rv(adapter, f"base{i}") for i in range(1, n + 1)]
    return R.run_sequential(
        "t1",
        k,
        base,
        adapter=adapter,
        prop=prop,
        work_dir=tmp_path / "work",
        run_id_of=_run_id,
        base_tree=dict(BASE_TREE),
        **kw,
    )


def _stage(res, label: str) -> R.Stage:
    return next(s for s in res.stages if s.label == label)


def _ctx(tmp_path: Path) -> Path:
    return tmp_path / "work" / "context"


def test_sequential_k1_budget_identity(tmp_path: Path) -> None:
    prop = FakeProposer()
    res = _run(tmp_path, 1, prop)
    assert res.finals == ["c1"]
    res.ledger.assert_identity()
    assert res.ledger.R == 4
    assert res.ledger.P == 3
    assert sorted(res.ledger.labels("session")) == sorted(["inv1", "dom1", "c1"])
    assert sorted(prop.calls) == sorted(["inv1.a1", "dom1.a1", "c1.a1"])


def test_sequential_k3_budget_identity(tmp_path: Path) -> None:
    res = _run(tmp_path, 3, FakeProposer())
    assert res.finals == ["c1", "c2", "c3"]
    res.ledger.assert_identity()
    assert res.ledger.R == 12
    assert res.ledger.P == 9
    rollout_labels = res.ledger.labels("rollout")
    assert len(rollout_labels) == len(set(rollout_labels))
    session_labels = res.ledger.labels("session")
    assert len(session_labels) == len(set(session_labels))


def test_sequential_each_step_sees_previous(tmp_path: Path) -> None:
    prop = FakeProposer()
    res = _run(tmp_path, 2, prop)
    res.ledger.assert_identity()
    ctx = _ctx(tmp_path)
    # c2's session sees c1: c1 is in its decision notes and its evidence pool.
    assert (ctx / "c2" / "decisions" / "c1.md").exists()
    assert (ctx / "c2" / "pool" / "c1" / "produced.md").exists()
    # c1's session was built before c2 existed, so it cannot see c2.
    assert not (ctx / "c1" / "pool" / "c2").exists()
    assert not (ctx / "c1" / "decisions" / "c2.md").exists()
    for path in (ctx / "c1").rglob("*"):
        if path.is_file():
            assert "c2" not in path.read_text(encoding="utf-8", errors="replace")
    # Each session was recorded with its own mission.
    assert "c2.a1" in prop.missions
    assert "c1.a1" in prop.missions


def test_sequential_stage_error_falls_back_to_previous(tmp_path: Path) -> None:
    prop = FakeProposer({"inv2": ProposerError("boom", cost_usd=0.25)})
    res = _run(tmp_path, 2, prop)
    c1_tree = res.trees["c1"]
    assert c1_tree != BASE_TREE  # precondition: step 1 changed the harness
    inv2 = _stage(res, "inv2")
    assert inv2.fell_back is True
    assert res.trees["inv2"] == c1_tree
    assert res.trees["inv2"] != BASE_TREE
    assert "inv2" in res.fell_back
    # Later steps still run as usual.
    assert "dom2" not in res.fell_back
    assert "c2" not in res.fell_back
    assert res.finals == ["c1", "c2"]
    res.ledger.assert_identity()


def test_sequential_rollout_failure_recorded(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    adapter.execute_errors = {"run-inv1": RuntimeError("rollout died")}
    res = _run(tmp_path, 2, FakeProposer(), adapter=adapter)
    inv1_rollout = res.rollouts["inv1"]
    assert inv1_rollout.ok is False
    assert "rollout died" in inv1_rollout.error
    assert res.rollouts["c2"].ok is True
    assert res.finals == ["c1", "c2"]
    assert not any(s.execution_failed for s in res.stages)
    assert res.ok is True
    res.ledger.assert_identity()


def test_sequential_bad_edit_stage_falls_back(tmp_path: Path) -> None:
    res = _run(tmp_path, 1, FakeProposer({"inv1": _bad_marker_tree()}))
    inv1 = _stage(res, "inv1")
    assert inv1.fell_back is True
    assert res.trees["inv1"] == BASE_TREE
    assert "deterministic_eval_summary" in inv1.error
    for label, tree in res.trees.items():
        assert not any(
            marker in rel for rel in tree for marker in context.GRADER_VERDICT_MARKERS
        ), label
        assert not any(
            marker in str(body) for body in tree.values() for marker in context.GRADER_VERDICT_MARKERS
        ), label
    res.ledger.assert_identity()


@pytest.mark.xfail(
    strict=True,
    reason="DEFECT: a grader marker in a failed stage's error text poisons later steps through "
    "the decisions evidence, so c1 and c2 fall back with could not build evidence",
)
def test_sequential_grader_marker_does_not_poison_followups(tmp_path: Path) -> None:
    res = _run(tmp_path, 2, FakeProposer({"inv1": _bad_marker_tree()}))
    c1 = _stage(res, "c1")
    assert c1.fell_back is False
    assert c1.error == ""
    assert "c1" in res.finals
    assert "c2" in res.finals


def test_sequential_k_zero_empty_base(tmp_path: Path) -> None:
    res = _run(tmp_path, 0, FakeProposer(), base_n=0)
    assert res.finals == []
    assert res.ok is False
    res.ledger.assert_identity()


def test_sequential_k_zero_nonempty_base_budget_error(tmp_path: Path) -> None:
    with pytest.raises(BudgetError, match=r"R=1 \(want 0\)"):
        _run(tmp_path, 0, FakeProposer(), base_n=1)

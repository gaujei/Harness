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

"""End-to-end tests for harness2/core/recursion.py run_parallel (WIN-TEST task 7).

The proposer is a fake `Proposer` that answers by stage label, so concurrent calls stay
deterministic. The benchmark adapter is tests/fixtures/fake_adapter.FakeAdapter. No real CLI
runs, and no shell is used.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from harness2.core import recursion as R
from harness2.core.proposer import ProposerError, Reply
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec, RunView
from tests.fixtures.fake_adapter import FakeAdapter, _surface

SKILL = "skills/doc_review/SKILL.md"
GOOD_SKILL = "---\nname: doc_review\ndescription: review docs\n---\n# Doc review\n"
BASE_TREE = {"AGENTS.md": "base\n"}
MARKER_NAME = "skills/deterministic_eval_summary/SKILL.md"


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


class FakeProposer:
    """Answers by stage label. A value that is an exception is raised; a dict is written as
    the harness workspace; anything else gives a valid tree."""

    def __init__(self, answers=None, *, cached: bool = False, cost: float = 0.5) -> None:
        self.answers = dict(answers or {})
        self.cached = cached
        self.cost = cost
        self.calls: list[str] = []

    def call(self, mission, root, label, *, system="", timeout=None, max_attempts=None, harvest=None):
        stage = label.split(".")[0]
        self.calls.append(label)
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


def _run(tmp_path: Path, k: int, prop: FakeProposer, adapter=None, **kw):
    adapter = adapter if adapter is not None else _adapter(tmp_path)
    base = [_rv(adapter, f"base{i}") for i in range(1, k + 1)]
    return R.run_parallel(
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


def test_parallel_k1_budget_identity(tmp_path: Path) -> None:
    res = _run(tmp_path, 1, FakeProposer())
    assert res.ok is True
    assert res.finals == ["agg1"]
    res.ledger.assert_identity()
    assert res.ledger.R == 4
    assert res.ledger.P == 3


def test_parallel_k2_budget_identity(tmp_path: Path) -> None:
    res = _run(tmp_path, 2, FakeProposer())
    assert res.finals == ["agg1", "agg2"]
    res.ledger.assert_identity()
    assert res.ledger.R == 8
    assert res.ledger.P == 6
    rollout_labels = res.ledger.labels("rollout")
    assert len(rollout_labels) == len(set(rollout_labels))
    session_labels = res.ledger.labels("session")
    assert len(session_labels) == len(set(session_labels))
    for final in res.finals:
        assert res.rollouts[final].label == final


def test_parallel_stage_error_falls_back(tmp_path: Path) -> None:
    prop = FakeProposer({"inv1": ProposerError("boom", cost_usd=0.25)})
    res = _run(tmp_path, 1, prop)
    inv1 = _stage(res, "inv1")
    assert inv1.fell_back is True
    assert res.trees["inv1"] == BASE_TREE
    assert "inv1" in res.fell_back
    assert res.finals == ["agg1"]
    res.ledger.assert_identity()


def test_parallel_rollout_failure_recorded(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    adapter.execute_errors = {"run-inv1": RuntimeError("rollout died")}
    res = _run(tmp_path, 1, FakeProposer(), adapter=adapter)
    assert res.rollouts["inv1"].ok is False
    assert "inv1" in res.ledger.labels("rollout")
    res.ledger.assert_identity()
    assert res.ledger.R == 4


def test_parallel_invalid_tree_rejected(tmp_path: Path) -> None:
    # A skill that runs a script the tree does not ship is rejected by validation. The table's
    # reserved-name example does not fail on its own; see the characteristic check in the report.
    bad = {
        "AGENTS.md": "base\n",
        SKILL: GOOD_SKILL + "\nRun `python scripts/check_totals.py` first.\n",
    }
    res = _run(tmp_path, 1, FakeProposer({"inv1": bad}))
    inv1 = _stage(res, "inv1")
    assert inv1.fell_back is True
    assert inv1.error != ""
    assert "scripts/check_totals.py" in inv1.error
    assert res.trees["inv1"] == BASE_TREE
    assert SKILL not in res.trees["inv1"]


def test_parallel_grader_marker_stage_falls_back(tmp_path: Path) -> None:
    bad = {
        "AGENTS.md": "base\n",
        MARKER_NAME: "---\nname: deterministic_eval_summary\ndescription: x\n---\n# x\n",
        SKILL: GOOD_SKILL + '\n"pass_rate": 0.9\n',
    }
    res = _run(tmp_path, 1, FakeProposer({"inv1": bad}))
    inv1 = _stage(res, "inv1")
    assert inv1.fell_back is True
    assert res.trees["inv1"] == BASE_TREE
    assert not any("deterministic_eval_summary" in rel for rel in res.trees["inv1"])
    assert not any("pass_rate" in body for body in res.trees["inv1"].values())


@pytest.mark.xfail(
    strict=True,
    reason="DEFECT: a grader marker in a failed stage's error text poisons later compositions "
    "through the decisions evidence, so agg1 falls back with could not build evidence",
)
def test_parallel_grader_marker_does_not_poison_followups(tmp_path: Path) -> None:
    bad = {
        "AGENTS.md": "base\n",
        MARKER_NAME: "---\nname: deterministic_eval_summary\ndescription: x\n---\n# x\n",
        SKILL: GOOD_SKILL + '\n"pass_rate": 0.9\n',
    }
    res = _run(tmp_path, 1, FakeProposer({"inv1": bad}))
    agg1 = _stage(res, "agg1")
    assert agg1.fell_back is False
    assert agg1.error == ""
    assert "agg1" in res.finals


def test_parallel_cached_sessions_counted(tmp_path: Path) -> None:
    prop = FakeProposer(cached=True, cost=0.0)
    first = _run(tmp_path, 1, prop)
    first.ledger.assert_identity()

    second = _run(tmp_path, 1, prop)
    for label in ("inv1", "dom1", "agg1"):
        stage = _stage(second, label)
        assert stage.cached is True
        assert stage.usd == 0
    second.ledger.assert_identity()
    assert second.ledger.R == 4
    assert second.ledger.P == 3


def test_parallel_width_independent_result(tmp_path: Path) -> None:
    narrow = _run(tmp_path / "a", 2, FakeProposer(), propose_workers=1, rollout_workers=1)
    wide = _run(tmp_path / "b", 2, FakeProposer())
    assert [s.label for s in narrow.stages] == [s.label for s in wide.stages]
    assert narrow.finals == wide.finals
    assert narrow.ledger.labels("rollout") == wide.ledger.labels("rollout")
    assert narrow.ledger.labels("session") == wide.ledger.labels("session")
    narrow.ledger.assert_identity()
    wide.ledger.assert_identity()


def test_parallel_k_zero_current_behavior(tmp_path: Path) -> None:
    # Current behaviour, not a defect: k=0 gives an empty worker pool, which raises ValueError.
    adapter = _adapter(tmp_path)
    with pytest.raises(ValueError):
        R.run_parallel(
            "t1",
            0,
            [],
            adapter=adapter,
            prop=FakeProposer(),
            work_dir=tmp_path / "work",
            run_id_of=_run_id,
            base_tree=dict(BASE_TREE),
        )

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

"""The core sweep driving JobBench: real runner and sandbox, fake solver, scripted proposer."""

import json
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.core.proposer import Proposer, Reply
from harness2.core.schedule import run_sweep
from harness2.core.spec import BenchmarkAdapter

TASK = "lawyers/task1"


class ScriptedProposer(Proposer):
    """Appends a line to the system prompt, picks the first candidate, records what it saw."""

    def call(self, mission, context_dir, label, **kwargs) -> Reply:
        context = Path(context_dir)
        self.seen = getattr(self, "seen", [])
        self.seen.append(
            (label, mission, [str(p.relative_to(context)) for p in context.rglob("*")])
        )
        workspace = None
        if label.startswith("select."):
            chosen = sorted((context / "candidates").glob("*.md"))[0].stem
            text = f"<why>It delivered.</why>\n```choice\n{chosen}\n```"
        elif label.startswith("experience."):
            text = "NO_ENTRY"
        else:
            workspace = context / "harness"
            prompt = workspace / "systemprompt.md"
            prompt.write_text(
                prompt.read_text(encoding="utf-8") + "\nCheck every total twice.\n",
                encoding="utf-8",
            )
            text = "<notes>Ask for a second check.</notes>"
        reply = Reply(label=label, text=text, ok=True, attempts=1, workspace=workspace)
        self._calls.append(reply)
        return reply


@pytest.fixture
def adapter(monkeypatch, make_fake_opencode, tmp_path):
    task = tmp_path / "dataset" / "lawyers" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "task_folder" / "TASK_INSTRUCTIONS.txt").write_text(
        "Write the report.", encoding="utf-8"
    )
    (task / "RUBRICS.json").write_text('["SECRET-CRITERION"]', encoding="utf-8")
    monkeypatch.setattr(config, "OPENCODE_BIN", make_fake_opencode("jb_ok"))
    return JobBenchAdapter(tmp_path / "dataset", runs_root=tmp_path / "runs", model="lmstudio/m")


def test_adapter_has_what_core_reads(adapter):
    assert adapter.spec.name == "jb"
    assert adapter.spec.runs_root in adapter.private_dirs()
    prompts = adapter.prompts_for(TASK)
    assert prompts.work == adapter.spec.prompts.work
    assert "PROFESSION LENS" in prompts.domain_guidance
    # `score` is the one part of the contract that is still missing.
    missing = [
        name
        for name in vars(BenchmarkAdapter)
        if not name.startswith("_") and not hasattr(adapter, name)
    ]
    assert missing == ["score"]


@pytest.mark.parametrize(
    "configured,served",
    [
        ("lmstudio/qwen3.8-27b", "qwen3.8-27b"),
        ("lmstudio/org/model@8bit", "org/model@8bit"),
        ("qwen3.8-27b", "qwen3.8-27b"),
    ],
)
def test_proposer_gets_the_id_lm_studio_serves(monkeypatch, tmp_path, configured, served):
    monkeypatch.setattr(config, "IMPROVER_MODEL", configured)
    spec = JobBenchAdapter(tmp_path, runs_root=tmp_path / "runs").spec
    for channel in spec.channels.values():
        assert channel.model == served
        assert Proposer(channel)._model_arg() == f"lmstudio/{served}"


@pytest.mark.parametrize("mode", ["agg", "seq"])
def test_core_sweep_runs_a_jobbench_task_to_a_selection(adapter, tmp_path, mode):
    prop = ScriptedProposer(adapter.spec.channels["proposer"])
    result = run_sweep(
        2,  # k=1 leaves one final, which core accepts without asking the selector
        adapter=adapter,
        prop=prop,
        runs_root=adapter.spec.runs_root,
        library_root=tmp_path / "library",
        modes=(mode,),
    )
    (domain,) = result["domains"]
    assert (domain.get("done"), domain.get("failed"), domain.get("error")) == (1, 0, None)
    (summary,) = adapter.spec.runs_root.rglob("summary.json")
    selection = json.loads(summary.read_text(encoding="utf-8"))["selections"][mode]
    assert adapter.delivered(Path(selection["chosen_run_dir"]))
    labels = [label for label, _, _ in prop.seen]
    assert any(label.startswith("select.") for label in labels)
    # The criteria never reach the proposer or the selector.
    for _, mission, files in prop.seen:
        assert "SECRET-CRITERION" not in mission
        assert not any("RUBRICS" in name for name in files)

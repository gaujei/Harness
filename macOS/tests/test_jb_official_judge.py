"""The official JobBench judge program, as upstream pins it, run through the adapter.

The language-model client is a stand-in that answers from a file, so that this checks only
what our side owes the judge: its command line and environment, and reading its report.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jb_judge
from harness2.benchmarks.jobbench import JobBenchAdapter

FIXTURES = Path(__file__).parent / "fixtures" / "job-bench-eval"
TASK = "analyst/task1"
RUBRICS = {
    "rubrics": [
        {"rubric": "Total", "weight": 3, "criterion": ["states the total", "total is right"]},
        {"rubric": "Style", "weight": 1, "criterion": ["is short"]},
    ]
}

# Answers like a judge model would, unless told to fail.
OPENAI = '''
import json, os
from types import SimpleNamespace as NS


class OpenAI:
    def __init__(self, base_url, api_key):
        assert api_key and base_url
        def create(model, messages, **options):
            if os.path.exists(os.environ["HOME_MARK"]):
                raise RuntimeError("model unavailable")
            verdict = {"criteria_results": [
                {"index": i, "criterion": "c", "passed": True, "reasoning": "r", "evidence": "e"}
                for i in range(5)], "rubric_passed": True, "overall_reasoning": "fine"}
            return NS(choices=[NS(message=NS(content=json.dumps(verdict)), finish_reason="stop")])
        self.chat = NS(completions=NS(create=create))
'''


@pytest.fixture(scope="module")
def judge_python(tmp_path_factory):
    if shutil.which("patch") is None:
        pytest.skip("needs patch(1)")
    root = tmp_path_factory.mktemp("judge")
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(root / "venv")], check=True)
    site = next((root / "venv" / "lib").glob("python*/site-packages"))
    for name in ("pandas", "openpyxl", "mammoth", "pdfplumber", "pptx"):
        (site / f"{name}.py").write_text("", encoding="utf-8")
    info = site / "mammoth-1.11.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: mammoth\nVersion: 1.11.0\n")
    (site / "openai.py").write_text(OPENAI.replace('os.environ["HOME_MARK"]', repr(str(root / "down"))))
    program = root / "repo" / "eval" / "judge.py"
    program.parent.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "judge.py.txt", program)
    subprocess.run(
        ["patch", "-p1", "-s", "-i", str(FIXTURES / "job-bench-eval-judge.diff")],
        cwd=root / "repo", check=True,
    )
    return root


@pytest.fixture
def setup(judge_python, tmp_path, monkeypatch):
    jb_judge._environment_ok.clear()
    (judge_python / "down").unlink(missing_ok=True)
    monkeypatch.setattr(config, "jb_repo", lambda: judge_python / "repo")
    monkeypatch.setattr(config, "jb_judge_python", lambda: judge_python / "venv" / "bin" / "python")
    monkeypatch.setattr(config, "JUDGE_MODEL", "lmstudio/grader")
    monkeypatch.setattr(config, "JUDGE_API_KEY", "")
    task = tmp_path / "dataset" / "analyst" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "RUBRICS.json").write_text(json.dumps(RUBRICS), encoding="utf-8")
    adapter = JobBenchAdapter(tmp_path / "dataset", runs_root=tmp_path / "runs", model="lmstudio/m")
    run = tmp_path / "runs" / "r1"
    (run / "work" / "deliverable").mkdir(parents=True)
    (run / "work" / "deliverable" / "answer.txt").write_text("TOTAL=7", encoding="utf-8")
    (run / "work" / "deliverable" / "data.db").write_bytes(b"not a database")
    (run / "result.json").write_text('{"status": "success"}', encoding="utf-8")
    return adapter, run, judge_python


def test_official_judge_scores_through_the_adapter(setup):
    adapter, run, _ = setup
    got = adapter.score(run, TASK)
    assert (got["n_passed"], got["n_criteria"], got["all_pass"]) == (4.0, 4.0, True)
    assert got["metric"] == "weighted" and got["judge_model"] == "grader"


def test_official_judge_failing_to_reach_its_model_is_no_score_then_scores(setup):
    adapter, run, root = setup
    (root / "down").touch()
    assert adapter.score(run, TASK) is None
    quarantined = list((run.parent / ".judge" / "r1").glob("*.judge_failed"))
    assert len(quarantined) == 1
    (root / "down").unlink()
    assert adapter.score(run, TASK)["n_passed"] == 4.0

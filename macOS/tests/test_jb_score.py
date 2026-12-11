"""JobBench rubric scoring, with a stand-in for the official judge program."""

import json
import sys
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jobbench
from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.core.judge import judge_one

TASK = "analyst/task1"
RUBRICS = {
    "rubrics": [
        {"rubric": "Total", "weight": 3, "criterion": ["states the total", "total is right"]},
        {"rubric": "Style", "weight": 1, "criterion": ["is short"]},
    ]
}

# Records how it was called, then writes the report the test asked for in `mode.txt`.
FAKE_JUDGE = r'''
import argparse, json, os, sys
from pathlib import Path
parser = argparse.ArgumentParser()
for name in ("output-dir", "rubrics-file", "details-file", "judge-model", "api-base",
             "max-workers", "max-retries", "timeout-per-rubric", "evaluated-model"):
    parser.add_argument("--" + name)
args = parser.parse_args()
here = Path(__file__).parent
output = Path(args.output_dir)
files = {p.relative_to(output).as_posix(): p.read_text(errors="replace")[:200]
         for p in sorted(output.rglob("*")) if p.is_file()}
with open(here / "calls.jsonl", "a") as log:
    log.write(json.dumps({"files": files, "env": dict(os.environ),
                          "model": args.judge_model, "api_base": args.api_base}) + "\n")
mode = (here / "mode.txt").read_text() if (here / "mode.txt").exists() else "ok"
passed = {"result": {"criteria_count": 2, "criteria_passed": 2, "overall_reasoning": "fine"}}
missed = {"result": {"criteria_count": 1, "criteria_passed": 0, "overall_reasoning": "long"}}
report = {"judge_model": args.judge_model, "total_score": 3, "max_score": 4,
          "total_count": 2, "rubrics": [passed, missed]}
if mode == "error":
    report = {"error": "No judge API key provided"}
elif mode == "worker-failed":
    missed["result"]["overall_reasoning"] = "Judge raised an exception: connection refused"
elif mode == "partial":
    report["rubrics"] = [passed]
elif mode == "crash":
    sys.exit(3)
Path(args.details_file).write_text(json.dumps(report))
'''


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo = tmp_path / "job-bench-eval"
    (repo / "eval").mkdir(parents=True)
    (repo / "eval" / "judge.py").write_text(FAKE_JUDGE, encoding="utf-8")
    monkeypatch.setattr(config, "jb_repo", lambda: repo)
    monkeypatch.setattr(config, "jb_judge_python", lambda: Path(sys.executable))
    monkeypatch.setattr(config, "JUDGE_MODEL", "lmstudio/grader")
    monkeypatch.setattr(config, "JUDGE_BASE_URL", "http://127.0.0.1:1234/v1")
    monkeypatch.setattr(config, "JUDGE_API_KEY", "")
    return repo / "eval"


@pytest.fixture
def adapter(tmp_path):
    task = tmp_path / "dataset" / "analyst" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "RUBRICS.json").write_text(json.dumps(RUBRICS), encoding="utf-8")
    return JobBenchAdapter(tmp_path / "dataset", runs_root=tmp_path / "runs", model="lmstudio/m")


@pytest.fixture
def run_dir(tmp_path):
    run = tmp_path / "runs" / "r1"
    (run / "work" / "deliverable" / "sub").mkdir(parents=True)
    (run / "work" / "deliverable" / "answer.txt").write_text("TOTAL=7", encoding="utf-8")
    (run / "work" / "deliverable" / "sub" / "note.md").write_text("note", encoding="utf-8")
    return run


def calls(repo):
    path = repo / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_weighted_score(repo, adapter, run_dir):
    got = adapter.score(run_dir, TASK)
    assert (got["n_passed"], got["n_criteria"], got["all_pass"]) == (3.0, 4.0, False)
    assert (got["criteria_passed"], got["criteria_count"], got["metric"]) == (2, 3, "weighted")


def test_core_judge_reads_the_score(repo, adapter, run_dir):
    scored = judge_one(adapter, TASK, "parallel", 2, "A", "r1", run_dir)
    assert (scored.graded, scored.frac, scored.error) == (True, 0.75, "")


def test_judge_gets_only_the_deliverables(repo, adapter, run_dir, tmp_path):
    (run_dir / "stream.jsonl").write_text("{}", encoding="utf-8")
    (run_dir / "work" / "AGENTS.md").write_text("harness", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET", encoding="utf-8")
    (run_dir / "work" / "deliverable" / "link.txt").symlink_to(secret)
    (run_dir / "work" / "deliverable" / "linkdir").symlink_to(tmp_path)
    adapter.score(run_dir, TASK)
    (call,) = calls(repo)
    assert call["files"] == {"answer.txt": "TOTAL=7", "sub/note.md": "note"}
    assert call["model"] == "grader"
    assert call["api_base"] == "http://127.0.0.1:1234/v1"


def test_judge_does_not_inherit_the_hosts_secrets(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-host")
    monkeypatch.setenv("SOMETHING_PRIVATE", "x")
    adapter.score(run_dir, TASK)
    env = calls(repo)[0]["env"]
    assert env["JUDGE_API_KEY"] == "local"
    assert "OPENAI_API_KEY" not in env and "SOMETHING_PRIVATE" not in env


def test_oversized_file_is_noted_not_copied(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setattr(jobbench, "OFFICE_MAX_BYTES", 10)
    (run_dir / "work" / "deliverable" / "big.xlsx").write_bytes(b"x" * 11)
    adapter.score(run_dir, TASK)
    files = calls(repo)[0]["files"]
    assert "big.xlsx" not in files and "not shown" in files["big.xlsx.too-large.txt"]


def test_report_is_reused_until_something_changes(repo, adapter, run_dir, monkeypatch):
    first = adapter.score(run_dir, TASK)
    assert adapter.score(run_dir, TASK) == first
    assert len(calls(repo)) == 1
    (run_dir / "work" / "deliverable" / "answer.txt").write_text("TOTAL=8", encoding="utf-8")
    adapter.score(run_dir, TASK)
    assert len(calls(repo)) == 2
    monkeypatch.setattr(config, "JUDGE_MODEL", "other-grader")
    adapter.score(run_dir, TASK)
    assert len(calls(repo)) == 3


def test_cached_report_needs_no_judge(repo, adapter, run_dir, monkeypatch):
    first = adapter.score(run_dir, TASK)
    monkeypatch.setattr(config, "jb_judge_python", lambda: Path("/nonexistent"))
    assert adapter.score(run_dir, TASK) == first


@pytest.mark.parametrize("mode", ["error", "worker-failed", "partial", "crash"])
def test_judge_failure_is_not_a_zero(repo, adapter, run_dir, mode):
    (repo / "mode.txt").write_text(mode)
    assert adapter.score(run_dir, TASK) is None
    # And it does not stick: the next attempt judges again.
    (repo / "mode.txt").write_text("ok")
    assert adapter.score(run_dir, TASK)["n_passed"] == 3.0
    assert len(calls(repo)) == 2


def test_nothing_delivered_is_a_zero_without_asking_the_judge(repo, adapter, tmp_path):
    empty = tmp_path / "runs" / "r2"
    (empty / "work" / "deliverable").mkdir(parents=True)
    got = adapter.score(empty, TASK)
    assert (got["n_passed"], got["n_criteria"], got["no_output"]) == (0.0, 4.0, True)
    assert got["criteria_count"] == 3
    assert calls(repo) == []


@pytest.mark.parametrize(
    "setting,value",
    [
        ("JUDGE_MODEL", ""),
        ("JUDGE_BASE_URL", "https://judge.example.com/v1"),  # elsewhere, and no key given
        ("jb_judge_python", lambda: Path("/nonexistent")),
        ("jb_repo", lambda: Path("/nonexistent")),
    ],
)
def test_without_a_usable_judge_there_is_no_score(
    repo, adapter, run_dir, monkeypatch, setting, value
):
    monkeypatch.setattr(config, setting, value)
    assert adapter.score(run_dir, TASK) is None
    assert calls(repo) == []


def test_remote_judge_with_a_key(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setattr(config, "JUDGE_BASE_URL", "https://judge.example.com/v1")
    monkeypatch.setattr(config, "JUDGE_API_KEY", "given-for-the-judge")
    assert adapter.score(run_dir, TASK) is not None
    assert calls(repo)[0]["env"]["JUDGE_API_KEY"] == "given-for-the-judge"

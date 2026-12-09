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

"""Task pack loading and deterministic judging (harness2/task_pack.py)."""

import json

import pytest

from harness2 import task_pack
from harness2.task_pack import PackError, load_pack, run_check

PASS_JUDGE = (
    "import sys, pathlib\n"
    "text = (pathlib.Path(sys.argv[1]) / 'answer.txt').read_text()\n"
    "ok = 'Total: 1.00' in text\n"
    "print('noise line')\n"
    "import json\n"
    "print(json.dumps({'n_passed': int(ok), 'n_criteria': 1, 'all_pass': ok}))\n"
)


def _make_pack(root, *, tasks=None, judge=PASS_JUDGE, manifest=None):
    (root / "base").mkdir(parents=True)
    task_list = tasks if tasks is not None else [
        {"id": "t1", "domain": "accounting", "prompt": "Sum the ledger."}
    ]
    for t in task_list:
        (root / "tasks" / t["id"]).mkdir(parents=True, exist_ok=True)
        (root / "check").mkdir(exist_ok=True)
        (root / "check" / f"{t['id']}.py").write_text(judge, encoding="utf-8")
    data = manifest if manifest is not None else {
        "schema": "task-pack/1", "name": "example", "tasks": task_list,
    }
    (root / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
    return root


def test_load_valid_pack(tmp_path):
    pack = load_pack(_make_pack(tmp_path / "pack"))
    assert pack.name == "example"
    assert [t.id for t in pack.tasks] == ["t1"]
    assert pack.task("t1").domain == "accounting"
    assert pack.inputs_dir("t1") == pack.root / "tasks" / "t1"


def test_missing_manifest_is_rejected(tmp_path):
    with pytest.raises(PackError, match="no manifest.json"):
        load_pack(tmp_path)


def test_wrong_schema_is_rejected(tmp_path):
    root = _make_pack(tmp_path / "p", manifest={"schema": "task-pack/2", "name": "x", "tasks": []})
    with pytest.raises(PackError, match="schema"):
        load_pack(root)


@pytest.mark.parametrize("bad_id", ["../escape", "a b", "", "-lead"])
def test_unsafe_task_id_is_rejected(tmp_path, bad_id):
    task = {"id": bad_id, "domain": "d", "prompt": "p"}
    manifest = {"schema": "task-pack/1", "name": "x", "tasks": [task]}
    root = tmp_path / "p"
    (root / "base").mkdir(parents=True)
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(PackError, match="must match|must be"):
        load_pack(root)


def test_duplicate_task_id_is_rejected(tmp_path):
    t = {"id": "t1", "domain": "d", "prompt": "p"}
    with pytest.raises(PackError, match="duplicate"):
        load_pack(_make_pack(tmp_path / "p", tasks=[t, dict(t)]))


def test_missing_judge_is_rejected(tmp_path):
    root = _make_pack(tmp_path / "p")
    (root / "check" / "t1.py").unlink()
    with pytest.raises(PackError, match="missing judge"):
        load_pack(root)


def test_missing_base_is_rejected(tmp_path):
    root = _make_pack(tmp_path / "p")
    (root / "base").rmdir()
    with pytest.raises(PackError, match="base/"):
        load_pack(root)


def test_run_check_scores_passing_deliverable(tmp_path):
    pack = load_pack(_make_pack(tmp_path / "pack"))
    deliverable = tmp_path / "out"
    deliverable.mkdir()
    (deliverable / "answer.txt").write_text("Total: 1.00\n", encoding="utf-8")
    result = run_check(pack, "t1", deliverable)
    assert result == {"n_passed": 1, "n_criteria": 1, "all_pass": True, "metric": "criteria"}


def test_run_check_scores_failing_deliverable(tmp_path):
    pack = load_pack(_make_pack(tmp_path / "pack"))
    deliverable = tmp_path / "out"
    deliverable.mkdir()
    (deliverable / "answer.txt").write_text("Total: 9.99\n", encoding="utf-8")
    assert run_check(pack, "t1", deliverable)["all_pass"] is False


def test_no_deliverable_returns_none(tmp_path):
    pack = load_pack(_make_pack(tmp_path / "pack"))
    assert run_check(pack, "t1", tmp_path / "absent") is None


@pytest.mark.parametrize(
    "judge_body, message",
    [
        ("print('not json')\n", "not JSON"),
        ("print('{\"n_passed\": 2, \"n_criteria\": 1}')\n", "out of range"),
        ("print('{\"n_passed\": 1, \"n_criteria\": 1, \"all_pass\": false}')\n", "disagrees"),
        ("import sys\nsys.exit(3)\n", "exited 3"),
        ("pass\n", "printed nothing"),
    ],
)
def test_bad_judge_output_raises(tmp_path, judge_body, message):
    pack = load_pack(_make_pack(tmp_path / "pack", judge=judge_body))
    deliverable = tmp_path / "out"
    deliverable.mkdir()
    with pytest.raises(PackError, match=message):
        run_check(pack, "t1", deliverable)


def test_judge_runs_with_scrubbed_env(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-for-test")
    judge = (
        "import os, json\n"
        "present = 'ANTHROPIC_API_KEY' in os.environ\n"
        "print(json.dumps({'n_passed': int(not present), 'n_criteria': 1}))\n"
    )
    pack = load_pack(_make_pack(tmp_path / "pack", judge=judge))
    deliverable = tmp_path / "out"
    deliverable.mkdir()
    assert run_check(pack, "t1", deliverable)["n_passed"] == 1


def test_timeout_constant_is_positive():
    assert task_pack.CHECK_TIMEOUT_S > 0

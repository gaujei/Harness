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

"""`harness2 pack validate`: structure check only, no judge runs."""

import json

from harness2.cli import main as harness2_main
from harness2.cli import pack as pack_cli


def _pack(root, tasks=None):
    (root / "base").mkdir(parents=True)
    tasks = tasks or [{"id": "t1", "domain": "accounting", "prompt": "p"}]
    for t in tasks:
        (root / "tasks" / t["id"]).mkdir(parents=True, exist_ok=True)
        (root / "check").mkdir(exist_ok=True)
        (root / "check" / f"{t['id']}.py").write_text("print('{}')\n", encoding="utf-8")
    manifest = {"schema": "task-pack/1", "name": "example", "tasks": tasks}
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return root


def test_valid_pack_exits_zero(tmp_path, capsys):
    assert pack_cli.main(["validate", str(_pack(tmp_path / "p"))]) == 0
    out = capsys.readouterr().out
    assert "[ok] pack 'example': 1 task(s) in 1 domain(s) (accounting)" in out


def test_invalid_pack_exits_two(tmp_path, capsys):
    assert pack_cli.main(["validate", str(tmp_path / "missing")]) == 2
    assert "invalid pack" in capsys.readouterr().err


def test_validate_writes_nothing(tmp_path):
    root = _pack(tmp_path / "p")
    before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
    pack_cli.main(["validate", str(root)])
    assert sorted(str(p.relative_to(root)) for p in root.rglob("*")) == before


def test_reachable_through_top_level_cli(tmp_path, capsys):
    assert harness2_main(["pack", "validate", str(_pack(tmp_path / "p"))]) == 0

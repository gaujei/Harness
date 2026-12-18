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

"""TEST-A: core.runmark — completion markers and the fingerprints that gate reuse."""

import json

import pytest

from harness2.core import runmark


def _harness(root, body="x = 1\n"):
    root.mkdir(parents=True, exist_ok=True)
    (root / "systemprompt.md").write_text(body, encoding="utf-8")
    return root


def test_fingerprint_none_is_base_and_missing_is_absent(tmp_path):
    assert runmark.fingerprint(None) == "base"
    assert runmark.fingerprint(tmp_path / "nope") == "absent"


def test_fingerprint_changes_with_content_and_ignores_byproducts(tmp_path):
    h = _harness(tmp_path / "h")
    before = runmark.fingerprint(h)
    (h / "__pycache__").mkdir()
    (h / "__pycache__" / "a.pyc").write_bytes(b"junk")
    (h / ".DS_Store").write_bytes(b"junk")
    (h / runmark.MARK).write_text("{}")
    assert runmark.fingerprint(h) == before
    (h / "systemprompt.md").write_text("changed\n")
    assert runmark.fingerprint(h) != before


def test_inputs_fingerprint_covers_prompt_and_files(tmp_path):
    files = tmp_path / "files"
    files.mkdir()
    (files / "ledger.csv").write_text("amount\n1\n")
    base = runmark.inputs_fingerprint("sum it", files)
    assert runmark.inputs_fingerprint("sum it", files) == base
    assert runmark.inputs_fingerprint("sum it twice", files) != base
    (files / "ledger.csv").write_text("amount\n2\n")
    assert runmark.inputs_fingerprint("sum it", files) != base
    # Adapters that expose neither still get a stable digest.
    assert runmark.inputs_fingerprint("", None) == runmark.inputs_fingerprint("", None)


def test_mark_then_reuse(tmp_path):
    h = _harness(tmp_path / "h")
    where = tmp_path / "run"
    runmark.mark_complete(where, run_id="r1", harness_dir=h, inputs="in1")
    payload = json.loads((where / runmark.MARK).read_text())
    assert payload["run_id"] == "r1"
    assert payload["version"] == runmark.VERSION
    assert payload["inputs"] == "in1"
    assert runmark.is_complete(where, harness_dir=h, inputs="in1")
    assert runmark.why_not(where, harness_dir=h, inputs="in1") == "reusable"


def test_harness_change_invalidates(tmp_path):
    h = _harness(tmp_path / "h")
    where = tmp_path / "run"
    runmark.mark_complete(where, run_id="r1", harness_dir=h)
    (h / "systemprompt.md").write_text("different\n")
    assert not runmark.is_complete(where, harness_dir=h)
    assert "harness fingerprint" in runmark.why_not(where, harness_dir=h)
    # Turning the harness comparison off keeps the marker reusable.
    assert runmark.is_complete(where, harness_dir=h, match_harness=False)


def test_input_change_invalidates(tmp_path):
    where = tmp_path / "run"
    runmark.mark_complete(where, run_id="r1", inputs="old")
    assert not runmark.is_complete(where, inputs="new")
    assert "task inputs" in runmark.why_not(where, inputs="new")


def test_legacy_marker_without_inputs_stays_reusable(tmp_path):
    where = tmp_path / "run"
    runmark.mark_complete(where, run_id="r1")  # no inputs recorded
    assert "inputs" not in json.loads((where / runmark.MARK).read_text())
    assert runmark.is_complete(where, inputs="anything")


def test_missing_or_bad_marker(tmp_path):
    where = tmp_path / "run"
    assert runmark.read_mark(where) is None
    assert not runmark.is_complete(where)
    assert "never finished" in runmark.why_not(where)
    where.mkdir()
    (where / runmark.MARK).write_text(json.dumps({"version": 0, "run_id": "old"}))
    assert not runmark.is_complete(where)
    assert "marker version 0" in runmark.why_not(where)


def test_extra_fields_are_recorded(tmp_path):
    where = tmp_path / "run"
    runmark.mark_complete(where, run_id="r1", extra={"usd": 0.25})
    assert runmark.read_mark(where)["usd"] == 0.25


# Ported from the Windows port's D-3 fix: a marker that is valid JSON but not an object
# (a list, string or number) means "not complete"; it must not raise.
@pytest.mark.parametrize("content", ["[1]", '"x"', "123", "[]", "null"])
def test_non_object_marker_is_not_complete(tmp_path, content):
    where = tmp_path / "run"
    where.mkdir()
    (where / runmark.MARK).write_text(content, encoding="utf-8")
    assert runmark.read_mark(where) is None
    assert runmark.is_complete(where) is False
    assert isinstance(runmark.why_not(where), str)

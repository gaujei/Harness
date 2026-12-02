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

"""Tests for core/ledger.py (budget identity) and core/runmark.py (completion marker, fingerprints).

Only temporary directories (tmp_path) are used. Nothing calls claude/opencode/bun.
"""

import json

import pytest

from harness2.core.ledger import BudgetError, Ledger, expected_rollouts, expected_sessions
from harness2.core.runmark import (
    MARK,
    VERSION,
    fingerprint,
    inputs_fingerprint,
    is_complete,
    mark_complete,
    read_mark,
    why_not,
)


def _full_ledger(k: int = 2) -> Ledger:
    """A ledger that exactly meets R=4k and P=3k with unique labels."""
    led = Ledger(mode="agg", task_id="t1", k=k)
    for i in range(expected_rollouts(k)):
        led.rollout(f"r{i}")
    for i in range(expected_sessions(k)):
        led.session(f"s{i}")
    return led


# ---------------------------------------------------------------- ledger


def test_ledger_identity_holds():
    led = _full_ledger(2)
    led.assert_identity()  # must not raise
    assert led.R == 8
    assert led.P == 6
    assert expected_rollouts(3) == 12
    assert expected_sessions(3) == 9


def test_ledger_identity_short_rollouts():
    led = Ledger(mode="agg", task_id="t1", k=2)
    for i in range(7):
        led.rollout(f"r{i}")
    for i in range(6):
        led.session(f"s{i}")
    with pytest.raises(BudgetError, match=r"R=7 \(want 8\)"):
        led.assert_identity()


def test_ledger_identity_duplicate_label():
    led = Ledger(mode="agg", task_id="t1", k=2)
    labels = ["r0", "r0", "r2", "r3", "r4", "r5", "r6", "r7"]  # 8 rollouts, "r0" twice
    for label in labels:
        led.rollout(label)
    for i in range(6):
        led.session(f"s{i}")
    assert led.R == 8  # the count alone would pass; the duplicate must still fail it
    with pytest.raises(BudgetError, match="DUPLICATE labels"):
        led.assert_identity()


def test_ledger_usd_split_rounding():
    led = Ledger(mode="agg", task_id="t1", k=0)
    led.rollout("r0", 0.1)
    led.rollout("r1", 0.2)
    led.session("s0", 0.05)
    assert led.usd == 0.35
    assert led.rollout_usd == 0.3
    assert led.session_usd == 0.05


def test_ledger_to_dict_fields():
    led = Ledger(mode="agg", task_id="t1", k=2)
    led.rollout("r0")
    led.rollout("r1")
    led.session("s1", attempts=1)
    led.session("s2", attempts=3, cached=True)
    d = led.to_dict()
    assert d["session_attempts"] == 4
    assert d["expected_R"] == 4 * 2
    assert d["expected_P"] == 3 * 2
    assert d["R"] == 2
    assert d["P"] == 2
    assert d["rollouts"] == ["r0", "r1"]
    assert d["sessions"] == ["s1", "s2"]


def test_ledger_k_zero_empty():
    led = Ledger(mode="agg", task_id="t0", k=0)
    led.assert_identity()  # empty ledger at k=0 satisfies R=0, P=0


# ---------------------------------------------------------------- runmark: fingerprints


def test_fingerprint_base_absent_stable(tmp_path):
    assert fingerprint(None) == "base"
    assert fingerprint(tmp_path / "no_such_dir") == "absent"

    a = tmp_path / "a"
    b = tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        (d / "AGENTS.md").write_text("same content\n", encoding="utf-8")
        (d / "sub").mkdir()
        (d / "sub" / "x.txt").write_text("x", encoding="utf-8")
    fa, fb = fingerprint(a), fingerprint(b)
    assert fa == fb
    assert len(fa) == 16


def test_fingerprint_ignores_byproducts_detects_change(tmp_path):
    root = tmp_path / "harness"
    root.mkdir()
    (root / "AGENTS.md").write_text("v1\n", encoding="utf-8")
    base = fingerprint(root)

    # byproducts must not change identity
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "x.cpython-312.pyc").write_bytes(b"\x00\x01")
    (root / "stray.pyc").write_bytes(b"\x00")
    (root / ".DS_Store").write_bytes(b"junk")
    (root / MARK).write_text("{}", encoding="utf-8")
    assert fingerprint(root) == base

    # changing content changes identity
    (root / "AGENTS.md").write_text("v2\n", encoding="utf-8")
    changed_content = fingerprint(root)
    assert changed_content != base

    # renaming a real file changes identity too
    (root / "AGENTS.md").write_text("v1\n", encoding="utf-8")  # back to original content
    (root / "AGENTS.md").rename(root / "AGENTS2.md")
    assert fingerprint(root) != base


# ---------------------------------------------------------------- runmark: markers


def test_mark_roundtrip_atomic(tmp_path):
    harness = tmp_path / "harness"
    harness.mkdir()
    (harness / "a.txt").write_text("a", encoding="utf-8")
    where = tmp_path / "run"

    final = mark_complete(where, run_id="run-1", harness_dir=harness, extra={"note": "x"})
    assert final == where / MARK

    m = read_mark(where)
    assert m["version"] == VERSION == 1
    assert m["run_id"] == "run-1"
    assert m["harness"] == fingerprint(harness)
    assert m["note"] == "x"
    assert "at" in m

    # no temporary file left behind
    assert list(where.glob("*.tmp")) == []
    assert sorted(p.name for p in where.iterdir()) == [MARK]


def test_is_complete_harness_match(tmp_path):
    harness = tmp_path / "harness"
    harness.mkdir()
    (harness / "a.txt").write_text("v1", encoding="utf-8")
    where = tmp_path / "run"
    mark_complete(where, run_id="run-1", harness_dir=harness)

    assert is_complete(where, harness_dir=harness) is True

    (harness / "a.txt").write_text("v2", encoding="utf-8")  # harness changed
    assert is_complete(where, harness_dir=harness) is False
    assert is_complete(where, harness_dir=harness, match_harness=False) is True


def test_is_complete_inputs_rules(tmp_path):
    where = tmp_path / "run"
    mark_complete(where, run_id="run-1", inputs="AAAA")

    assert is_complete(where, inputs="AAAA") is True
    assert is_complete(where, inputs="BBBB") is False
    assert is_complete(where, inputs=None) is True

    # a legacy marker (written before input identity existed) stays reusable
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    (legacy / MARK).write_text(
        json.dumps({"version": VERSION, "run_id": "old", "harness": "base"}), encoding="utf-8"
    )
    assert is_complete(legacy, inputs="anything") is True


def test_is_complete_missing_corrupt_version(tmp_path):
    # 1) no marker at all
    missing = tmp_path / "missing"
    missing.mkdir()
    assert read_mark(missing) is None
    assert is_complete(missing) is False
    assert ".adapt_complete" in why_not(missing)

    # 2) marker is not valid JSON
    corrupt = tmp_path / "corrupt"
    corrupt.mkdir()
    (corrupt / MARK).write_text("{not json", encoding="utf-8")
    assert read_mark(corrupt) is None
    assert is_complete(corrupt) is False
    assert ".adapt_complete" in why_not(corrupt)

    # 3) marker version is not 1
    wrong = tmp_path / "wrong_version"
    wrong.mkdir()
    (wrong / MARK).write_text(
        json.dumps({"version": 2, "run_id": "r", "harness": "base"}), encoding="utf-8"
    )
    assert is_complete(wrong) is False
    assert "marker version" in why_not(wrong)

    # 4) a matching marker says reusable
    ok = tmp_path / "ok"
    mark_complete(ok, run_id="r")  # harness_dir None -> "base"
    assert is_complete(ok) is True
    assert "reusable" in why_not(ok)


@pytest.mark.xfail(
    strict=True,
    reason="DEFECT: is_complete/why_not raise AttributeError when marker JSON is not an object",
)
@pytest.mark.parametrize("content", ["[1]", '"x"', "123"])
def test_is_complete_non_dict_marker(tmp_path, content):
    # Expected behaviour: a non-object marker is treated as "not complete", no exception.
    d = tmp_path / "run"
    d.mkdir()
    (d / MARK).write_text(content, encoding="utf-8")
    assert is_complete(d) is False
    assert isinstance(why_not(d), str)


def test_is_complete_empty_array_marker(tmp_path):
    d = tmp_path / "run"
    d.mkdir()
    (d / MARK).write_text("[]", encoding="utf-8")
    assert is_complete(d) is False


# ---------------------------------------------------------------- runmark: inputs


def test_inputs_fingerprint_sensitivity(tmp_path):
    files = tmp_path / "files"
    files.mkdir()
    (files / "data.txt").write_text("alpha", encoding="utf-8")

    base = inputs_fingerprint("solve the task", files)
    assert inputs_fingerprint("solve the task", files) == base  # same prompt, same files
    assert inputs_fingerprint("solve a different task", files) != base  # prompt changed
    (files / "data.txt").write_text("beta", encoding="utf-8")
    assert inputs_fingerprint("solve the task", files) != base  # file content changed

    # no files directory: stable, no exception
    none1 = inputs_fingerprint("solve the task", None)
    none2 = inputs_fingerprint("solve the task", None)
    assert none1 == none2
    assert none1 != base

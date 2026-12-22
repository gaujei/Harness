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

"""TEST-A: core.library — per-domain experience store: add, index, retain, forget."""

import pytest

from harness2.core.library import Library, domain_dir, has_experience, root_for, slug
from harness2.substrate.opencode import OPENCODE_SURFACE

EXPERIENCE = {
    "cue": "When a ledger includes credits and debits",
    "lesson": "Include both signs when summing.",
    "evidence": "The probe total matched the source ledger.",
    "confidence": "high",
    "edits": "dropped the positive-only filter",
}
HARNESS = {"systemprompt.md": "Reconcile the ledger.\n", "scripts/summarize.py": "print(1)\n"}


def _lib(tmp_path, domain="accounting") -> Library:
    return Library(root=tmp_path / "lib", domain=domain, surface=OPENCODE_SURFACE)


def test_name_helpers():
    assert slug("ledger/1") == "ledger__1"
    assert domain_dir("Finance / Ops") == "Finance__Ops"
    assert domain_dir("  ") == "unknown"
    assert has_experience(EXPERIENCE)
    assert not has_experience({"cue": "x", "lesson": "", "evidence": "y"})
    assert not has_experience(None)


def test_root_for_variants_and_tag(tmp_path):
    assert root_for(tmp_path, benchmark="demo", k=2) == tmp_path / "demo" / "k2"
    assert root_for(tmp_path, benchmark="demo", k=2, variant="oc") == tmp_path / "demo" / "k2-oc"
    assert root_for(tmp_path, benchmark="demo", k=2, tag="shared") == tmp_path / "demo" / "shared"


def test_add_without_experience_is_a_no_op(tmp_path):
    lib = _lib(tmp_path)
    assert lib.add("t1", HARNESS, experience=None) is None
    assert not lib.exists()
    assert lib.entries() == []


def test_add_stores_tree_why_and_index(tmp_path):
    lib = _lib(tmp_path)
    d = lib.add(
        "ledger-1",
        HARNESS,
        why="It fixed the sign handling.",
        label="agg2",
        run_id="demo/ledger-1/agg2",
        experience=EXPERIENCE,
    )
    assert d == lib.entry_dir("ledger-1")
    assert lib.entries() == ["ledger-1"]
    experience_md = (d / "EXPERIENCE.md").read_text(encoding="utf-8")
    assert "adopted: `agg2`" in experience_md
    assert "## Why this was chosen" in experience_md
    assert "It fixed the sign handling." in experience_md
    assert "- **cue**: When a ledger includes credits and debits" in experience_md
    index = lib.index.read_text(encoding="utf-8")
    assert "## `harnesses/ledger-1/`" in index
    assert "cue:     When a ledger includes credits and debits" in index


def test_tree_round_trips(tmp_path):
    lib = _lib(tmp_path)
    lib.add("t1", HARNESS, experience=EXPERIENCE)
    got = lib.tree_of("t1")
    assert got["systemprompt.md"] == HARNESS["systemprompt.md"]
    assert got["scripts/summarize.py"] == HARNESS["scripts/summarize.py"]


def test_context_dir_only_when_an_experience_exists(tmp_path):
    lib = _lib(tmp_path)
    assert lib.context_dir() is None
    lib.add("t1", HARNESS, experience=EXPERIENCE)
    assert lib.context_dir() == lib.dir


def test_retain_keeps_only_preceding_tasks(tmp_path):
    lib = _lib(tmp_path)
    for tid in ("a", "b", "c"):
        lib.add(tid, HARNESS, experience=EXPERIENCE)
    lib.retain(["a", "b"])
    assert lib.entries() == [slug("a"), slug("b")]
    assert "## `harnesses/b/`" in lib.index.read_text(encoding="utf-8")
    assert "## `harnesses/c/`" not in lib.index.read_text(encoding="utf-8")


def test_forget_ignores_unknown_tasks(tmp_path):
    lib = _lib(tmp_path)
    lib.add("a", HARNESS, experience=EXPERIENCE)
    lib.forget(["never-seen"])
    assert lib.entries() == ["a"]
    lib.forget(["a"])
    assert lib.entries() == []


def test_empty_index_says_first_task(tmp_path):
    lib = _lib(tmp_path)
    lib.rebuild_index()
    assert "first task in this domain" in lib.index.read_text(encoding="utf-8")


def test_grader_verdict_in_why_is_refused(tmp_path):
    lib = _lib(tmp_path)
    with pytest.raises(ValueError, match="grader-verdict marker"):
        lib.add("t1", HARNESS, why='{"pass_rate": 1.0}', experience=EXPERIENCE)
    assert lib.entries() == []


# Entry-directory containment (ported from the Windows port's D-5 fix): a task id must never
# name a directory outside <domain>/harnesses/, and `forget` must never delete outside it.
def test_slug_replaces_backslash():
    assert slug(r"a\b") == "a__b"


def test_entry_dir_rejects_escapes(tmp_path):
    lib = _lib(tmp_path)
    harnesses = lib.dir / "harnesses"
    harnesses.mkdir(parents=True)
    parent_file = lib.dir / "parent-marker.txt"
    parent_file.write_text("keep", encoding="utf-8")

    for task_id in ("", ".", ".."):
        with pytest.raises(ValueError, match="task_id"):
            lib.entry_dir(task_id)

    with pytest.raises(ValueError, match="task_id"):
        lib.forget([".."])
    assert harnesses.is_dir()
    assert parent_file.is_file()


def test_entry_dir_separators_stay_inside(tmp_path):
    lib = _lib(tmp_path)
    harnesses = (lib.dir / "harnesses").resolve()
    for task_id in ("../evil", "..\\evil", "a/../../evil"):
        assert lib.entry_dir(task_id).resolve().is_relative_to(harnesses)

    lib.add("../evil", HARNESS, experience=EXPERIENCE)
    assert lib.entries() == ["..__evil"]
    assert not (lib.dir / "evil").exists()


def test_library_preserves_valid_observed_counts(tmp_path):
    lib = _lib(tmp_path)
    counts = {
        "baseline": {"missing": 0, "failed": 1, "not_delivered": 0, "delivered": 2},
        "candidates": {"missing": 1, "failed": 0, "not_delivered": 0, "delivered": 2},
    }
    d = lib.add("t1", HARNESS, experience={**EXPERIENCE, "observed_counts": counts})
    text = (d / "EXPERIENCE.md").read_text(encoding="utf-8")
    assert "## Observed rollout counts" in text
    assert "### Baseline" in text and "### Candidates" in text
    assert "| failed | 1 |" in text


def test_library_omits_invalid_observed_counts(tmp_path):
    lib = _lib(tmp_path)
    d = lib.add("t1", HARNESS, experience={**EXPERIENCE, "observed_counts": {"baseline": True}})
    assert "## Observed rollout counts" not in (d / "EXPERIENCE.md").read_text(encoding="utf-8")

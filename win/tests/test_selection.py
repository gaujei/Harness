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

"""TEST-A: core.selection — anonymous ids, pool construction and the choice parser.

`run_selection` drives a selector session and is exercised end-to-end by the demo sweep; this
file covers the deterministic pieces that decide what the selector sees and how it is read.
"""

import pytest

from harness2.core import selection
from harness2.core.selection import (
    Selection,
    _anon_id,
    _CHOICE,
    _is_base,
    assign_ids,
    order_graded_first,
    selection_pool,
    trivial_selection,
)


@pytest.mark.parametrize(
    "index, anon",
    [(0, "A"), (1, "B"), (25, "Z"), (26, "AA"), (27, "AB"), (51, "AZ"), (52, "BA")],
)
def test_anon_ids_are_spreadsheet_style(index, anon):
    assert _anon_id(index) == anon


def test_assign_ids_is_stable_and_covers_every_label():
    labels = ["agg1", "agg2", "agg3"]
    first = assign_ids(labels, task_id="ledger-1", k=3, mode="agg")
    second = assign_ids(labels, task_id="ledger-1", k=3, mode="agg")
    assert first == second
    assert sorted(first.values()) == sorted(labels)
    assert sorted(first) == ["A", "B", "C"]


def test_assign_ids_shuffle_depends_on_task():
    labels = [f"agg{i}" for i in range(1, 9)]
    a = assign_ids(labels, task_id="ledger-1", k=8, mode="agg")
    b = assign_ids(labels, task_id="ledger-2", k=8, mode="agg")
    assert a != b  # same labels, different seed, different anonymous order


def test_order_graded_first_keeps_relative_order():
    items = [("a", False), ("b", True), ("c", False), ("d", True)]
    out = order_graded_first(items, graded=lambda x: x[1])
    assert [x[0] for x in out] == ["b", "d", "a", "c"]


def test_pool_is_exactly_the_k_finals_of_the_mode():
    rollouts = {f"agg{i}": f"run{i}" for i in range(1, 4)} | {"base1": "b"}
    pool = selection_pool("agg", 2, rollouts, base=[])
    assert list(pool) == ["agg1", "agg2"]  # no base, no third final
    seq = selection_pool("seq", 2, {"c1": "x", "c2": "y", "agg1": "z"}, base=[])
    assert list(seq) == ["c1", "c2"]


def test_pool_skips_missing_finals():
    assert selection_pool("agg", 3, {"agg1": "r"}, base=[]) == {"agg1": "r"}


def test_is_base_recognises_reference_labels():
    assert _is_base("base1")
    assert not _is_base("agg1")


def test_choice_parser_reads_fenced_choice_block():
    m = _CHOICE.search("My pick:\n```choice\nAB\n```\n")
    assert m is not None and m.group(1) == "AB"


def test_selection_to_dict_round_trips_fields():
    sel = Selection(task_id="t1", mode="agg", k=2, chosen_label="agg2", ok=True)
    d = sel.to_dict()
    assert d["task_id"] == "t1" and d["chosen_label"] == "agg2" and d["ok"] is True
    assert set(d) == set(sel.__dict__)


def test_trivial_selection_refuses_more_than_one_candidate():
    with pytest.raises(ValueError, match="at most one candidate"):
        trivial_selection("t1", 1, "agg", {"agg1": object(), "agg2": object()},
                          adapter=None, work_dir=None)


def test_module_exports_match_names_used_by_callers():
    for name in ("run_selection", "trivial_selection", "reflect_adoption", "selection_pool"):
        assert callable(getattr(selection, name))

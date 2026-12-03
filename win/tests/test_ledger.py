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

"""TEST-A: core.ledger — the R=4k / P=3k budget identity and its cost accounting."""

import pytest

from harness2.core.ledger import BudgetError, Ledger, expected_rollouts, expected_sessions


def _full_ledger(k: int, mode: str = "agg") -> Ledger:
    """A ledger that lands exactly on the identity: R=4k rollouts, P=3k sessions."""
    led = Ledger(mode=mode, task_id="t1", k=k)
    for i in range(1, k + 1):
        led.rollout(f"base{i}")
    for i in range(1, k + 1):  # 2k candidates: two per composition
        led.rollout(f"cand{i}a")
        led.rollout(f"cand{i}b")
    for i in range(1, k + 1):
        led.rollout(f"final{i}")
    for i in range(1, k + 1):
        led.session(f"inv{i}")
        led.session(f"dom{i}")
        led.session(f"comp{i}")
    return led


@pytest.mark.parametrize("k", [1, 2, 3])
def test_expected_counts(k):
    assert expected_rollouts(k) == 4 * k
    assert expected_sessions(k) == 3 * k


def test_full_ledger_passes_identity():
    led = _full_ledger(2)
    led.assert_identity()  # no exception
    assert (led.R, led.P) == (8, 6)


def test_short_ledger_raises_budget_error():
    led = Ledger(mode="seq", task_id="t1", k=1)
    led.rollout("base1")
    with pytest.raises(BudgetError, match="R=1 \\(want 4\\)"):
        led.assert_identity()


def test_duplicate_label_is_caught_even_when_counts_match():
    led = _full_ledger(1)
    # Rename one rollout to collide with base1: counts still say R=4, but cand1a never ran.
    led.entries[1].label = "base1"  # cand1a -> base1
    with pytest.raises(BudgetError, match="DUPLICATE labels"):
        led.assert_identity()


def test_costs_split_by_kind():
    led = Ledger(mode="agg", task_id="t1", k=1)
    led.rollout("base1", usd=0.5)
    led.rollout("cand1", usd=0.25, cached=True)
    led.session("inv1", usd=0.1)
    led.session("dom1", usd=0.15, attempts=3)
    assert led.rollout_usd == 0.75
    assert led.session_usd == 0.25
    assert led.usd == 1.0


def test_to_dict_reports_attempts_and_expectations():
    led = _full_ledger(1)
    led.entries[-1].attempts = 2
    d = led.to_dict()
    assert d["R"] == 4 and d["expected_R"] == 4
    assert d["P"] == 3 and d["expected_P"] == 3
    assert d["session_attempts"] == 4  # three sessions, one of them retried twice
    assert d["rollouts"] == ["base1", "cand1a", "cand1b", "final1"]
    assert d["sessions"] == ["inv1", "dom1", "comp1"]


def test_labels_filters_by_kind():
    led = _full_ledger(1)
    assert led.labels("rollout") == ["base1", "cand1a", "cand1b", "final1"]
    assert led.labels("session") == ["inv1", "dom1", "comp1"]

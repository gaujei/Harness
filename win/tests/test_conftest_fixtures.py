from harness2.core.ledger import Ledger
from harness2.core.report import render
from harness2.core.runmark import is_complete


def test_sample_runmark_is_complete_marker(sample_runmark, tmp_path):
    assert sample_runmark["run_id"] == "run-001"
    assert sample_runmark["version"] == 1
    assert is_complete(tmp_path)


def test_sample_ledger_entry_counts_as_rollout(sample_ledger_entry):
    ledger = Ledger("agg", "t", 1)
    ledger.entries.append(sample_ledger_entry)
    assert ledger.R == 1


def test_sample_judged_row_is_graded(sample_judged_row):
    assert sample_judged_row.graded
    assert sample_judged_row.frac == 1.0


def test_sample_summary_renders(sample_summary):
    output = render([sample_summary])
    assert "score 100.00%" in output


def test_sample_runmark_isolated_per_test(sample_runmark, tmp_path):
    assert sample_runmark["run_id"] == "run-001"
    assert is_complete(tmp_path)

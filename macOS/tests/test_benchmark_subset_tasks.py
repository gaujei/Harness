import pytest

from harness2.benchmarks.lab import LabAdapter
from harness2.benchmarks.workbuddy import WorkBuddyAdapter


@pytest.mark.parametrize("adapter,domain", [(LabAdapter, "lab"), (WorkBuddyAdapter, "wb")])
def test_subset_task_lookup_and_listing(tmp_path, adapter, domain):
    (tmp_path / "office").mkdir()
    (tmp_path / "office" / "task.json").write_text(
        '{"prompt": "office", "grading_criteria": ["private"]}', encoding="utf-8"
    )
    (tmp_path / "task.json").write_text('{"prompt": "root"}', encoding="utf-8")
    (tmp_path / "office" / "directory.json").mkdir()
    (tmp_path / "directory.json").mkdir()
    instance = adapter(tmp_path)
    assert instance.list_tasks("office") == {"task": domain}
    assert instance.list_tasks() == {"task": domain}
    assert instance.get_task("task") == {"prompt": "root"}
    expected = {"prompt": "office"}
    if domain == "wb":
        expected["grading_criteria"] = ["private"]
    assert instance.get_task("task", subset="office") == expected
    assert instance.get_task("missing", subset="office") is None

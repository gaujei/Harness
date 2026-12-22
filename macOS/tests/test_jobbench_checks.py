from harness2.cli import check, setup
from harness2.cli._common import make_adapter
from harness2.platform import deps, jobbench_checks
import pytest


def test_jobbench_requires_discoverable_tasks(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(deps, "local_checks", lambda **kwargs: [])
    assert check.main(["--bench", "jb", "--dataset", str(tmp_path)]) == 1
    task = tmp_path / "profession" / "task1" / "task_folder"
    task.mkdir(parents=True)
    assert check.main(["--bench", "jb", "--dataset", str(tmp_path)]) == 1
    (task / "TASK_INSTRUCTIONS.txt").write_text("Example task", encoding="utf-8")
    assert check.main(["--bench", "jb", "--dataset", str(tmp_path), "--json"]) == 0
    assert setup.main(["jb", "--dataset", str(tmp_path)]) == 0
    assert "jobbench-dataset" in capsys.readouterr().out


def test_judge_requires_local_python_and_model(tmp_path, monkeypatch):
    monkeypatch.setattr(jobbench_checks.config, "jb_judge_python", lambda: tmp_path / "python")
    monkeypatch.setattr(jobbench_checks.config, "JUDGE_MODEL", "")
    checks = jobbench_checks.jobbench_checks(tmp_path, judge=True)
    assert {c.name for c in checks if not c.ok} == {
        "jobbench-dataset", "jobbench-judge-python", "judge-model"
    }


def test_local_adapter_factory(tmp_path):
    adapter = make_adapter("demo", None, "oc", root=tmp_path)
    assert adapter.spec.name == "demo"
    assert adapter.tasks() == ["ledger-1", "ledger-2"]
    with pytest.raises(ValueError, match="unsupported local combination"):
        make_adapter("demo", None, "cx", root=tmp_path)
    with pytest.raises(OSError):
        make_adapter("demo", None, "oc", split_file=tmp_path, root=tmp_path)

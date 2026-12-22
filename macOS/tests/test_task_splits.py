import json
from pathlib import Path

import pytest

from harness2.benchmarks.tasks import select
from harness2.cli.run_sweep import main
from harness2.cli._common import build_adapter, with_split


def test_split_filters_demo_dry_run(tmp_path, capsys):
    path = tmp_path / "split.json"
    path.write_text(json.dumps({"benchmark": "demo", "train": ["ledger-1"],
                                "test": ["ledger-2"]}), encoding="utf-8")
    assert main(["--bench", "demo", "--split-file", str(path), "--split", "test",
                 "--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "ledger-2" in output and "ledger-1" not in output


@pytest.mark.parametrize("train,test", [(["a", "a"], []), (["a"], ["a"]), (["missing"], [])])
def test_invalid_partitions_are_rejected(tmp_path, train, test):
    path = tmp_path / "split.json"
    path.write_text(json.dumps({"benchmark": "demo", "train": train, "test": test}),
                    encoding="utf-8")
    with pytest.raises(ValueError):
        select({"a": "domain"}, "train", path, benchmark="demo")


def test_train_requires_explicit_partition(capsys):
    assert main(["--bench", "demo", "--split", "train", "--dry-run"]) == 2
    assert "requires --split-file" in capsys.readouterr().err


def test_partition_is_read_once_for_all_views(tmp_path, monkeypatch):
    path = tmp_path / "split.json"
    path.write_text(json.dumps({"benchmark": "demo", "train": ["ledger-1"],
                                "test": ["ledger-2"]}), encoding="utf-8")
    adapter = build_adapter("demo", tmp_path / "demo")
    read_text = Path.read_text
    reads = []

    def counted_read(target, *args, **kwargs):
        if target == path:
            reads.append(target)
        return read_text(target, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counted_read)
    split = with_split(adapter, "demo", path)
    assert split.tasks("train") == ["ledger-1"]
    assert split.tasks("test") == ["ledger-2"]
    assert split.tasks("all") == ["ledger-1", "ledger-2"]
    assert len(reads) == 1

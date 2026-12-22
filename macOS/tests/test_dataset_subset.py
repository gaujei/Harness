import importlib
import json

import pytest

check = importlib.import_module("harness2.cli.check")


@pytest.mark.parametrize("bench", ["wb", "lab"])
def test_subset_checks_only_selected_directory(tmp_path, capsys, bench):
    (tmp_path / "bad.json").write_text("invalid", encoding="utf-8")
    other = tmp_path / "web"
    other.mkdir()
    (other / "bad.json").write_text("invalid", encoding="utf-8")
    office = tmp_path / "office"
    office.mkdir()
    (office / "task.json").write_text('{"payload": "private-marker"}', encoding="utf-8")
    args = ["--bench", bench, "--dataset", str(tmp_path), "--subset", "office", "--json"]
    assert check.main(args) == 0
    output = capsys.readouterr().out
    assert "private-marker" not in output
    assert "1 JSON files" in json.loads(output)["checks"][0]["detail"]
    (office / "bad.json").write_text("{", encoding="utf-8")
    assert check.main(args) == 1


def test_missing_subset_fails(tmp_path):
    assert check.main(["--bench", "lab", "--dataset", str(tmp_path),
                       "--subset", "office"]) == 1

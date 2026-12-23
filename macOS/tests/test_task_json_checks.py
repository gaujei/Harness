"""Tests for task_json_checks.inspect_task_json."""

import json
import pathlib
import tempfile

import pytest

from harness2.platform.task_json_checks import inspect_task_json


# ── helpers ──────────────────────────────────────────────────────────


@pytest.fixture()
def tmp_dir() -> pathlib.Path:
    """Provide a temporary directory that is automatically cleaned up."""
    with tempfile.TemporaryDirectory() as d:
        yield pathlib.Path(d)


# ── fixtures ─────────────────────────────────────────────────────────

# 1. valid dict JSONs
@pytest.fixture()
def dir_valid(tmp_dir) -> pathlib.Path:
    for name in ("b.json", "a.json", "c.json"):
        tmp_dir.joinpath(name).write_text(json.dumps({"name": name}), encoding="utf-8")
    return tmp_dir


# 2. mix of valid, invalid (corrupt), and non-object JSON
@pytest.fixture()
def dir_mixed(tmp_dir) -> pathlib.Path:
    tmp_dir.joinpath("valid.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    tmp_dir.joinpath("corrupt.json").write_text("{not valid json!!", encoding="utf-8")
    tmp_dir.joinpath("array.json").write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    tmp_dir.joinpath("string.json").write_text(json.dumps("hello"), encoding="utf-8")
    return tmp_dir


# 3. nested JSON that MUST be ignored
@pytest.fixture()
def dir_nested(tmp_dir) -> pathlib.Path:
    tmp_dir.joinpath("top.json").write_text(json.dumps({"level": "root"}), encoding="utf-8")
    sub = tmp_dir / "sub"
    sub.mkdir()
    sub.joinpath("deep.json").write_text(json.dumps({"level": "nested"}), encoding="utf-8")
    return tmp_dir


# ── tests ────────────────────────────────────────────────────────────


class TestPresentFlag:
    """The 'present' field should reflect whether root is an existing directory."""

    def test_nonexistent_path(self):
        result = inspect_task_json(pathlib.Path("/this/definitely/does/not/exist"))
        assert result == {"present": False, "task_count": 0, "invalid_count": 0}

    def test_file_not_directory(self, tmp_dir):
        f = tmp_dir / "any.json"
        f.write_text("{}", encoding="utf-8")
        result = inspect_task_json(f)
        assert result == {"present": False, "task_count": 0, "invalid_count": 0}

    def test_existing_directory(self, tmp_dir):
        assert inspect_task_json(tmp_dir)["present"] is True


class TestEmptyDirectory:
    """An empty directory returns task_count=0, invalid_count=0."""

    def test_empty(self, tmp_dir):
        result = inspect_task_json(tmp_dir)
        assert result == {"present": True, "task_count": 0, "invalid_count": 0}


class TestValidFiles:
    """Valid top-level dict JSONs count toward task_count and zero invalid."""

    def test_valid_files(self, dir_valid):
        result = inspect_task_json(dir_valid)
        assert result["present"] is True
        assert result["task_count"] == 3
        assert result["invalid_count"] == 0


class TestInvalidFiles:
    """Corrupt, non-decodable, or non-dict JSON should increment invalid_count."""

    def test_corrupt_json(self, tmp_dir):
        tmp_dir.joinpath("bad.json").write_text("this is not json", encoding="utf-8")
        result = inspect_task_json(tmp_dir)
        assert result["task_count"] == 1
        assert result["invalid_count"] == 1

    def test_array_not_dict(self, dir_mixed):
        result = inspect_task_json(dir_mixed)
        assert result["task_count"] == 4
        assert result["invalid_count"] == 3  # corrupt, array, string

    def test_non_utf8_file(self, tmp_dir):
        f = tmp_dir / "binary.json"
        f.write_bytes(b"\xff\xfe")
        result = inspect_task_json(tmp_dir)
        assert result["task_count"] == 1
        assert result["invalid_count"] == 1


class TestNestedIgnored:
    """JSON files inside subdirectories must NOT be counted."""

    def test_nested_not_counted(self, dir_nested):
        result = inspect_task_json(dir_nested)
        assert result["task_count"] == 1
        assert result["invalid_count"] == 0


class TestSorting:
    """Returned JSON files are implicitly sorted; verify top-level doesn't change."""

    def test_sorted(self, tmp_dir):
        for name in ("z.json", "m.json", "a.json"):
            tmp_dir.joinpath(name).write_text(json.dumps({"k": name}), encoding="utf-8")
        result = inspect_task_json(tmp_dir)
        assert result["task_count"] == 3


class TestNoSideEffects:
    """The function must not create or modify any files."""

    def test_no_files_created(self, tmp_dir):
        before = set(tmp_dir.iterdir())
        inspect_task_json(tmp_dir)
        after = set(tmp_dir.iterdir())
        assert before == after


def test_check_cli_dataset_only(tmp_path, capsys):
    import importlib

    cli = importlib.import_module("harness2.cli.check")
    (tmp_path / "task.json").write_text("{}", encoding="utf-8")
    assert cli.main(["--bench", "lab", "--dataset", str(tmp_path), "--json"]) == 0
    assert "1 JSON files" in capsys.readouterr().out
    (tmp_path / "bad.json").write_text("[]", encoding="utf-8")
    assert cli.main(["--bench", "wb", "--dataset", str(tmp_path)]) == 1
    assert cli.main(["--bench", "wb"]) == 2


def test_deep_json_is_counted_as_invalid(tmp_path):
    (tmp_path / "deep.json").write_text("[" * 100_000 + "0" + "]" * 100_000, encoding="utf-8")
    (tmp_path / "valid.json").write_text("{}", encoding="utf-8")
    assert inspect_task_json(tmp_path) == {
        "present": True, "task_count": 2, "invalid_count": 1
    }


def test_decoder_value_error_is_counted_as_invalid(tmp_path, monkeypatch):
    (tmp_path / "number.json").write_text('{"n": 1}', encoding="utf-8")

    def reject_number(_text):
        raise ValueError("integer conversion limit")

    monkeypatch.setattr("harness2.platform.task_json_checks.json.loads", reject_number)
    assert inspect_task_json(tmp_path)["invalid_count"] == 1

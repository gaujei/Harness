"""test_backend_report_cli.py

測試 backend_report_cli.main(): 成功、錯誤處理、重複鍵、
以及 stdout / stderr 的輸出。
"""

import json

import pytest

# 直接 import 模組 (適合 pytest 在暫存目錄直接執行)
from harness2.cli import backend_report as backend_report_cli

# ── 測試資料 ───────────────────────────────────────────────────

VALID_DATA = {
    "gpt-4": {
        "dimensions": {
            "permission": {
                "description": "OpenAI 官方 API",
                "source": "https://platform.openai.com/docs",
                "status": "native",
            },
            "cost": {
                "description": "按 token 計費",
                "source": "https://openai.com/api/pricing/",
                "status": "native",
            },
        }
    }
}

VALID_JSON = json.dumps(VALID_DATA, ensure_ascii=False)


# ── fixtures ───────────────────────────────────────────────────

@pytest.fixture
def tmp_json(tmp_path):
    """寫入合法 JSON 到暫存檔, 回傳 Path."""
    p = tmp_path / "valid.json"
    p.write_text(VALID_JSON, encoding="utf-8")
    return p


@pytest.fixture
def tmp_json_invalid_key(tmp_path):
    """寫入有重複鍵的 JSON 到暫存檔."""
    p = tmp_path / "dup.json"
    # 手寫含重複鍵的 JSON (json.dumps 不會產生重複鍵)
    p.write_text('{"a": 1, "b": 2, "a": 3}', encoding="utf-8")
    return p


@pytest.fixture
def tmp_json_nested_dup(tmp_path):
    """寫入含有巢狀物件內重複鍵的 JSON."""
    # "a" 在 inner 物件中出現兩次
    p = tmp_path / "nested_dup.json"
    p.write_text('{"outer": {"inner": {"a": 2, "a": 3}}}', encoding="utf-8")
    return p


@pytest.fixture
def tmp_json_missing_dim(tmp_path):
    """寫入缺少必填欄位的 JSON."""
    bad = {"gpt-4": {"dimensions": {"permission": {"status": "native"}}}}
    p = tmp_path / "missing.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    return p


@pytest.fixture
def tmp_json_non_utf8(tmp_path):
    """寫入非 UTF-8 編碼的檔案."""
    p = tmp_path / "binary.json"
    p.write_bytes(b"\x80\x81\x82")
    return p


@pytest.fixture
def tmp_json_malformed(tmp_path):
    """寫入格式錯誤的 JSON."""
    p = tmp_path / "bad.json"
    p.write_text("{ this is not json }", encoding="utf-8")
    return p


@pytest.fixture
def tmp_readonly_dir(tmp_path):
    """建立唯讀目錄, 用於測試權限不足 (OSError)."""
    p = tmp_path / "readonly"
    p.mkdir(mode=0o500)
    return p


# ── 成功 ──────────────────────────────────────────────────────

class TestMainSuccess:
    def test_stdout_contains_markdown_header(self, tmp_json):
        rc = backend_report_cli.main([str(tmp_json)])
        assert rc == 0

    def test_returns_zero_on_success(self, tmp_json, capsys):
        rc = backend_report_cli.main([str(tmp_json)])
        assert rc == 0
        captured = capsys.readouterr()
        assert captured.out.startswith("# 後端選型證據報告 (R16)")

    def test_no_stderr_on_success(self, tmp_json, capsys):
        rc = backend_report_cli.main([str(tmp_json)])
        assert rc == 0
        captured = capsys.readouterr()
        assert captured.err == ""

    def test_markdown_contains_backend_name(self, tmp_json, capsys):
        backend_report_cli.main([str(tmp_json)])
        captured = capsys.readouterr()
        assert "gpt-4" in captured.out

    def test_markdown_contains_dimension_labels(self, tmp_json, capsys):
        backend_report_cli.main([str(tmp_json)])
        captured = capsys.readouterr()
        assert "權限 (permission)" in captured.out


# ── 錯誤: argparse 缺參數 ─────────────────────────────────────

class TestArgparse:
    def test_no_args_raises_system_exit_code_2(self):
        with pytest.raises(SystemExit) as exc_info:
            backend_report_cli.main([])
        assert exc_info.value.code == 2

    def test_raises_usage_to_stderr(self, capsys):
        with pytest.raises(SystemExit) as exc_info:
            backend_report_cli.main([])
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert "usage" in captured.err.lower() or "error" in captured.err.lower()


# ── 錯誤: 檔案不存在 ──────────────────────────────────────────

class TestFileNotFound:
    def test_stderr_message(self, capsys):
        rc = backend_report_cli.main(["/nonexistent/path.json"])
        assert rc == 2
        captured = capsys.readouterr()
        assert "檔案不存在" in captured.err

    def test_no_stdout_on_error(self, capsys):
        backend_report_cli.main(["/nonexistent/path.json"])
        captured = capsys.readouterr()
        assert captured.out == ""


# ── 錯誤: I/O 權限不足 / 目錄不可讀 ─────────────────────────────

class TestOSError:
    def test_permission_error_returns_2(self, tmp_readonly_dir, capsys):
        rc = backend_report_cli.main([str(tmp_readonly_dir)])
        assert rc == 2

    def test_permission_error_no_traceback(self, tmp_readonly_dir, capsys):
        rc = backend_report_cli.main([str(tmp_readonly_dir)])
        assert rc == 2
        captured = capsys.readouterr()
        assert "Traceback" not in captured.err
        assert captured.out == ""

    def test_permission_error_stderr_contains_message(self, tmp_readonly_dir, capsys):
        rc = backend_report_cli.main([str(tmp_readonly_dir)])
        assert rc == 2
        captured = capsys.readouterr()
        # 應有錯誤訊息但不含 traceback
        assert captured.err != ""
        assert "Traceback" not in captured.err


# ── 錯誤: 非 UTF-8 編碼 ───────────────────────────────────────

class TestEncodingError:
    def test_stderr_message(self, tmp_json_non_utf8, capsys):
        rc = backend_report_cli.main([str(tmp_json_non_utf8)])
        assert rc == 2
        captured = capsys.readouterr()
        assert "編碼" in captured.err


# ── 錯誤: JSON 解析失敗 ───────────────────────────────────────

class TestJsonParseError:
    def test_stderr_message(self, tmp_json_malformed, capsys):
        rc = backend_report_cli.main([str(tmp_json_malformed)])
        assert rc == 2
        captured = capsys.readouterr()
        assert "JSON" in captured.err


# ── 錯誤: 重複鍵 ──────────────────────────────────────────────

class TestDuplicateKey:
    def test_stderr_message(self, tmp_json_invalid_key, capsys):
        rc = backend_report_cli.main([str(tmp_json_invalid_key)])
        assert rc == 2
        captured = capsys.readouterr()
        assert "重複鍵" in captured.err

    def test_no_stdout_on_duplicate_key(self, tmp_json_invalid_key, capsys):
        backend_report_cli.main([str(tmp_json_invalid_key)])
        captured = capsys.readouterr()
        assert captured.out == ""

    def test_returns_two(self, tmp_json_invalid_key):
        rc = backend_report_cli.main([str(tmp_json_invalid_key)])
        assert rc == 2

    def test_nested_object_duplicate_key(self, tmp_json_nested_dup, capsys):
        """巢狀物件中的重複鍵也能被偵測."""
        rc = backend_report_cli.main([str(tmp_json_nested_dup)])
        assert rc == 2
        captured = capsys.readouterr()
        assert "重複鍵" in captured.err

    def test_nested_object_no_stdout(self, tmp_json_nested_dup, capsys):
        rc = backend_report_cli.main([str(tmp_json_nested_dup)])
        assert rc == 2
        captured = capsys.readouterr()
        assert captured.out == ""


# ── 錯誤: ReportError (驗證失敗) ─────────────────────────────

class TestReportError:
    def test_stderr_message(self, tmp_json_missing_dim, capsys):
        rc = backend_report_cli.main([str(tmp_json_missing_dim)])
        assert rc == 2
        captured = capsys.readouterr()
        assert "報告驗證錯誤" in captured.err

    def test_no_stdout_on_report_error(self, tmp_json_missing_dim, capsys):
        backend_report_cli.main([str(tmp_json_missing_dim)])
        captured = capsys.readouterr()
        assert captured.out == ""


def test_help(capsys):
    with pytest.raises(SystemExit) as exc:
        backend_report_cli.main(["--help"])
    assert exc.value.code == 0
    assert "usage" in capsys.readouterr().out.lower()


def test_dispatch(tmp_json, capsys):
    from harness2.cli import main

    assert main(["backend-report", str(tmp_json)]) == 0
    assert "# 後端選型證據報告" in capsys.readouterr().out


def test_cli_rejects_deeply_nested_json(tmp_path, capsys):
    path = tmp_path / "nested.json"
    depth = 100_000
    path.write_text("[" * depth + "0" + "]" * depth, encoding="utf-8")
    assert backend_report_cli.main([str(path)]) == 2
    captured = capsys.readouterr()
    assert "JSON nesting is too deep" in captured.err
    assert captured.out == ""

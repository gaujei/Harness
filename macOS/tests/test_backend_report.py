"""backend_report.py 的完整測試。

涵蓋場景
--------
1. 完整資料 — 五面向全有，狀態各異
2. 缺項 — 缺少部分面向，預設為 untested
3. 非法狀態 — 非 native / substitute / untested 的值
4. 缺來源 — native 或 substitute 狀態但 source 為空字串
5. 排序 — 驗證後端名按字母序、面向按固定順序
6. 未知面向 — 資料中出现不被允許的面向鍵名
7. 空資料 — 無後端
8. 非法輸入類型 — 非 dict / 非 str 名稱 / 值非 dict
9. 型別驗證 — description/source/status 的型別必須是 str
10. source=None / 非字串來源
11. Markdown 表格特殊字元安全處理（換行、 | ）
"""

import pytest

from harness2.mesh.backend_report import (
    ALLOWED_DIMENSIONS,
    DIM_LABELS,
    VALID_STATUSES,
    ReportError,
    render_report,
    validate_backends,
)


# ── 輔助 ──────────────────────────────────────────────

def _make_backend(name: str, dims: dict[str, dict]) -> dict:
    """建立一份後端資料。"""
    return {"name": name, "dimensions": dims}


def _entry(status: str = "untested", source: str = "", desc: str = "") -> dict:
    return {"status": status, "source": source, "description": desc}


# ── 1. 完整資料 ──────────────────────────────────────

class TestComplete:
    def test_five_dimensions_native(self):
        backends = {
            "redis": _make_backend(
                "redis",
                {
                    "permission": _entry("native", "RBAC doc §3"),
                    "cost": _entry("native", "Pricing page ¥0"),
                    "cancellation": _entry("native", "TOS §7.1"),
                    "result": _entry("native", "Bench v3 §2"),
                    "compatibility": _entry("substitute", "Docker compat matrix"),
                },
            ),
        }
        md = render_report(backends)
        assert "## redis" in md
        for d in ALLOWED_DIMENSIONS:
            assert DIM_LABELS[d] in md

    def test_two_backends(self):
        backends = {
            "redis": _make_backend("redis", {
                d: _entry("native", f"evidence-{d}") for d in ALLOWED_DIMENSIONS
            }),
            "postgres": _make_backend("postgres", {
                d: _entry("substitute", f"note-{d}") for d in ALLOWED_DIMENSIONS
            }),
        }
        md = render_report(backends)
        assert "後端數量: 2" in md
        # 順次出現，不重複
        assert md.count("## redis") == 1
        assert md.count("## postgres") == 1


# ── 2. 缺項 (missing dimensions) ─────────────────────

class TestMissing:
    def test_few_dimensions_defaults_untested(self):
        backends = {
            "lite": _make_backend(
                "lite",
                {
                    "permission": _entry("native", "auth.md"),
                    # cost, cancellation, result, compatibility 全缺
                },
            ),
        }
        md = render_report(backends)
        # permission 應顯示 native
        assert "| 權限 (permission) | native |" in md
        # 其餘未提供的面向應為 untested
        missing_dims = set(ALLOWED_DIMENSIONS) - {"permission"}
        for dim in missing_dims:
            assert DIM_LABELS[dim] in md
            # 找到該面向所在行，檢查狀態為 untested
            for line in md.split("\n"):
                if DIM_LABELS[dim] in line:
                    assert "| untested |" in line

    def test_all_missing(self):
        backends = {"empty": _make_backend("empty", {})}
        md = render_report(backends)
        for dim in ALLOWED_DIMENSIONS:
            for line in md.split("\n"):
                if DIM_LABELS[dim] in line:
                    assert "| untested |" in line


# ── 3. 非法狀態 ──────────────────────────────────────

class TestInvalidStatus:
    def test_unknown_status(self):
        backends = {
            "bad": _make_backend(
                "bad",
                {"permission": _entry(status="enabled")},
            ),
        }
        with pytest.raises(ReportError, match="非法狀態"):
            render_report(backends)

    def test_lowercase_nonstandard(self):
        backends = {
            "bad": _make_backend(
                "bad",
                {"permission": _entry(status="native-")},
            ),
        }
        with pytest.raises(ReportError, match="非法狀態"):
            render_report(backends)

    def test_all_valid_statuses_accepted(self):
        for status in VALID_STATUSES:
            backends = {
                "ok": _make_backend("ok", {"permission": _entry(status=status, source="s")}),
            }
            md = render_report(backends)
            assert f"| {status} |" in md


# ── 4. 缺來源 (missing source) ──────────────────────

class TestMissingSource:
    def test_native_no_source(self):
        backends = {
            "x": _make_backend("x", {"permission": _entry("native", source="")}),
        }
        with pytest.raises(ReportError, match="缺少證據來源"):
            render_report(backends)

    def test_substitute_no_source(self):
        backends = {
            "x": _make_backend("x", {"compatibility": _entry("substitute", source="")}),
        }
        with pytest.raises(ReportError, match="缺少證據來源"):
            render_report(backends)

    def test_untested_no_source_ok(self):
        backends = {
            "x": _make_backend("x", {"result": _entry("untested", source="")}),
        }
        md = render_report(backends)
        assert "## x" in md  # 不應拋出

    def test_whitespace_source_treated_empty(self):
        backends = {
            "x": _make_backend("x", {"cost": _entry("native", source="   ")}),
        }
        with pytest.raises(ReportError, match="缺少證據來源"):
            render_report(backends)

    def test_untested_whitespace_source_ok(self):
        backends = {
            "x": _make_backend("x", {"cancellation": _entry("untested", source="   ")}),
        }
        md = render_report(backends)  # untested → source 可空


# ── 5. 重複名稱 ─────────────────────────────────────

class TestDuplicate:
    def test_dict_key_is_unique(self):
        """Python dict 的鍵唯一；「重複後端名稱」在 dict 層面不可能發生。
        重複管控應由建立資料的外部 API / caller 負責，
        validate_backends 不對此做檢查。
        """
        # dict 自動覆蓋重複鍵；無法用 dict 建構重複名稱。
        backends = {"only": _make_backend("only", {"permission": _entry("native", "e")})}
        md = render_report(backends)
        assert md.count("## only") == 1


# ── 6. 排序 (sorting) ───────────────────────────────

class TestSorting:
    def test_backend_name_sorted(self):
        backends = {
            "zebra": _make_backend("zebra", {d: _entry("native", "s") for d in ALLOWED_DIMENSIONS}),
            "alpha": _make_backend("alpha", {d: _entry("native", "s") for d in ALLOWED_DIMENSIONS}),
            "middle": _make_backend("middle", {d: _entry("native", "s") for d in ALLOWED_DIMENSIONS}),
        }
        md = render_report(backends)
        pos_alpha = md.index("## alpha")
        pos_middle = md.index("## middle")
        pos_zebra = md.index("## zebra")
        assert pos_alpha < pos_middle < pos_zebra

    def test_dimension_order_fixed(self):
        backends = {
            "order": _make_backend("order", {d: _entry("native", "s") for d in ALLOWED_DIMENSIONS}),
        }
        md = render_report(backends)
        positions = [md.index(DIM_LABELS[d]) for d in ALLOWED_DIMENSIONS]
        assert positions == sorted(positions), "面向順序應為固定次序"

    def test_known_dimension_order(self):
        expected = ["permission", "cost", "cancellation", "result", "compatibility"]
        backends = {"x": _make_backend("x", {d: _entry("native", "s") for d in expected})}
        md = render_report(backends)
        indices = [md.index(DIM_LABELS[d]) for d in expected]
        assert indices == sorted(indices)


# ── 7. 未知面向 (unknown dimensions) ────────────────

class TestUnknownDimension:
    def test_extra_dimension_raises(self):
        backends = {
            "x": _make_backend("x", {"unknown_dim": _entry("native", "s")}),
        }
        with pytest.raises(ReportError, match="未知面向"):
            render_report(backends)

    def test_mixed_unknown_and_valid(self):
        backends = {
            "x": _make_backend("x", {
                "permission": _entry("native", "s"),
                "magic": _entry("native", "s"),
            }),
        }
        with pytest.raises(ReportError, match="未知面向"):
            render_report(backends)


# ── 8. 空資料 ───────────────────────────────────────

class TestEmpty:
    def test_empty_dict(self):
        md = render_report({})
        assert "後端數量: 0" in md

    def test_empty_dimensions(self):
        backends = {"nada": _make_backend("nada", {})}
        md = render_report(backends)
        assert "後端數量: 1" in md
        assert "## nada" in md


# ── 9. 非法輸入類型 ─────────────────────────────────

class TestInvalidType:
    def test_non_dict_backend_data(self):
        with pytest.raises(ReportError, match="後端資料必須是 dict"):
            render_report("not a dict")

    def test_non_dict_backend_value(self):
        backends = {"bad": "string value"}
        with pytest.raises(ReportError, match="值必須是 dict"):
            render_report(backends)

    def test_empty_string_name(self):
        # dict 的 empty key 是合法鍵，但我們用 validate 檢查 strip
        backends = {"": _make_backend("", {})}
        with pytest.raises(ReportError, match="後端名稱必須是非空字串"):
            render_report(backends)

    # ── 型別驗證（description / source / status） ───────

    def test_dimension_entry_not_dict(self):
        backends = {
            "x": _make_backend("x", {"permission": "not a dict"}),
        }
        with pytest.raises(ReportError, match="data entry 必須是 dict"):
            render_report(backends)

    def test_dimensions_not_dict(self):
        backends = {"x": _make_backend("x", "string")}
        with pytest.raises(ReportError, match=r"dimensions.*必須是 dict"):
            render_report(backends)

    def test_description_not_str(self):
        backends = {
            "x": _make_backend(
                "x", {"permission": _entry("native", source="s", desc=123)}
            ),
        }
        with pytest.raises(ReportError, match="description.*必須是 str"):
            render_report(backends)

    def test_source_not_str(self):
        backends = {
            "x": _make_backend("x", {"permission": _entry("native", source=123)}),
        }
        with pytest.raises(ReportError, match="source.*必須是 str"):
            render_report(backends)

    def test_status_not_str(self):
        backends = {
            "x": _make_backend(
                "x", {"permission": _entry(status=None)}
            ),
        }
        with pytest.raises(ReportError, match="status.*必須是 str"):
            render_report(backends)

    # ── source = None ───────────────────────────────

    def test_source_none_rejected_native(self):
        """source=None 應被拒絕：type check → 不是 str"""
        backends = {
            "x": _make_backend(
                "x", {"permission": {"status": "native", "source": None, "description": "x"}}
            ),
        }
        with pytest.raises(ReportError, match="source.*必須是 str"):
            render_report(backends)

    def test_source_none_rejected_substitute(self):
        backends = {
            "x": _make_backend(
                "x", {"cost": {"status": "substitute", "source": None, "description": "x"}}
            ),
        }
        with pytest.raises(ReportError, match="source.*必須是 str"):
            render_report(backends)

    def test_description_none_rejected(self):
        backends = {
            "x": _make_backend(
                "x", {"permission": {"status": "untested", "source": "", "description": None}}
            ),
        }
        with pytest.raises(ReportError, match="description.*必須是 str"):
            render_report(backends)


# ── 10. Markdown 表格安全處理 ───────────────────────

class TestMarkdownEscaping:
    def test_pipe_in_description(self):
        backends = {
            "x": _make_backend(
                "x",
                {"permission": _entry("native", "a|b|c", desc="A | B")},
            ),
        }
        md = render_report(backends)
        # | 應被轉義為 \|，不會破壞表格結構
        assert "\\|" in md
        # 表格行數應該正確（header + separator + 5 data rows = 7）
        table_lines = [l for l in md.split("\n") if l.startswith("|")]
        assert len(table_lines) == 7

    def test_pipe_in_source(self):
        backends = {
            "x": _make_backend(
                "x",
                {"permission": _entry("native", "src|A", desc="desc")},
            ),
        }
        md = render_report(backends)
        assert "\\|" in md

    def test_newline_in_description(self):
        backends = {
            "x": _make_backend(
                "x",
                {"permission": _entry("native", "s", desc="line1\nline2")},
            ),
        }
        md = render_report(backends)
        # 換行應轉為字面 \n，表格行結構不被破壞
        table_lines = [l for l in md.split("\n") if l.startswith("|")]
        assert len(table_lines) == 7  # 不被換行破壞

    def test_newline_in_source(self):
        backends = {
            "x": _make_backend(
                "x",
                {"permission": _entry("native", "src1\nsrc2", desc="d")},
            ),
        }
        md = render_report(backends)
        table_lines = [l for l in md.split("\n") if l.startswith("|")]
        assert len(table_lines) == 7

    def test_newline_in_backend_name(self):
        backends = {
            "server\n1": _make_backend("server\n1", {"permission": _entry("native", "s")}),
        }
        md = render_report(backends)
        # header 行不超過預期數量
        table_lines = [l for l in md.split("\n") if l.startswith("|")]
        assert len(table_lines) == 7

    def test_no_unescaped_pipe_in_output(self):
        """輸出中任何 | 都應被轉義（標題行除外，但標題行是我們自己寫的）。
        檢查表格資料行中沒有未轉義的 |。
        """
        backends = {
            "x": _make_backend(
                "x",
                {d: _entry("native", f"a|{d}", desc=f"d|{d}") for d in ALLOWED_DIMENSIONS},
            ),
        }
        md = render_report(backends)
        # 表頭行是固定寫死的，我們檢查資料行
        lines = md.split("\n")
        header_idx = next(i for i, l in enumerate(lines) if "面向 | 狀態" in l)
        sep_idx = header_idx + 1
        for i in range(sep_idx + 1, len(lines)):
            line = lines[i]
            if not line.startswith("|"):
                continue
            # 每行應該恰好有 4 個欄（5 個 |），不含轉義的
            # 計算未轉義的 |：去掉 \| 後剩餘的 | 數目
            stripped = line.replace("\\|", "")
            pipe_count = stripped.count("|")
            assert pipe_count == 5, f"行 {i}: 應有 4 個欄分隔 |，實際 {pipe_count} → {line!r}"


# ── 11. render 輸出格式 ──────────────────────────────

class TestOutputFormat:
    def test_markdown_table_structure(self):
        backends = {
            "srv": _make_backend("srv", {d: _entry("native", f"src-{d}") for d in ALLOWED_DIMENSIONS}),
        }
        md = render_report(backends)
        # 確認有 table header 和 separator line
        assert "| 面向 | 狀態 | 描述 | 證據來源 |" in md
        assert "|------|------|------|----------|" in md

    def test_untested_shows_dash_for_missing_source(self):
        backends = {"x": _make_backend("x", {})}
        md = render_report(backends)
        for dim in ALLOWED_DIMENSIONS:
            for line in md.split("\n"):
                if DIM_LABELS[dim] in line and "untested" in line:
                    assert "—" in line  # source 缺時顯示破折號

    def test_description_empty_shows_dash(self):
        backends = {
            "x": _make_backend("x", {"permission": _entry("native", "src")}),
        }
        md = render_report(backends)
        for line in md.split("\n"):
            if "權限 (permission)" in line:
                assert "| — |" in line or f"| {line.strip()}|" == "| 權限 (permission) | native | — | src |"

    def test_source_empty_shows_dash(self):
        backends = {
            "x": _make_backend("x", {"permission": _entry("untested", source="", desc="desc")}),
        }
        md = render_report(backends)
        for line in md.split("\n"):
            if "權限 (permission)" in line:
                assert "| — |" in line

def test_mixed_dimension_keys_rejected():
    with pytest.raises(ReportError, match="面向名稱必須是字串"):
        render_report({"x": {"dimensions": {1: {}, "unknown": {}}}})


def test_carriage_returns_do_not_break_table():
    md = render_report({"x": {"dimensions": {
        "result": {"status": "native", "source": "a\rb", "description": "c\r\nd"}
    }}})
    assert "\r" not in md
    assert r"a\r" in md

"""後端選型證據報告 (R16)

產生純資料驗證及報告，不啟動後端、不做放行決策。

資料結構
--------
每筆後端 (dict) 的頂層鍵為後端名稱。
其值亦為一個 dict，key 為面向 (dimension)，value 亦為 dict。

注意：
    * input 是一個 mapping，鍵必須唯一（dict 的語言保證）。
      「重複後端名稱」在 dict 層面不可能發生，驗證函式不對鍵重複做檢查。

    {
        "backend_name": {
            "dimensions": {
                "permission": {
                    "description": "...",   # str, 可空字串或 ""
                    "source": "...",        # str, native/substitute 時不可空（空白字串視為缺漏）
                    "status": "native"      # "native" | "substitute" | "untested"
                },
                ...
            }
        },
        ...
    }

面向 (dimension) 必須為以下五者之一：
    - permission      (權限)
    - cost            (費用)
    - cancellation    (取消)
    - result          (結果)
    - compatibility   (相容性)

未測 (untested) 可不提供 source，其餘狀態必須有非空字串來源。
"""

from __future__ import annotations

import re
from typing import Any, Dict

# ── 常量 ──────────────────────────────────────────────

ALLOWED_DIMENSIONS: tuple[str, ...] = (
    "permission",
    "cost",
    "cancellation",
    "result",
    "compatibility",
)

DIM_LABELS: dict[str, str] = {
    "permission": "權限 (permission)",
    "cost": "費用 (cost)",
    "cancellation": "取消 (cancellation)",
    "result": "結果 (result)",
    "compatibility": "相容性 (compatibility)",
}

VALID_STATUSES: set[str] = {"native", "substitute", "untested"}

DIM_ORDER: dict[str, int] = {d: i for i, d in enumerate(ALLOWED_DIMENSIONS)}


# ── 驗證 ──────────────────────────────────────────────

class ReportError(Exception):
    """報告產生時的驗證異常"""


# ── Markdown 安全處理 ─────────────────────────────────

def _md_escape(value: str) -> str:
    """將 Markdown 表格單元格的特殊字元安全化：
    * 換行符替換為 \n（保留可讀性但不破壞表格行結構）
    * 資料欄分隔符 | 替換為 \\|（不破壞表格）
    """
    result = value.replace("\\", "\\\\")  # 先處理反斜線
    result = result.replace("|", "\\|")   # 再處理欄分隔符
    result = result.replace("\r", "\\r").replace("\n", "\\n")  # 換行 → 字面 \n
    return result


# ── 驗證 ──────────────────────────────────────────────

def _validate_backend(backend_name: str, raw: dict[str, Any]) -> Dict[str, dict]:
    """驗證單筆後端的維度資料，回傳標準化 (deep-copied) 的 dimensions。

    Raises
    ------
    ReportError
        型別錯誤、未知面向、非法狀態、缺漏來源時拋出。
    """
    dims_raw = raw.get("dimensions")
    if not isinstance(dims_raw, dict):
        raise ReportError(
            f"後端 \"{backend_name}\": \"dimensions\" 必須是 dict，"
            f"收到 {type(dims_raw).__name__}"
        )

    # 檢查是否有未知面向
    if any(not isinstance(key, str) for key in dims_raw):
        raise ReportError(f'後端 "{backend_name}": 面向名稱必須是字串')
    unknown = set(dims_raw.keys()) - set(ALLOWED_DIMENSIONS)
    if unknown:
        raise ReportError(f"後端 \"{backend_name}\": 未知面向 {sorted(unknown)}")

    # 逐一驗證每個面向
    dims: dict[str, dict] = {}
    for dim in ALLOWED_DIMENSIONS:
        if dim not in dims_raw:
            # 缺項 — 提供 untested 預設值
            dims[dim] = {"description": "", "source": "", "status": "untested"}
            continue

        entry = dims_raw[dim]
        if not isinstance(entry, dict):
            raise ReportError(
                f"後端 \"{backend_name}\" 面向 {dim}: "
                f"data entry 必須是 dict，收到 {type(entry).__name__}"
            )

        desc = entry.get("description", "")
        source = entry.get("source", "")
        status = entry.get("status")

        # 型別檢查
        if not isinstance(desc, str):
            raise ReportError(
                f"後端 \"{backend_name}\" 面向 {dim}: "
                f"\"description\" 必須是 str，收到 {type(desc).__name__}"
            )
        if not isinstance(source, str):
            raise ReportError(
                f"後端 \"{backend_name}\" 面向 {dim}: "
                f"\"source\" 必須是 str，收到 {type(source).__name__}"
            )
        if not isinstance(status, str):
            raise ReportError(
                f"後端 \"{backend_name}\" 面向 {dim}: "
                f"\"status\" 必須是 str，收到 {type(status).__name__}"
            )

        # 狀態合法性
        if status not in VALID_STATUSES:
            raise ReportError(
                f"後端 \"{backend_name}\" 面向 {dim}: "
                f"非法狀態 \"{status}\" (允許: {', '.join(sorted(VALID_STATUSES))})"
            )

        # 來源檢查：native / substitute 必須非空（空白字串也算空）
        if status != "untested" and not source.strip():
            raise ReportError(
                f"後端 \"{backend_name}\" 面向 {dim}: "
                f"狀態為 \"{status}\" 卻缺少證據來源"
            )

        dims[dim] = {"description": desc, "source": source, "status": status}

    return dims


def validate_backends(backends: dict[str, Any]) -> None:
    """驗證整份資料。發現問題即 raise ReportError。

    Parameters
    ----------
    backends : dict[str, Any]
        key = 後端名稱 (str), value = { "dimensions": { <面向>: {...}, ... } }
        鍵唯一（dict / Mapping 的語言保證）。

    Raises
    ------
    ReportError
        型別錯誤、未知面向、非法狀態、重複名稱（透過外部管控）、
        缺少證據來源時拋出。
    """
    if not isinstance(backends, dict):
        raise ReportError("後端資料必須是 dict")

    for name, raw in backends.items():
        if not isinstance(name, str) or not name.strip():
            raise ReportError("後端名稱必須是非空字串")

        if not isinstance(raw, dict):
            raise ReportError(f"後端 \"{name}\": 值必須是 dict")

        _validate_backend(name, raw)


# ── 渲染 ──────────────────────────────────────────────

def render_report(backends: dict[str, Any]) -> str:
    """產生穩定排序的 Markdown 報告。

    Parameters
    ----------
    backends : dict[str, Any]
        key = 後端名稱 (str), value = { "dimensions": { <面向>: {...}, ... } }
        鍵唯一（Mapping 的語言保證）。

    Returns
    -------
    str
        Markdown 字串。排序方式：後端名稱排序，每個後端內面向依固定順序排列。
        缺少的面向顯示為 untested，不會推論可啟用。

    Raises
    ------
    ReportError
        非法狀態、未知面向、缺少證據來源、型別錯誤時拋出。
    """
    validate_backends(backends)

    # 標準化所有資料 (fill defaults)
    std: dict[str, dict[str, dict]] = {}
    for name in sorted(backends.keys()):  # 穩定排序：後端名
        std[name] = _validate_backend(name, backends[name])

    parts: list[str] = []
    parts.append("# 後端選型證據報告 (R16)\n")
    parts.append(f"後端數量: {len(std)}\n")

    for name, dims in std.items():
        parts.append(f"## {_md_escape(name)}\n")

        # 表格：面向 | 狀態 | 描述 | 證據來源
        parts.append("| 面向 | 狀態 | 描述 | 證據來源 |")
        parts.append("|------|------|------|----------|")

        for dim in ALLOWED_DIMENSIONS:  # 依固定順序
            entry = dims[dim]
            label = DIM_LABELS[dim]
            status = entry["status"]
            desc = entry["description"] if entry["description"] else "—"
            source = entry["source"] if entry["source"] else "—"

            parts.append(
                f"| {label} | {status} "
                f"| {_md_escape(desc)} | {_md_escape(source)} |"
            )

        parts.append("")  # blank line separator

    return "\n".join(parts)

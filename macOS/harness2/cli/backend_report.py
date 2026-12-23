"""CLI: 讀取 JSON 後端資料, 呼叫 render_report 輸出 Markdown 到 stdout.

使用方式:
    python -m harness2.cli.backend_report <file.json>
"""

import argparse
import json
import sys


from ..mesh.backend_report import ReportError, render_report


# ── 重複鍵偵測 ───────────────────────────────────────────────

class DuplicateKeyError(ValueError):
    """在 JSON 物件中發現重複鍵."""


def _reject_duplicate_pairs(pairs):
    """object_pairs_hook: 發現重複鍵時拋出 DuplicateKeyError."""
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise DuplicateKeyError(f"JSON 物件包含重複鍵: {key!r}")
        seen[key] = value
    return seen


# ── 主程式 ───────────────────────────────────────────────────

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="harness2.cli.backend_report",
        description="讀取 JSON 後端資料並產生 Markdown 選型報告",
    )
    parser.add_argument("json_file", help="JSON 檔案路徑 (UTF-8)")

    args = parser.parse_args(argv)

    try:
        with open(args.json_file, "r", encoding="utf-8") as fh:
            raw = json.load(fh, object_pairs_hook=_reject_duplicate_pairs)
    except FileNotFoundError as exc:
        print(f"檔案不存在: {exc}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        print(f"權限不足: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"I/O 錯誤: {exc}", file=sys.stderr)
        return 2
    except UnicodeDecodeError as exc:
        print(f"編碼錯誤 (需 UTF-8): {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"JSON 解析錯誤: {exc}", file=sys.stderr)
        return 2
    except DuplicateKeyError as exc:
        print(f"JSON 錯誤: {exc}", file=sys.stderr)
        return 2
    except RecursionError:
        print("JSON nesting is too deep", file=sys.stderr)
        return 2

    try:
        report = render_report(raw)
    except ReportError as exc:
        print(f"報告驗證錯誤: {exc}", file=sys.stderr)
        return 2

    sys.stdout.write(report)
    return 0


# ── entry-point (供 python -m 使用) ──────────────────────────

if __name__ == "__main__":
    sys.exit(main())

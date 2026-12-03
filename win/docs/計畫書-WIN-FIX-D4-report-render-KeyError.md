一般

### 計畫書：D-4 report.render 在 k=1 遇到非 agg/seq 模式會 KeyError

**版本**: v0.2.0（第 1 輪審查 FAIL，已改；待重審）
**日期**: 2026-12-03
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-4；`win/tests/test_core_judge_report.py::test_render_unknown_mode_at_k1`（現為 xfail strict）。
## 老闆原話
「D-4 report.render」

## 問題
`win/harness2/core/report.py` 的 `render()`：k=1 有兩筆有分數的摘要就當成 agg+seq，直接讀 `at1["agg"]`、`at1["seq"]`。兩筆是別的模式名（例如 agg+foo）就 KeyError，整份報告印不出來。

## 做法（最小）
把條件 `if len(at1) == 2:` 改成 `if set(at1) == {"agg", "seq"}:`（維持原本「恰好兩筆」，只多要求是 agg+seq；第 1 輪審查指出只檢查兩鍵存在會讓 agg+seq+foo 多出 NOTE）。NOTE 區塊內容不動。agg+seq 的行為與輸出完全不變。

## 範圍外
不改其他警告區塊、不改 `Summary`、不動 macOS 目錄、不推 main。

## 原子任務
### 任務 1：修 render 並轉正測試
- 改哪裡：`win/harness2/core/report.py`（1 行）、`win/tests/test_core_judge_report.py`
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 缺陷 | k=1：agg + foo 兩筆有分數 | 不丟例外；輸出不含 `NOTE  at k=1` | 移除該測試 xfail 標記，加 `assert "NOTE" not in out` |
| 1-2 | 不退步 | k=1：agg + seq | 仍含 NOTE 與 noise floor 差距 | 既有測試維持通過 |
| 1-2b | 不擴大 | k=1：agg + seq + foo 三筆有分數 | 不丟例外；輸出不含 `NOTE  at k=1`（同修前） | 新增測試 `test_render_three_modes_at_k1_no_note` |
| 1-3 | 全量 | 全部測試 | 324 passed, 7 xfailed（xfail 轉正 +1、新增 1 測試 +1） | 在 `win/` 執行 `PYTHONPATH=C:/Users/GauJei/AppData/Local/Programs/Python/Python312/Lib/site-packages python -m pytest tests -q`；算式：原 322 passed + 8 xfailed → xfail 轉正 323/7 → 再加 1 新測試 324/7 |
| 1-4 | 範圍 | diff | 只動上述 2 個檔；`harness2` 只動 report.py 1 行；無 `shell=True` | `git diff --stat` |

## 流程
計畫審查 → 老闆確認 → Codex luna 施工 → 我驗收 → 獨立審查（terra 以上）→ 合 develop → 老闆授權才推送。

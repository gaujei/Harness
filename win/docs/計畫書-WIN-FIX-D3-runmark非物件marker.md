一般

### 計畫書：D-3 runmark 遇到非物件的 marker 會 AttributeError

**版本**: v0.2.0（第 1 輪審查 FAIL：補漏項；待重審）
**日期**: 2026-12-03
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-3；`win/tests/test_core_ledger_runmark.py::test_is_complete_non_dict_marker`（3 個參數，現為 xfail strict）。
## 老闆原話
「依顺序做」（D-1 保留、D-2 結案，輪到 D-3）

## 目的
壞掉的 marker 檔不讓流程崩潰，視為「未完成」。

## 問題
marker 檔內容若是合法 JSON 但不是物件（例如 `[1]`、`"x"`、`123`），`read_mark` 照原樣回傳，`is_complete` 與 `why_not` 接著呼叫 `m.get(...)` 就丟 AttributeError。marker 損壞時應判成「未完成」，不該讓整個流程崩潰。

## 做法（最小）
`win/harness2/core/runmark.py` 的 `read_mark`：解析後若結果不是 `dict` 就回 `None`（與檔案不存在、JSON 壞掉同樣處理）。`is_complete`、`why_not` 本來就處理 `None`，不用改。`read_mark` 在 `harness2` 只被這兩處使用；另 `win/tests/conftest.py` 的 `sample_runmark` fixture 也用它，回傳的本來就是 dict，不受影響（全量測試會驗）。

## 範圍外
不改 marker 格式、不改 `mark_complete`、不動 macOS、不推 main。

## 原子任務
### 任務 1：`read_mark` 擋非物件並轉正測試
- 改哪裡：`win/harness2/core/runmark.py`（`read_mark` 約 3 行）、`win/tests/test_core_ledger_runmark.py`（移除該測試的 xfail 標記）
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 缺陷 | marker 內容 `[1]`、`"x"`、`123` | `is_complete` 回 False；`why_not` 回字串，不丟例外 | 移除 `test_is_complete_non_dict_marker` 的 xfail |
| 1-2 | 不退步 | 正常 marker、空陣列 `[]`、壞 JSON、無檔案 | 行為同修前 | 既有 runmark 測試全過，含 `test_is_complete_empty_array_marker` 與其他 is_complete／why_not 測試，及 `test_conftest_fixtures.py::test_sample_runmark_is_complete_marker` |
| 1-3 | 全量 | 全部測試 | 327 passed, 4 xfailed（原 324/7，3 個參數轉正） | 在 `win/` 執行 `PYTHONPATH=C:/Users/GauJei/AppData/Local/Programs/Python/Python312/Lib/site-packages python -m pytest tests -q` |
| 1-4 | 範圍 | diff | 只動上述 2 個檔；無 `shell=True` | `git diff --stat` |

## 審查
計畫審查與成果審查都由 Codex 獨立審查員（terra 以上，不是作者）執行，結果寫在 commit 與回報。

## 流程
計畫審查 → 老闆確認 → Codex luna 施工 → 我驗收 → 獨立審查（terra 以上）→ 合 develop → 老闆授權才推送。

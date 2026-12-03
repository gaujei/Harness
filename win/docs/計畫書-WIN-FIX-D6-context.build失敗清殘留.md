一般

### 計畫書：D-6 context.build 丟錯時沒清掉已複製的檔案

**版本**: v0.1.0（待獨立審查）
**日期**: 2026-12-04
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-6；`win/tests/test_core_context.py::test_context_build_marker_leaves_no_copy`（現為 xfail strict）。
## 老闆原話
「继续做 D-6」

## 目的
`build` 失敗時，不留下半成品證據目錄，尤其不留下被「評分者 marker 警報」擋下的那個檔案。

## 問題
`win/harness2/core/context.py` 的 `build()` 先把 harness 檔複製進 `dest`，最後才跑 `assert_no_grader_verdicts(dest)` 等檢查。檢查丟錯時，含 marker 的檔案已在 `dest/harness/` 裡，沒人清。呼叫端（`recursion.py:184`、`selection.py:427`）把錯誤記成階段失敗，不會再用這個 `dest`，但磁碟上殘留了該被拒絕的內容，之後可能被別的流程讀到。

## 做法（最小）
把現有 `build` 改名為 `_build`（內容不動），新增同簽名的 `build`：呼叫 `_build`，若丟出任何例外，先 `shutil.rmtree(dest, ignore_errors=True)` 再原樣重新丟出。成功時行為完全不變；`build` 開頭本來就會清掉既有 `dest`。公開簽名、docstring 不變（docstring 留在新的 `build`）。

## 範圍外
不改 `assert_*` 檢查本身、不改 `_write_rollout` 等輔助函式、不動 macOS、不推 main。

## 原子任務
### 任務 1：失敗時清掉 dest 並轉正測試
- 改哪裡：`win/harness2/core/context.py`（包一層 `build`）、`win/tests/test_core_context.py`（移除該 xfail；新增 `test_context_build_cleans_dest_on_other_error`：讓 build 因「沒有任何 rollout 能渲染」的 RuntimeError 失敗，驗證例外照丟且 `dest` 不存在）
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 缺陷 | harness 內含評分者 marker | 仍丟 ValueError；`dest/harness/SKILL.md` 不存在 | 移除 `test_context_build_marker_leaves_no_copy` 的 xfail |
| 1-2 | 新增 | build 因其他錯誤（RuntimeError）失敗 | 例外照丟；`dest` 整個不存在 | `test_context_build_cleans_dest_on_other_error` |
| 1-3 | 不退步 | build 成功 | 回傳的 ContextTree 與檔案同修前；既有 context 測試全過 | 既有測試 |
| 1-4 | 全量 | 全部測試 | 332 passed, 2 xfailed（原 330/3：xfail 轉正 +1、新增 +1） | 在 `win/` 執行 `PYTHONPATH=C:/Users/GauJei/AppData/Local/Programs/Python/Python312/Lib/site-packages python -m pytest tests -q` |
| 1-5 | 範圍 | diff | 只動上述 2 個檔；無 `shell=True` | `git diff --stat` |

## 審查
計畫審查與成果審查都由 Codex 獨立審查員（terra 以上，不是作者）執行。

## 流程
計畫審查 → 老闆確認 → Codex luna 施工（預期 15 分鐘，硬上限 30 分鐘）→ 我驗收 → 獨立審查 → 合 develop → 老闆授權才推送。

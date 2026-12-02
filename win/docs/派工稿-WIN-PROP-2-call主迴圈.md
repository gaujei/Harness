一般

# 派工稿：WIN-PROP 任務 2 `call()` 主迴圈（後端可注入）

狀態：**定案並開工。** 老闆 2026-12-03：「任務 2 作者 luna、同分支，照建議開工」。
依據：`win/docs/計畫書-WIN-PROP-Proposer.call補實作.md` v0.2.0 任務 2；前置任務 1 完成（commit 3f014e1）。

## 一句話
把 `Proposer.call()` 從 `NotImplementedError` 改成上游的「查快取 → 重試迴圈 → 呼叫後端 → 收割 → 稽核」，後端與 sleep 可注入，測試全用假後端。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-PROP |
| 任務 | 任務 2：`call()` 主迴圈 |
| 難易 | D3 |
| 作者（工人） | luna（第 1 輪沒過升 sol） |
| 審查 | 任務 1～4 全完成後派 |
| 分支 | `feat/win-prop`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼（照計畫書任務 2 原文）
照上游 `call()`：先 `_call_fingerprint` 查 `_cached`（`require_workspace=bool(harvest)`）；`tries=max(1, attempts 或 max_attempts)`；每次 `tempfile.mkdtemp(prefix="harness2-prop-")`，有 `context_dir` 且是目錄就 copytree 到 `tmp/context`；在 `_SEM` 下依 `spec.kind` 呼叫 `self._claude_cli` 或 `self._opencode`（**這兩個仍是 stub，不要在本任務實作**；測試用 monkeypatch 換成假函式）；空回覆記 `last` 繼續；成功建 Reply（ok、cost 累計、wall_s、attempts、channel）、有 `harvest` 就 `_harvest`，沒收到就 `_drop_workspace`；`_write_audit`；append `_calls`；`TimeoutExpired` 記 `timeout after {wall}s`；其他例外記 `類名: 訊息`；用完次數建失敗 Reply、寫稽核、raise `ProposerError(attempts=tries, cost_usd=spent)`；`finally` 一律 `rmtree(tmp)`。重試間隔 `sleep(10*(attempt-1))` 改走 `self._sleep`（dataclass 欄位，預設 `time.sleep`，`field(default=time.sleep, repr=False, compare=False)`）。刪掉舊測試 `test_proposer_call_raises_not_implemented`。
- 大概改哪裡：win/harness2/core/proposer.py、win/tests/test_core_proposer.py

## 審核標準（計畫書任務 2，10 列，測試名一字不差）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | 假後端第一次回 ("hi", 0.01, "") | Reply.ok、text=hi、attempts=1、cost 0.01、`_calls` 長度 1 | 測試 test_call_success_first_try |
| 2-2 | 正常 | 快取有命中 | 不呼叫後端，回 cached Reply | 測試 test_call_uses_cache |
| 2-3 | 異常 | 前兩次回空、第三次成功，attempts=3 | 成功，attempts=3，`_sleep` 被叫 2 次，參數 10、20 | 測試 test_call_retries_then_succeeds |
| 2-4 | 異常 | 每次丟 `TimeoutExpired`，attempts=2 | ProposerError 含 `timeout after`，attempts=2；失敗稽核 meta `ok=false` | 測試 test_call_timeout_raises |
| 2-5 | 異常 | 假後端丟 ValueError | ProposerError 訊息含 `ValueError` | 測試 test_call_generic_exception_recorded |
| 2-6 | 正常 | `harvest="context/harness"`，假後端在 tmp 寫出該目錄 | Reply.workspace 在 audit_dir 下的 `.workspace`，內容相同 | 測試 test_call_harvest |
| 2-7 | 異常 | `harvest` 指定但後端沒寫出目錄 | Reply.ok、workspace None；舊 `.workspace` 被刪 | 測試 test_call_harvest_missing_drops_stale |
| 2-8 | 正常 | 任何結果 | `harness2-prop-*` 暫存目錄都不存在 | 測試 test_call_cleans_tmpdir |
| 2-9 | 正常 | 給 `context_dir` | 後端收到的 cwd 下有 `context/` 且檔案一致 | 測試 test_call_copies_context |
| 2-10 | 攻擊 | `context_dir` 指到不存在路徑或是檔案 | 不複製、不丟例外，後端照常被叫 | 測試 test_call_bad_context_dir_ignored |

## 共同驗收
- `cd win && python -m pytest tests -q`：全過，案例數 ≥ 176 − 1 + 10 = 185。
- 守門：本任務先加 autouse 夾具 `test_guard_no_real_cli`（monkeypatch `shutil.which` 對 claude／bun／opencode 回假路徑），計畫書共同驗收要求。
- 不呼叫真 CLI、不裝套件、不碰 macOS／上游／main、不推送、不 stash。

## 完成定義
- 10 列全過，附 pytest 輸出。改檔只在清單內。
- 提交到 `feat/win-prop`，訊息開頭 `WIN-PROP-2:`，署名 Claude Haiku 5.5。**不推送。**

## 輪次紀錄
- 第 1 輪（luna，commit 6ab7e28）：10 列全過，185 測試（整合窗重跑），剩餘 stub 只有 _claude_cli、_opencode。→ 完成，待任務 1～4 合審。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

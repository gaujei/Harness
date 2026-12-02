一般

# 派工稿：WIN-TEST 任務 7 run_parallel 端到端（假 adapter、假 Proposer）

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 7。前置：任務 1～6 已完成。

## 一句話
新增 `tests/test_core_recursion_parallel.py`，用假 adapter、假 `Proposer`、`mock_substrate`，跑 `run_parallel` 的完整流程（INV＋DOM 候選、k 個獨立 composition、rollouts、ledger）。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 7：run_parallel 端到端（假 adapter、假 Proposer） |
| 難易 | D3 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_recursion_parallel.py`，用假 adapter、假 `Proposer`、`mock_substrate`，跑 `run_parallel` 的完整流程（INV＋DOM 候選、k 個獨立 composition、rollouts、ledger）。
- **先讀老闆規定總表全文再動手**：`D:\workspace\AgentContinuity\git\docs\worker\老闆規定總表.md`（規定「不讀不得動手」）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_recursion_parallel.py（重用 fixtures/fake_adapter.py）

## 審核標準（計畫書任務 7，9 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 7-1 | 正常 | k=1，所有假 session 都回有效 tree 編輯 | `ModeResult.ok`；`finals==["agg1"]`；`ledger.assert_identity()` 通過（R=4、P=3） | 測試 test_parallel_k1_budget_identity |
| 7-2 | 正常 | k=2，同上 | `finals==["agg1","agg2"]`；R=8、P=6；ledger 內無重複 label；每個 final 都有 `rollouts[label]` | 測試 test_parallel_k2_budget_identity |
| 7-3 | 異常 | 假 prop 對 INV 的某個 session 丟 `ProposerError` | 該 stage `fell_back=True`、tree 用 base；整體仍有 finals、ledger 恆等式仍成立；`ModeResult.fell_back` 列出該 label | 測試 test_parallel_stage_error_falls_back |
| 7-4 | 異常 | 假 adapter 的 `execute` 對某 final 的 rollout 丟例外 | 該 rollout `ok=False` 被記錄；`run_parallel` 不丟例外；ledger 仍記滿 R | 測試 test_parallel_rollout_failure_recorded |
| 7-5 | 異常 | 假 prop 回的 tree 驗證失敗（保留名稱 script） | 該 stage 退回 base，`error` 有原因，不把壞 tree 寫進結果 | 測試 test_parallel_invalid_tree_rejected |
| 7-6 | 攻擊 | 假 prop 的 INV 編輯含 grader marker（分別放在檔名與檔案內文各一次）（檔名那一次的路徑必須落在可編輯面內，例如 `skills/deterministic_eval_summary/SKILL.md`，以假 surface 的 skill_dir 為準；放在根目錄會先被 `read_tree` 當成「off the editable surface」拒絕，走另一條錯誤路徑，不是在測 grader-marker 檢查） | (a) 一般測試：該 stage 本身退回 base、`fell_back=True`、不把含 marker 的 tree 當結果。(b) **現況（讀程式確認，須先實測）：該 stage 的 `error` 用 `{m!r}` 原文夾帶 marker，經 `decisions={label: stage.notes or stage.error}` 寫進後續 composition 的證據目錄，被 `assert_no_grader_verdicts` 擋下，後續 composition 全部變成 `could not build evidence`**。斷言應有行為「壞提案只讓自己退回，後續 composition 不受影響」，xfail strict（DEFECT） | 測試 test_parallel_grader_marker_stage_falls_back 與 test_parallel_grader_marker_does_not_poison_followups（DEFECT） |
| 7-7 | 正常 | 呼叫兩次，第二次沿用快取（假 prop 回 `Reply(cached=True, cost_usd=0)`） | 第二次 `Stage.cached=True`、`Stage.usd` 等於假 Reply 的 cost（本列用 0；程式不會自行歸零）；ledger 仍符合恆等式 | 測試 test_parallel_cached_sessions_counted |
| 7-8 | 邊界 | `propose_workers=1`、`rollout_workers=1` 與預設 4 | 兩者的 finals 與 ledger label 順序相同 | 測試 test_parallel_width_independent_result |
| 7-9 | 特徵 | k=0 | **現況（須先實測）：`ThreadPoolExecutor(max_workers=0)` 丟 `ValueError`**。釘住現況（`pytest.raises(ValueError)`），卡片標註為「無效輸入的現況行為」，不算缺陷 | 測試 test_parallel_k_zero_current_behavior |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 283 + 9 = 292。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 9 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-7:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者等級 luna
- [x] 開工令：老闆 2026-12-03「開工」

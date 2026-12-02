一般

# 派工稿：WIN-TEST 任務 8 run_sequential 端到端（假 adapter、假 Proposer）

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 8。前置：任務 1～7 已完成。

## 一句話
新增 `tests/test_core_recursion_sequential.py`，跑 `run_sequential`（c1..ck 逐步累積，每步用上一步的 harness），驗證 ledger 恆等式與逐步行為。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 8：run_sequential 端到端（假 adapter、假 Proposer） |
| 難易 | D3 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_recursion_sequential.py`，跑 `run_sequential`（c1..ck 逐步累積，每步用上一步的 harness），驗證 ledger 恆等式與逐步行為。
- **先讀老闆規定總表全文再動手**：`D:\workspace\AgentContinuity\git\docs\worker\老闆規定總表.md`（規定「不讀不得動手」）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_recursion_sequential.py

## 審核標準（計畫書任務 8，8 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 8-1 | 正常 | k=1 | `finals==["c1"]`；R=4、P=3；INV、DOM、composition 各一次 | 測試 test_sequential_k1_budget_identity |
| 8-2 | 正常 | k=3 | `finals==["c1","c2","c3"]`；R=12、P=9；ledger 無重複 label | 測試 test_sequential_k3_budget_identity |
| 8-3 | 正常 | k=2，記錄每個 session 收到的 context | c2 的 session 看見 c1 的結果（decisions 或 pool 內有 c1），c1 的 session 看不到 c2 | 測試 test_sequential_each_step_sees_previous |
| 8-4 | 異常 | 第 2 步的 session 丟 `ProposerError`；測試要先讓 c1 的 tree 與 base 不同 | 該 stage 的 tree 等於 **c1 的 tree 且不等於 base**（退回上一步，不是 base）；後續步驟照常；`fell_back` 列出；ledger 恆等式成立 | 測試 test_sequential_stage_error_falls_back_to_previous |
| 8-5 | 異常 | 某步 rollout 的 adapter.execute 丟例外 | 記錄在該 rollout（`ok=False`），不丟例外；後續步驟仍執行；rollout 失敗不會設 `execution_failed`，所以 `ModeResult.ok` 仍為 True | 測試 test_sequential_rollout_failure_recorded |
| 8-6 | 攻擊 | 假 prop 的編輯含 grader marker（檔名與內文各一次）、或保留名稱 script（檔名那一次的路徑必須落在可編輯面內，例如 `skills/deterministic_eval_summary/SKILL.md`，以假 surface 的 skill_dir 為準；放在根目錄會先被 `read_tree` 當成「off the editable surface」拒絕，走另一條錯誤路徑，不是在測 grader-marker 檢查） | (a) 一般測試：該 stage 退回、含 marker 的 tree 不成為結果。(b) 與 7-6(b) 相同機制，須先實測；若同樣讓後續步驟的證據建不起來，則為同一缺陷，寫 xfail strict（DEFECT），卡片與 7-6 併列 | 測試 test_sequential_bad_edit_stage_falls_back 與 test_sequential_grader_marker_does_not_poison_followups（DEFECT） |
| 8-7 | 邊界 | k=0，`base=[]` | 不丟例外，`finals==[]`，`ok is False` | 測試 test_sequential_k_zero_empty_base |
| 8-8 | 異常 | k=0，但 `base` 非空 | 因 `assert_identity` 要求 R=0、P=0，丟 `BudgetError`（先實測；釘住現況） | 測試 test_sequential_k_zero_nonempty_base_budget_error |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 293 + 8 = 301。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 8 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-8:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者等級 luna
- [x] 開工令：老闆 2026-12-03「開工」

一般

# 派工稿：WIN-TEST 任務 6 recursion 輔助函式與資料類別測試

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 6。前置：任務 1～5 已完成。

## 一句話
新增 `tests/test_core_recursion_helpers.py`，覆蓋 `core/recursion.py` 的 `Stage`、`ModeResult`、`_accept_tree`、`_roll`、`_roll_many`、`_record_sessions`、`run_mode` 分派。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 6：recursion 輔助函式與資料類別測試 |
| 難易 | D3 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_recursion_helpers.py`，覆蓋 `core/recursion.py` 的 `Stage`、`ModeResult`、`_accept_tree`、`_roll`、`_roll_many`、`_record_sessions`、`run_mode` 分派。
- **先讀老闆規定總表全文再動手**：`D:\workspace\AgentContinuity\git\docs\worker\老闆規定總表.md`（規定「不讀不得動手」）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_recursion_helpers.py

## 審核標準（計畫書任務 6，10 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 6-1 | 正常 | `ModeResult` 有 finals、無 errors、stage 都成功；再分別：無 finals、有 errors、某 stage `execution_failed` | `ok` 依序 True、False、False、False；`fell_back` 只列 `fell_back=True` 的 label；`to_dict()` 含 `finals`、`stages`、`ledger`（有 ledger 時）且 stage 的 `error` 截斷在 400 字元內 | 測試 test_mode_result_ok_and_to_dict |
| 6-2 | 正常 | `_accept_tree`：新 tree 與 fallback 相同；有新增檔 | 依序回 `(kept_base=True, "")`、`(False, "")` | 測試 test_accept_tree_kept_base_flag |
| 6-3 | 異常 | `_accept_tree`：新 tree 驗證失敗（例如保留名稱的 script）；adapter.validate_tree 丟 `ValueError`；tree 內含 grader marker | 回非空的錯誤字串，不丟例外 | 測試 test_accept_tree_rejections |
| 6-4 | 正常 | `_roll` 用假 adapter：`execute` 回存在的目錄、`delivered` 為 True | 回 `RunView(ok=True, delivered=True)`；`ledger` 多一筆 rollout；`tree` 有給時寫出 `work_dir/harnesses/<label>`；`tree=None` 時 `harness_dir` 為 None | 測試 test_roll_success_records_rollout |
| 6-5 | 異常 | `_roll`：`execute` 丟例外；回不存在的目錄 | 兩者都不丟例外：`ok=False`、`delivered=False`、`error` 含 `RuntimeError` 或 `missing run directory`；`record=True` 時 ledger 仍記一筆 | 測試 test_roll_failures_are_recorded_not_raised |
| 6-6 | 正常 | `_roll_many` 4 個 item，`width=4` 與 `width=1` | 兩種寬度的結果字典相同；ledger 的 rollout label 順序都等於輸入順序（併發也一樣） | 測試 test_roll_many_ledger_order_stable |
| 6-7 | 邊界 | `_roll_many` 空 items；`width=0` | 空 items 回 `{}`；`width=0` 視為 1，不丟例外 | 測試 test_roll_many_empty_and_zero_width |
| 6-8 | 正常 | `_record_sessions` 兩個 stage（一個 cached、attempts=2） | ledger 的 session label 順序同 stage 順序，`attempts`、`cached` 被帶入 | 測試 test_record_sessions_order |
| 6-9 | 異常 | `run_mode("agg"…)`、`run_mode("seq"…)`、`run_mode("zzz"…)` | 前兩者分派到 `run_parallel`／`run_sequential`（monkeypatch 記錄呼叫）；未知 mode 丟 `ValueError`（recursion.py 的 `run_mode` 現況，直接釘住） | 測試 test_run_mode_dispatch |
| 6-10 | 攻擊 | `_roll` 的 `label` 為含反斜線的 `..\x`（僅 Windows）與 `../x`，且 `tree` 非 None | 斷言應有行為「`work_dir/harnesses/` 之外沒有任何新檔」。注意：label 是內部產生（`inv1`、`agg1`），**不是外部輸入，屬「加固期望」而非回歸**，卡片要標註；反斜線版 xfail strict（DEFECT）＋ skipif 非 win32；斜線版 `../x` 在所有作業系統都會落到 `work_dir/x`（`work_dir/harnesses/../x`），直接 xfail strict（DEFECT），不需 skipif | 測試 test_roll_label_cannot_escape_workdir（DEFECT，加固） |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 272 + 10 = 282。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 10 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-6:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者等級 luna
- [x] 開工令：老闆 2026-12-03「開工」

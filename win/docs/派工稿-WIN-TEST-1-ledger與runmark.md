一般

# 派工稿：WIN-TEST 任務 1 ledger 與 runmark 測試

狀態：**定案並開工。** 老闆 2026-12-03：「照建議開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 1。

## 一句話
替 `core/ledger.py`（預算恆等式）與 `core/runmark.py`（完成標記與指紋）補 14 列測試。只加測試，不改正式程式。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 1：ledger 與 runmark 測試 |
| 難易 | D2 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | 從 `develop` 切 `feat/win-test`，8 個任務共用，每任務一個 commit；合回 `develop`；不碰 `main` |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `win/tests/test_core_ledger_runmark.py`，覆蓋 `win/harness2/core/ledger.py` 與 `win/harness2/core/runmark.py`。先讀這兩個正式檔，再照下面 14 列寫測試；`win/tests/conftest.py` 已有 `sample_runmark`、`sample_ledger_entry` 夾具，可用。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）。
- 暫存一律用 `tmp_path`；測試名與下表「怎麼驗」一字不差。
- **已知缺陷的寫法**：1-13 現況實測會丟 `AttributeError`。斷言寫「應有行為：回 False、不丟例外」，標 `@pytest.mark.xfail(strict=True, reason="DEFECT: ...")`。`[]` 一例是一般測試（回 False）。寫之前先用一行 Python 自己確認現況。
- 大概改哪裡：win/tests/test_core_ledger_runmark.py

## 審核標準（計畫書任務 1，14 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | k=2，8 個不同 label 的 rollout、6 個不同 label 的 session | `assert_identity()` 不丟例外；`R==8`、`P==6`；`expected_rollouts(3)==12`、`expected_sessions(3)==9` | 測試 test_ledger_identity_holds |
| 1-2 | 異常 | k=2，只記 7 個 rollout | 丟 `BudgetError`，訊息含 `R=7 (want 8)` | 測試 test_ledger_identity_short_rollouts |
| 1-3 | 異常 | k=2，8 個 rollout 但兩個 label 相同 | 丟 `BudgetError`，訊息含 `DUPLICATE labels`（重複先於計數檢查） | 測試 test_ledger_identity_duplicate_label |
| 1-4 | 正常 | rollout 0.1 與 0.2、session 0.05 | `usd==0.35`、`rollout_usd==0.3`、`session_usd==0.05`（四捨五入到 6 位，無浮點尾巴） | 測試 test_ledger_usd_split_rounding |
| 1-5 | 正常 | 兩個 session 的 attempts 分別 1、3，一個 cached | `to_dict()` 的 `session_attempts==4`、`expected_R==4k`、`expected_P==3k`、`rollouts`／`sessions` 標籤清單正確 | 測試 test_ledger_to_dict_fields |
| 1-6 | 邊界 | k=0 的空 ledger | `assert_identity()` 通過 | 測試 test_ledger_k_zero_empty |
| 1-7 | 正常 | `fingerprint(None)`、不存在的目錄、同內容兩目錄 | 分別回 `"base"`、`"absent"`、相同的 16 字元值 | 測試 test_fingerprint_base_absent_stable |
| 1-8 | 正常 | 目錄含 `__pycache__/x.pyc`、`.DS_Store`、`.adapt_complete` | 這些不影響指紋；改任一正式檔內容或檔名則指紋改變 | 測試 test_fingerprint_ignores_byproducts_detects_change |
| 1-9 | 正常 | `mark_complete` 後 `read_mark` | `version==1`、`run_id`、`harness`＝該目錄指紋，`extra` 欄位併入；目錄裡沒有殘留 `.tmp` 檔 | 測試 test_mark_roundtrip_atomic |
| 1-10 | 正常 | 同 harness 的 `is_complete`；改 harness 後；`match_harness=False` | 依序 True、False、True | 測試 test_is_complete_harness_match |
| 1-11 | 正常 | 標記帶 inputs；`inputs` 相同、不同、`None`；舊標記（無 inputs 欄位）搭配任意 inputs | 依序 True、False、True；舊標記 True | 測試 test_is_complete_inputs_rules |
| 1-12 | 異常 | 沒有標記、標記不是合法 JSON、`version` 不是 1 | `read_mark` 回 None 或 `is_complete` 為 False，不丟例外；`why_not` 文字分別含 `.adapt_complete`、`marker version`、`reusable`（相符時） | 測試 test_is_complete_missing_corrupt_version |
| 1-13 | 攻擊 | 標記檔內容是合法 JSON 但非物件：`[1]`、`"x"`、`123`（`[]` 另測，回 False） | **現況實測：`is_complete` 與 `why_not` 都丟 `AttributeError`**。測試斷言應有行為「回 False、不丟例外」，標 xfail strict（DEFECT）；`[]` 一例為一般測試 | 測試 test_is_complete_non_dict_marker（DEFECT）與 test_is_complete_empty_array_marker |
| 1-14 | 正常 | `inputs_fingerprint`：同 prompt 同檔案；改 prompt；改檔案內容；`files_dir=None` | 依序相同、不同、不同、穩定不丟例外 | 測試 test_inputs_fingerprint_sensitivity |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 204 + 14 = 218。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 14 列全過（1-13 為預期失敗），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-1:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷（1-13）與任何與上游不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者 luna、分支 `feat/win-test` 共用、開工令（老闆 2026-12-03「照建議開工」）

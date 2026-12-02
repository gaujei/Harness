一般

# 派工稿：WIN-TEST 任務 5 selection 測試

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 5。前置：任務 1～4 已完成。

## 一句話
新增 `tests/test_core_selection.py`，覆蓋 `core/selection.py`。`Proposer` 用假物件（`call()` 回傳預先設定的 `Reply` 或丟 `ProposerError`），adapter 用任務 4 的 `fixtures/fake_adapter.py`。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 5：selection 測試 |
| 難易 | D3 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_selection.py`，覆蓋 `core/selection.py`。`Proposer` 用假物件（`call()` 回傳預先設定的 `Reply` 或丟 `ProposerError`），adapter 用任務 4 的 `fixtures/fake_adapter.py`。
- **先讀老闆規定總表全文再動手**：`D:\workspace\AgentContinuity\git\docs\worker\老闆規定總表.md`（規定「不讀不得動手」）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_selection.py

## 審核標準（計畫書任務 5，12 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 5-1 | 正常 | `_anon_id(0,25,26,27)`；`assign_ids` 同輸入跑兩次、換 mode | `A`、`Z`、`AA`、`AB`；同輸入結果完全相同；換 mode 後映射可不同；映射的值恰為輸入 label 集合 | 測試 test_anon_ids_and_assign_ids_stable |
| 5-2 | 正常 | `order_graded_first`；`selection_pool` 的 agg k=2、seq k=2、缺一個 label | 已評分者在前、相對順序不變、不丟棄；agg 回 `agg1,agg2`、seq 回 `c1,c2`，不含 base；缺的 label 略過 | 測試 test_order_and_pool_construction |
| 5-3 | 正常 | `run_selection`，假 prop 回含 choice 區塊選 `A` 與 `<why>reason</why>` 的文字 | `ok=True`、`chosen_label==id_map["A"]`、`chosen_run_id` 正確、`why=="reason"`、`usd` 累加；`work_dir/selection/<mode><k>/selection.json` 存在且含 `chosen_run_dir` | 測試 test_run_selection_happy_path |
| 5-4 | 異常 | 假 prop 回沒有 choice 區塊的文字；回不在 id_map 的 id；丟 `ProposerError`（帶 `cost_usd`） | 三種都不丟例外，`fallback=True`、`error` 有原因。選擇規則（`_fallback`）：池裡有 base 標籤就選字典序最小的 base（與 `pool_kind` 無關）；否則 `pool_kind="finals"` 選標籤字典序最小的（`agg1<agg10<agg2`；這一支的測試池內**不放 base 標籤**，才驗得到字典序分支）；ProposerError 的 `cost_usd` 併入 `usd` | 測試 test_run_selection_fallbacks |
| 5-5 | 特徵 | 同 5-4 的任一 fallback 成功案例，再交給 `judge_selections` | **現況：fallback 成功後 `ok` 仍為 False**（只有 try 內成功才設 True），因此 `judge_selections` 會把它當「selection did not complete successfully」略過、不評分。釘住 `ok is False` 與被略過；卡片標註是否為預期設計，請老闆判斷（與上游一致，不是 win 獨有） | 測試 test_run_selection_fallback_ok_false_and_not_judged |
| 5-6 | 異常 | `mixed` 模式但池中沒有 base 且選擇失敗 | 回 `ok=False`，`error` 含 `no delivered base artifact` | 測試 test_run_selection_no_base_no_fallback |
| 5-7 | 異常 | 所有候選都沒有產出 artifact（空池） | 回 `error=="no candidate produced an artifact"`，不呼叫 prop | 測試 test_run_selection_empty_pool |
| 5-8 | 攻擊 | 候選的 deliverable 內容含 grader marker | `run_selection` 在呼叫 prop 前就丟 `ValueError`，prop 一次都沒被呼叫 | 測試 test_run_selection_blocks_grader_verdicts |
| 5-9 | 攻擊 | 假 prop 回的 choice 文字逐一為（參數化）：前後有空白與換行的 `A`、單行 choice 區塊選 `A`、小寫 `a`、`../x`、`A` 後面再跟 `B` | 現況實測：前兩者**選中 A**（`ok=True`，正則會吃掉前後空白與換行）；小寫 `a` 因不在 id_map 走 fallback；`../x` 與 `A` 加 `B` 兩行正則不匹配、走 fallback；全部不丟例外 | 測試 test_run_selection_choice_text_variants |
| 5-10 | 正常 | `trivial_selection` 一個 final | `trivial=True`、`ok=True`、`chosen_id=="A"`、不呼叫 prop，`selection.json` 同 `run_selection` 的位置與欄位 | 測試 test_trivial_selection_single_final |
| 5-11 | 異常 | `trivial_selection` 給 2 個候選；給 0 個 | 依序丟 `ValueError`；`ok=False` 且 `error` 含 `no candidate` | 測試 test_trivial_selection_bad_counts |
| 5-12 | 正常 | `reflect_adoption`，假 prop 回含 `<experience>`、`<edits>` 的文字；另測 prop 丟 `ProposerError` 或回沒有 `<experience>` 的文字 | 前者回 dict 含 `cue`／`lesson`／`evidence`，可被 `Library.add` 接受（`has_experience` 為 True）；後兩者不丟例外，回的 dict 使 `has_experience` 為 False | 測試 test_reflect_adoption_parses_and_degrades |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 256 + 12 = 268。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 12 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-5:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者等級 luna
- [x] 開工令：老闆 2026-12-03「開工」

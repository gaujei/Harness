一般

# 派工稿：WIN-TEST 任務 2 judge 與 report 測試

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 2。前置：任務 1～1 已完成。

## 一句話
新增 `tests/test_core_judge_report.py`，覆蓋 `core/judge.py`（評分與寫檔）與 `core/report.py`（彙整與渲染警告）。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 2：judge 與 report 測試 |
| 難易 | D2 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_judge_report.py`，覆蓋 `core/judge.py`（評分與寫檔）與 `core/report.py`（彙整與渲染警告）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_judge_report.py

## 審核標準（計畫書任務 2，14 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | `has_grade` 四組：(0,5)、(None,5)、(3,0)、(3,None) | 依序 True、False、False、False；`Scored.frac` 3/4 為 0.75，未評分為 None | 測試 test_has_grade_and_frac |
| 2-2 | 正常 | 假 adapter.score 回 `{"n_passed":4,"n_criteria":4}` 與 `{"n_passed":3,"n_criteria":4}`，另一個明示 `all_pass` | `judge_one` 的 `all_pass` 依序 True、False、尊重明示值；`raw` 存原始回傳 | 測試 test_judge_one_scores |
| 2-3 | 異常 | adapter.score 丟 `RuntimeError("boom")`；回傳空 dict | `error` 依序為 `RuntimeError: boom`、`judge returned nothing`；皆未評分，不丟例外 | 測試 test_judge_one_failure_and_empty |
| 2-4 | 正常 | `judge_selections` 三筆 ok 的 selection，`parallel=2` | 回 3 筆 `Scored`，label／run_id 對應正確（比對集合，不依賴順序） | 測試 test_judge_selections_parallel |
| 2-5 | 異常 | selection `ok=False`、缺 `chosen_run_dir`、缺 `chosen_label` | 各產生一筆 `error=="selection did not complete successfully"`，不呼叫 adapter | 測試 test_judge_selections_incomplete_skipped |
| 2-6 | 正常 | 舊格式 selection 用 `arm` 欄位、無 `mode` | `Scored.mode` 取自 `arm` | 測試 test_judge_selections_legacy_arm_key |
| 2-7 | 邊界 | 空的 selections | 回 `[]` | 測試 test_judge_selections_empty |
| 2-8 | 正常 | `write` 寫到不存在的父目錄；`raw` 內含 `Path` 物件 | 建出父目錄；JSON 可讀回，含 `frac`、`graded`；`Path` 以字串輸出 | 測試 test_write_creates_dirs_and_serialises |
| 2-9 | 正常 | `summarise` 兩個 mode 的 rows，其中一筆未評分 | 每個 (mode,k) 一個 Summary；`n_ungraded` 正確；`score==round(100*mean(frac),2)`、`all_pass` 百分比正確；`fell_back`、`usd` 由參數注入 | 測試 test_summarise_groups_and_scores |
| 2-10 | 正常 | agg 的 `agg1`、`c1`、`base0`；seq（k=2）的 `c1`、`c3` | 分類依序為 final、candidate、base；seq 的 `c1` 為 final、`c3` 為 candidate | 測試 test_summary_kind_classification |
| 2-11 | 正常 | `Summary.line`：`n=0`、`bench="lab"`、含 ungraded 與 fell_back | 依序含 `no graded task`、`partial`＋`pass`、`ungraded N`＋`fell back N` | 測試 test_summary_line_variants |
| 2-12 | 正常 | `render`：k=1 同時有 agg 與 seq；某 mode `chose_final` ≤ 25% n；`kept_base` ≥ 80% n；`fell_back>0`；兩種 `metric` | 輸出依序含 `NOISE FLOOR`、`WARNING` 的 final 警告、reference output 警告、`fell back to the inherited harness`、`MIXED scoring units`；列依 (k,mode) 排序；有 title 時有 `=` 底線 | 測試 test_render_notes_and_warnings |
| 2-13 | 攻擊 | `render` 的 k=1 summaries 為 `agg` 加 `foo`（非 `seq`）；另測 `Scored.raw` 為非 dict | **現況實測：`render` 丟 `KeyError: 'seq'`**。斷言應有行為「不丟例外」，xfail strict（DEFECT）；`raw` 非 dict 時 `metrics` 為空（一般測試） | 測試 test_render_unknown_mode_at_k1（DEFECT）與 test_summarise_non_dict_raw |
| 2-14 | 邊界 | `summarise([])`、`render([])` | 依序回 `[]`、空字串 | 測試 test_summarise_render_empty |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 221 + 14 = 235。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 14 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-2:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者 luna、開工令（老闆 2026-12-03「開工」）

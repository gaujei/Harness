一般

# 派工稿：WIN-TEST 任務 3 library 測試

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 3。前置：任務 1～2 已完成。

## 一句話
新增 `tests/test_core_library.py`，覆蓋 `core/library.py`（經驗庫）。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 3：library 測試 |
| 難易 | D2 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_library.py`，覆蓋 `core/library.py`（經驗庫）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_library.py

## 審核標準（計畫書任務 3，9 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | `slug("a/b")`、`domain_dir("Foo / Bar")`、`domain_dir` 含反斜線的 `a\b`、`domain_dir("")`、`root_for` 有無 `tag`／`variant` | `a__b`、`Foo__Bar`、`a__b`、`unknown`；`tag` 時路徑 `<base>/<bench>/<tag>`，否則 `k<k>[-variant]` | 測試 test_library_name_helpers |
| 3-2 | 正常 | `has_experience`：三欄皆非空字串；缺一欄；某欄空白；非 dict | True、False、False、False | 測試 test_has_experience |
| 3-3 | 正常 | `Library.add` 一個含 skill 的 tree 與完整 experience；再加第二個 task | 寫出 `harnesses/<slug>/harness/` 與 `EXPERIENCE.md`（含 task 標題、`adopted`、`Transferable lesson`、cue）；`INDEX.md` 列出兩個 entry；`entries()` 排序；`context_dir()` 回目錄；`tree_of` 讀回相同 tree | 測試 test_library_add_and_index |
| 3-4 | 異常 | `add` 的 experience 缺欄位或為 None | 回 None，磁碟上什麼都沒寫（`exists()` 為 False） | 測試 test_library_add_without_experience_noop |
| 3-5 | 攻擊 | `add` 的 tree 內容含 `deterministic_eval_summary`；或 experience／why 文字含 `"pass_rate"` | 丟 `ValueError`，且 `entry_dir` 沒有被建立 | 測試 test_library_add_rejects_grader_verdicts |
| 3-6 | 攻擊 | `add` 的 task_id 為含反斜線的 `..\evil`；僅 Windows 執行 | **現況實測：`entry_dir` 解析到 `<domain>/evil`，逃出 `harnesses/`**。斷言應有行為「仍在 `harnesses/` 之內（`resolve()` 判斷）」，xfail strict（DEFECT）＋ skipif 非 win32 | 測試 test_library_entry_dir_backslash_cannot_escape（DEFECT） |
| 3-7 | 攻擊 | `add` 的 task_id 為 `../evil`（斜線） | `slug` 轉成 `..__evil`，`entry_dir` 在 `harnesses/` 之內（現況安全，一般測試） | 測試 test_library_entry_dir_slash_stays_inside |
| 3-8 | 正常 | `forget` 含未知 task；`retain` 只留指定的 | 未知被忽略；被刪的 entry 消失且 INDEX 重建；`retain` 後只剩指定者 | 測試 test_library_forget_and_retain |
| 3-9 | 邊界 | 空 domain 的 `rebuild_index`、`context_dir()` | INDEX 含 `_(empty`；`context_dir()` 為 None | 測試 test_library_empty_domain |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 236 + 9 = 245。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 9 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-3:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者 luna、開工令（老闆 2026-12-03「開工」）

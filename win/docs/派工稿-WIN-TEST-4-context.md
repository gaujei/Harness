一般

# 派工稿：WIN-TEST 任務 4 context 測試

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-test 共用）。
依據：`win/docs/計畫書-WIN-TEST-core補測試.md` v0.2.1（獨立審查第 2 輪 PASS）任務 4。前置：任務 1～3 已完成。

## 一句話
新增 `tests/test_core_context.py`，覆蓋 `core/context.py`（證據樹與洩漏檢查）。假 adapter 建在 `win/tests/fixtures/fake_adapter.py`（可重用 `make_bench_spec`、`mock_substrate`），之後任務 5、6、7、8 重用。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-TEST（core 補測試） |
| 任務 | 任務 4：context 測試 |
| 難易 | D3 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～8 全完成後派審查員（不是作者、等級不低於作者） |
| 分支 | `feat/win-test`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼
- 新增 `tests/test_core_context.py`，覆蓋 `core/context.py`（證據樹與洩漏檢查）。假 adapter 建在 `win/tests/fixtures/fake_adapter.py`（可重用 `make_bench_spec`、`mock_substrate`），之後任務 5、6、7、8 重用。
- **先讀老闆規定總表全文再動手**：`D:\workspace\AgentContinuity\git\docs\worker\老闆規定總表.md`（規定「不讀不得動手」）。
- 先完整讀被測的正式程式，再照下表寫測試；測試函式名與表格「怎麼驗」一字不差。
- **不改任何正式程式**（`win/harness2/` 下非測試檔一律不動）；暫存一律用 `tmp_path`。
- 寫路徑、例外、現況行為的測試前，先用一行 Python 實測確認現況；實測與表格不符時，不改正式程式，寫成特徵測試或 xfail strict，並在卡片「還有其他」說明。
- 預期失敗寫法：`@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言「應有的正確行為」；依賴 Windows 行為的再加 `skipif(sys.platform != "win32")`。
- 大概改哪裡：win/tests/test_core_context.py、win/tests/fixtures/fake_adapter.py

## 審核標準（計畫書任務 4，8 列）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | `assert_no_leak_paths`：樹內有 `answers/key.json`，pattern `answers/*`；巢狀同名；無 pattern；根目錄不存在 | 前兩者丟 `ValueError` 且訊息列出命中路徑（最多 8 個）；後兩者靜默通過 | 測試 test_assert_no_leak_paths |
| 4-2 | 攻擊 | `assert_no_grader_verdicts`：檔名含 marker；`.md` 內文含 marker；`.bin` 內含 marker；markers 為空 | 前兩者丟 `ValueError`（內文版訊息含偏移量）；`.bin` 不掃描、空 markers 都通過 | 測試 test_assert_no_grader_verdicts_name_and_body |
| 4-3 | 攻擊 | `assert_tree_has_no_grader_verdicts`：dict 的 key 含 marker；value 含 marker；副檔名不在掃描清單 | 前兩者丟 `ValueError`；第三者通過 | 測試 test_assert_tree_no_grader_verdicts |
| 4-4 | 正常 | `context.build` 用假 adapter（含 `task_files`），給 2 個 rollout、`harness_dir`、`library_dir` | 目標已存在時先清空；寫出 `task.md`、`source/`、`rollouts/`、`deliverables/`、`harness/`、`library/`；`ContextTree` 的 `rollouts`、`harness_files`、`library`、`source_files` 正確 | 測試 test_context_build_layout |
| 4-5 | 異常 | `build` 時所有 rollout 的軌跡都讀不出來 | 丟 `RuntimeError`，訊息含 `no trajectory could be rendered` | 測試 test_context_build_all_rollouts_fail |
| 4-6 | 攻擊 | `build` 的 `harness_dir` 內有符合 `leak_globs` 的檔 | 丟 `ValueError`，且 `dest/harness` 內沒有該檔（leak_globs 在複製前檢查，現況成立） | 測試 test_context_build_blocks_leak_globs_before_copy |
| 4-7 | 攻擊 | `build` 的 `harness_dir` 內某檔內文含 grader marker | 丟 `ValueError`（現況成立，一般測試釘住）。**現況（讀程式確認，須先實測）：該檔已被複製進 `dest/harness` 且 `dest` 未清理**；斷言應有行為「失敗後 `dest` 內沒有被擋的檔」，xfail strict（DEFECT） | 測試 test_context_build_marker_in_harness_raises 與 test_context_build_marker_leaves_no_copy（DEFECT） |
| 4-8 | 正常 | `ContextTree.layout` 與 `mission`：只有 task 時；有 8 個 rollout、`deliverables_mode="names"` | layout 只提到存在的部分；8 個 rollout 顯示前 6 個加 `(+2 more)`；names 模式含 `names only`；`mission` 含 job 與 `# YOUR EVIDENCE` | 測試 test_context_layout_and_mission |

## 共同驗收
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` ≥ 247 + 8 = 255。
- `git diff --stat -- win/harness2` 必須為空。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude／opencode／bun。
- 不裝套件、不碰 macOS／上游／main、不推送、不 stash；別人未提交的 `docs/task-1.4-...` 不加進提交。
- lint 沒有工具則標「交老闆」。

## 完成定義
- 8 列全過（預期失敗者標 xfail strict），附 pytest 輸出。
- 提交到 `feat/win-test`，訊息開頭 `WIN-TEST-4:`。**不推送。**
- 卡片「還有其他」列出踩到的缺陷與任何與上游或表格不同的發現。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者 luna、開工令（老闆 2026-12-03「開工」）

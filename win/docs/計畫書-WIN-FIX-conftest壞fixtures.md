一般

### 計畫書：修 conftest 壞掉的 4 個 fixtures

**版本**: v0.2.0（審查 PASS，補 2 句）
**日期**: 2026-12-03
**狀態**: 第 1 輪獨立審查 PASS（Sonnet；補 2 句）。老闆說「C 修 fixtures」；尚未派工（等老闆決定工人用哪種代理）。
**依據**: WIN-TEST 全案審查時發現 `win/tests/conftest.py` 的 `sample_runmark`、`sample_ledger_entry`、`sample_judged_row`、`sample_summary` 照不存在的類別或欄位建構，一用就壞；目前**沒有任何測試使用它們**（grep 已確認），所以全套測試沒發現。

## 老闆原話
「C 修 fixtures」

## 目的
讓這 4 個 fixture 能用、建出來的物件與正式程式的真實型別一致，以後寫測試可以直接取用。

## 現況與修法（已讀正式程式）
| fixture | 壞在哪 | 修成 |
|---|---|---|
| `sample_runmark` | `harness2.core.runmark.RunMark` 不存在；run mark 其實是目錄裡的 `MARK` json（`mark_complete`／`read_mark`） | 用 `tmp_path` 建目錄，呼叫 `mark_complete(dir, run_id="run-001")`，回傳 `dict`（`read_mark` 的結果）。**簽名要加 `tmp_path` 參數**：`def sample_runmark(tmp_path)` |
| `sample_ledger_entry` | `ledger.LedgerEntry` 不存在；真名是 `ledger.Entry(kind, label, usd, cached, attempts)` | 回傳 `Entry("rollout", "base", 0.0, False, 1)` |
| `sample_judged_row` | `judge.Scored` 缺必填欄位 `label`、`chosen_is_base`，且帶了不存在的 `score`、`graded`（`graded` 是 property） | 回傳 `Scored(task_id=…, mode="agg", k=1, label="agg1", run_id="run-001", chosen_is_base=False, n_passed=1, n_criteria=1, all_pass=True)` |
| `sample_summary` | 回傳假 dict，但 `report.render` 吃的是 `Summary` 物件序列 | 回傳 `report.Summary(mode="agg", k=1, n=1, score=100.0, all_pass=100.0, usd=0.3)` |

`sample_selection_record` 不在本案（沒壞也沒人用，不動）。

## 範圍外
- 不改 `win/harness2` 任何檔。
- 不改其他 fixture、不改既有測試。
- 不為這些 fixture 以外的東西補測試。
- 不推 main。

## 原子任務

### 任務 1：修 4 個 fixtures 並加自測
- 做什麼：改 `win/tests/conftest.py` 的 4 個 fixture；新增 `win/tests/test_conftest_fixtures.py`，每個 fixture 一個測試，用真實函式驗證它真的可用。
- 大概改哪裡：`win/tests/conftest.py`、新增 `win/tests/test_conftest_fixtures.py`
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 正常 | 取用 `sample_runmark` | 是 dict，`run_id == "run-001"`，且 `is_complete` 對該目錄為真 | `test_sample_runmark_is_complete_marker` |
| 1-2 | 正常 | 取用 `sample_ledger_entry` | 是 `Entry`，kind 為 rollout；放進 `Ledger("agg", "t", 1)`（三個必填參數）的 `entries` 後 `R == 1` | `test_sample_ledger_entry_counts_as_rollout` |
| 1-3 | 正常 | 取用 `sample_judged_row` | 是 `Scored`，`graded` 為真、`frac == 1.0` | `test_sample_judged_row_is_graded` |
| 1-4 | 正常 | 取用 `sample_summary` | 是 `Summary`；`report.render([它])` 不丟例外，輸出含 `score` 與 100.00 | `test_sample_summary_renders` |
| 1-5 | 邊界 | 兩個測試各取一次 `sample_runmark` | 各自在不同暫存目錄，互不影響 | `test_sample_runmark_isolated_per_test` |
| 1-6 | 安全 | 全套測試 | 既有測試全過；`git diff --stat -- win/harness2` 為空 | 全套 `pytest`＋`git diff --stat` |

## 共同驗收
- `cd win && python -m pytest tests -q`：無失敗。基準 317 passed + 8 xfailed；新增 5 個測試 → **預期 322 passed + 8 xfailed**（不少於）。
- `git diff --stat` 只含 `win/tests/conftest.py` 與新測試檔；`win/harness2` 為空。
- `grep -rn "shell=True" win/tests` 無結果。
- lint 沒工具則標「交老闆」；突變測試不做。
- 完成後待開單清單 D-7 標「已修」。

## 風險
| 風險 | 影響 | 緩解 |
|---|---|---|
| `Summary`／`Scored` 欄位日後改動 | fixture 又壞 | 自測會立刻紅，這就是 1-1～1-4 的用意 |
| 改 conftest 影響全套 | 全部測試受影響 | 只改 4 個沒人用的 fixture；全套必須全過 |

## 審查
- 作者：luna（D1）；第 1 輪沒過同人修，第 2 輪換 sol，第 3 輪停。
- 審計畫書：不同 AI，等級不低於作者（Sonnet）。
- 審計畫書只看：邊界是否完整、是否要拆單或縮小範圍。
- 審程式：做完後派，不是作者、等級不低於作者。

## 交件
- 結果用卡片格式。

## 待老闆確認
- [ ] 計畫審查 PASS 後，老闆確認開工

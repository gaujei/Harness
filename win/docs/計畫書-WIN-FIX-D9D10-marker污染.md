一般

### 計畫書：修 D-9／D-10（評分者 marker 污染後續步驟）

**版本**: v0.2.0（草稿，第 2 輪）
**日期**: 2026-12-03
**狀態**: 第 1 輪獨立審查 FAIL（漏 `schedule.py` 第 4 處、測試數算錯、格式缺段）→ 本版已修，待第 2 輪審查。老闆未確認前不改任何正式程式。
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-9、D-10；測試 `test_parallel_grader_marker_does_not_poison_followups`、`test_sequential_grader_marker_does_not_poison_followups`（目前 xfail strict）。

## 老闆原話
「A 修 D-9／D-10」

## 目的
某個階段的編輯含評分者 marker 被擋下後，錯誤訊息帶著 marker 字串，被寫進 `decisions` 交給後面的階段，後面階段的證據建不起來、全部退回。要讓壞階段只退回自己，不拖累後面。

## 原因（已實測，審查員也用 `--runxfail` 重現）
四處用 `stage.notes or stage.error` 組 `decisions`：`core/recursion.py` 約 446、528、575 行，`core/schedule.py` 627 行（再傳給 `selection.reflect_adoption`）。錯誤文字引用 marker 原文，`context.build` 的 marker 掃描把 decisions 當成洩漏擋掉。

## 做法
在 `core/recursion.py` 加公開小函式 `decision_text(stage)`：取 `notes or error`，把 `context.GRADER_VERDICT_MARKERS` 每個字串換成 `[redacted]`。上述四處全改用它（`schedule.py` 由 `recursion` 匯入）。掃描是區分大小寫的子字串比對，只換字串即可；error 截 400 字，被截斷的殘缺 marker 比對不到，不會出事。

## 範圍外
- 不改 `context.py`（防洩漏保險絲不放鬆，也不在入口自行淨化）。
- 不改 marker 清單、不改 `selection.py`。
- D-1～D-8 不在本案。
- 不推 main。

## 原子任務

### 任務 1：decisions 文字去除 marker
- 做什麼：新增 `decision_text`，四處改用；兩個 xfail 測試去掉 xfail 標記轉為正常測試；新增單元測試與 schedule 路徑測試。
- 大概改哪裡：`win/harness2/core/recursion.py`、`win/harness2/core/schedule.py`、`win/tests/test_core_recursion_parallel.py`、`win/tests/test_core_recursion_sequential.py`、新增 `win/tests/test_core_recursion_decision_text.py`
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 正常 | notes 有值、無 marker | 原文不變 | `test_decision_text_plain_notes_unchanged` |
| 1-2 | 正常 | notes 空、error 有值（無 marker） | 回 error 文字 | `test_decision_text_falls_back_to_error` |
| 1-3 | 異常 | error 含 7 個 marker 之一（參數化 7 例） | marker 換成 `[redacted]`，其餘文字保留 | `test_decision_text_redacts_each_marker` |
| 1-4 | 異常 | 同一字串含多個 marker | 全部換掉 | `test_decision_text_redacts_multiple` |
| 1-5 | 異常 | notes 與 error 皆空 | 回空字串，不丟例外 | `test_decision_text_empty` |
| 1-6 | 攻擊 | notes（模型回覆）含 marker，error 空 | 回傳不含任何 marker | `test_decision_text_redacts_notes` |
| 1-7 | 異常 | parallel：inv1 編輯帶 marker | inv1 退回 base；agg1 不退回、error 空、在 finals | `test_parallel_grader_marker_does_not_poison_followups`（拿掉 xfail） |
| 1-8 | 異常 | sequential：inv1 編輯帶 marker | inv1 退回 base；c1、c2 不退回 | `test_sequential_grader_marker_does_not_poison_followups`（拿掉 xfail） |
| 1-9 | 安全 | schedule 路徑：帶 marker 的壞階段，交給 `reflect_adoption` 的 decisions | decisions 值皆不含任何 marker | `test_schedule_decisions_contain_no_marker`（用假 selection／假 Proposer 攔截 `decisions` 參數；做不到時回報，不改正式程式硬湊） |
| 1-10 | 安全 | 修完後含 marker 的 tree 仍被擋 | 既有洩漏攔截測試（如 `test_parallel_grader_marker_stage_falls_back`）不改且全過 | `test_parallel_grader_marker_stage_falls_back` |

## 共同驗收
- `cd win && python -m pytest tests -q`：無失敗。基準 292 passed + 10 xfailed（302）。去掉 2 個 xfail → 294 passed + 8 xfailed；新增 1-1、1-2、1-4、1-5、1-6、1-9 各 1 例＋1-3 的 7 例＝13 例 → **預期 307 passed + 8 xfailed（315）**；不少於此數。
- `git diff --stat -- win/harness2` 只含 `core/recursion.py`、`core/schedule.py`；`context.py` 零改動。
- `grep -rn "shell=True" win/tests` 無結果；不呼叫真 claude／opencode／bun。
- lint 沒工具則標「交老闆」。

## 風險
| 風險 | 影響 | 緩解 |
|---|---|---|
| 漏掉其他組 decisions 的地方 | 污染在別條路徑重現 | 作者先 `grep -rn "stage.notes or stage.error" win/harness2`，卡片附結果；審查員再 grep 一次 |
| 替換放鬆了洩漏攔截 | 洩漏進證據 | 1-10 既有攔截測試不改且全過；`context.py` 零改動 |

## 審查
- 作者：luna（D2）；第 1 輪沒過同人修，第 2 輪換 sol，第 3 輪停。
- 審計畫書：不同 AI，等級不低於作者（第 1、2 輪 Sonnet）。
- 審計畫書只看：邊界是否完整、是否要拆單或縮小範圍。
- 審程式：做完後派，不是作者、等級不低於作者；重點是「沒有放鬆洩漏攔截」。

## 交件
- 結果用卡片格式（範本-老闆卡片報告.md）。

## 待老闆確認
- [ ] 計畫審查 PASS 後，老闆確認開工

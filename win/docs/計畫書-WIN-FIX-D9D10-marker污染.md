一般

### 計畫書：修 D-9／D-10（評分者 marker 污染後續步驟）

**版本**: v0.1.0（草稿，待獨立審查）
**日期**: 2026-12-03
**狀態**: 草稿。老闆只說了「A 修 D-9／D-10」；計畫未經審查、老闆未確認前，不改任何正式程式。
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-9、D-10；測試 `test_parallel_grader_marker_does_not_poison_followups`、`test_sequential_grader_marker_does_not_poison_followups`（目前 xfail strict）。

## 老闆原話
「A 修 D-9／D-10」

## 目的
某個階段的編輯含評分者 marker 被擋下後，錯誤訊息帶著 marker 字串，被寫進 `decisions` 交給後面的階段，結果後面階段的證據建不起來、全部退回。要讓壞階段只退回自己，不拖累後面。

## 原因（已實測）
`core/recursion.py` 三處（約 446、528、575 行）用 `stage.notes or stage.error` 組 `decisions`。錯誤文字會引用 marker 原文，`context.build` 的 marker 掃描就把 decisions 當成洩漏擋掉。

## 做法
在 `core/recursion.py` 加一個小函式 `_decision_text(stage)`：取 `notes or error`，把 `context.GRADER_VERDICT_MARKERS` 裡每個字串換成 `[redacted]`。三處呼叫改用它。其餘不動。

## 範圍外
- 不改 `context.py` 的掃描規則（那是防洩漏的保險絲，不放鬆）。
- 不改 marker 清單、不改 selection／schedule。
- D-1～D-8 不在本案。
- 不推 main。

## 原子任務

### 任務 1：decisions 文字去除 marker
- 做什麼：新增 `_decision_text`，三處 decisions 改用；兩個 xfail 測試去掉 xfail 標記轉為正常測試，另加單元測試。
- 大概改哪裡：`win/harness2/core/recursion.py`、`win/tests/test_core_recursion_parallel.py`、`win/tests/test_core_recursion_sequential.py`、新增 `win/tests/test_core_recursion_decision_text.py`
- 難度：D2
- 審核標準：

| 編號 | 類別 | 條件 | 預期 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 正常 | notes 有值、無 marker | 原文不變 | `test_decision_text_plain_notes_unchanged` |
| 1-2 | 正常 | notes 空、error 有值 | 回 error 文字 | `test_decision_text_falls_back_to_error` |
| 1-3 | 異常 | error 含 7 個 marker 之一（逐一） | marker 被換成 `[redacted]`，其餘文字保留 | `test_decision_text_redacts_each_marker` |
| 1-4 | 異常 | 同一字串含多個 marker | 全部換掉 | `test_decision_text_redacts_multiple` |
| 1-5 | 異常 | notes 與 error 皆空 | 回空字串，不丟例外 | `test_decision_text_empty` |
| 1-6 | 異常 | parallel：inv1 編輯帶 marker | inv1 退回 base；agg1 不退回、error 空、在 finals | `test_parallel_grader_marker_does_not_poison_followups`（拿掉 xfail） |
| 1-7 | 異常 | sequential：inv1 編輯帶 marker | inv1 退回 base；c1、c2 不退回 | `test_sequential_grader_marker_does_not_poison_followups`（拿掉 xfail） |
| 1-8 | 安全 | 修完後，含 marker 的 tree 仍被擋 | 原本的洩漏攔截測試全部仍通過；結果中沒有任何含 marker 的 tree | 全套 `pytest`＋`test_parallel_grader_marker_stage_falls_back` 等既有測試不變 |

## 驗收
- 全套：無失敗；原 292 passed + 10 xfailed → 預期 ≥ 300 passed + 8 xfailed（去掉 2 個 xfail、加 5 個單元測試）。
- `git diff --stat -- win/harness2` 只含 `core/recursion.py`。
- `context.py` 零改動。

## 審查
- 計畫書先送獨立審查（不是作者、等級不低於作者）。
- 程式做完再送獨立審查：重點是「沒有把洩漏攔截放鬆」。
- 作者：luna（D2）；第 1 輪沒過同人修，第 2 輪換 sol，第 3 輪停。

## 待老闆確認
- [ ] 計畫審查 PASS 後，老闆確認開工

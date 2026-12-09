文件等級：待老闆核定（D0～D5；未核定前不得派工）

> **Mac 端草案，待 Mac／Win 共同審查。** 本文只作為共同計畫的起點，不是已核定契約，不得作為派工依據。
> 已對照現行 `run_outcome.py` 核實：啟動失敗時會記錄 `launch_error` 不完整原因（第 112–113 行）。

# Solver 契約草案（Mac／Win 共同計畫起點）

**狀態：草案，未經共同確認，不作為派工或已實作證明。**  
本文的「已決定」指所引用文件中已有的規則或計畫方向；不表示整份跨平台契約已核定。

## 1. 輸入

| 項目 | 型別 | 狀態與語意 |
|---|---|---|
| `task_id` | 字串 | **待決定**：任務識別字的共同格式與查找規則。JobBench runner 草案將無效值列為退出碼 2。 |
| `run_id` | 字串 | **待決定**：識別單次 run；格式、路徑規則與重複處理尚未核定。 |
| `model` | 字串 | **待決定**：solver 模型 ID 的共同設定來源、空值處理；現有草稿指出設定名稱不一致。 |
| `timeout` | 秒數 | **待決定**：共同型別、有效範圍與預設值。角色草稿建議正整數；`run_bounded` 現行接受有限且非負的數值。 |
| `task_folder`、`run_dir`、`base_harness` | 路徑 | **待決定**：JobBench `run_rollout` 草案使用這些欄位；來源、路徑安全及重複 run 政策尚未核定。`run_dir` 須供本次 run 獨占，且不得覆寫既有成果。 |
| `drain_grace` | 秒數，草案型別 `float` | **待決定**：預設值與共同介面；現行 `run_bounded` 要求有限且非負。 |
| `max_bytes` | 非負整數 | **待決定**：預設值與共同介面；現行 `run_bounded` 的上限由 stdout、stderr 共用。 |

**已決定：**不得手動載入或卸載本機模型。

## 2. 輸出

### run 目錄

**已決定：**JobBench runner 計畫的目標結構如下；不代表目前已實作。

```text
<run_dir>/
  task/           任務輸入
  harness/        本次使用的 harness
  deliverable/    solver 交付物
  stream.jsonl    solver stdout 的 JSON 事件串流
  result.json     執行結果
  marker.json     輸出保存完整時發布
```

**待決定：**

- `stream.jsonl` 與現有 `run_bounded` 的 `stdout.txt` 如何銜接；`stderr.txt` 是否保留。
- `deliverable/` 中可接受的檔案、編碼、大小、子目錄及符號連結規則。
- 路徑安全、既有目錄、重複 run 與清理政策。

### `result.json`

**已決定：**JobBench 草案至少沿用下列鍵：

| 鍵 | 現行 `run_bounded` 型別 | 意義 |
|---|---|---|
| `status` | 字串 | 現行值為 `launch_error`、`success`、`failed`、`timeout`。 |
| `returncode` | 整數或 `null` | 子行程退出碼；無法取得時可為 `null`。 |
| `output_complete` | 布林值 | 收集及保存輸出是否完整。 |
| `incomplete_reason` | 字串或 `null` | 不完整原因；完整時為 `null`。 |

**待決定：**跨平台是否增加必要鍵、準備階段失敗如何回傳，以及結果檔無法寫入時的完整回報介面。詳細原因應盡量寫入 `result.json`；若無法寫入，須以 stderr 回報，不得假稱已記錄。

## 3. Marker

**已決定：**

- `marker.json` **只證明受收集輸出已完整保存，不代表 solver 成功、交付物正確或評分通過**。
- 非零結束或逾時，若輸出保存完整，仍可能有 marker。
- 目標時序是：`stream.jsonl` 與其他受收集輸出完成收集並關閉、`result.json` 寫入完成後，才發布 marker。
- 輸出截斷、讀寫失敗或其他不完整情況不得發布 marker。

**待決定：**現行 `run_bounded` 寫的是 `stdout.txt`，不是 `stream.jsonl`。銜接方案尚未核定；不得在 marker 發布後才補存 stream，並宣稱符合上述時序。marker 的其他內容與跨平台發布機制也待確認。

## 4. 退出碼

以下是 **JobBench runner 計畫已列出的語意**；不是 sweep、judge 等其他 CLI 的退出碼。

| 退出碼 | 狀態 | 意義 |
|---|---|---|
| `0` | **已決定** | solver 成功結束、輸出完整保存，且 marker 已發布。 |
| `2` | **已決定** | 參數或 `task_id` 無效。 |
| `3` | **已決定** | 啟動失敗或內部錯誤；與 `6` 的具體邊界仍待確認。 |
| `4` | **已決定** | 執行逾時；盡量保存輸出，marker 依完整性決定。 |
| `5` | **已決定** | solver 非零結束，包括權限提示後被判定失敗。 |
| `6` | **已決定** | 輸出不完整、stream 保存失敗或 marker 未發布。 |

**已決定：**多種錯誤同時發生時，`6` 優先；例如逾時或非零結束同時輸出不完整，回傳 `6`。

**待決定：**其他錯誤的完整優先序，以及尚無可判定輸出完整性結果時 `3` 與 `6` 的邊界。靜態閱讀顯示，現行 `run_bounded` 在捕捉到程序啟動錯誤時會記錄 `launch_error` 不完整原因；尚須確認如何映射到 runner 退出碼。

## 5. 失敗與逾時

**已決定：**

- 逾時不是成功；盡量保存已收集輸出。輸出完整與否仍另行判斷。
- 非零結束不是成功，即使 marker 存在也一樣。
- 不使用 `--auto` 自動核准權限；已知權限提示不得因程序退出碼為 `0` 而忽略。
- 沙箱不可用時停止，不得降級為無沙箱執行。
- `run_bounded` 的輸出上限由 stdout、stderr 共用；超限或 drain 失敗可能造成輸出不完整。它不能保證終止脫離程序群組的後代。

**待決定：**

- 權限提示的可靠辨識方式，以及提示後程序以 `0` 結束時的具體退出碼。
- 各 benchmark 的逾時預設與覆寫規則。
- 連線失敗是否重試、context 超限的共同回報格式。角色草稿中的重試建議尚未定案。

## 6. Mac／Win 實作邊界

| 項目 | 狀態 |
|---|---|
| Mac 跑模型步驟 | **已決定**：模型執行須受沙箱約束；JobBench runner 計畫要求經 `sandbox.wrap_solver` 與 `run_bounded`。環境清理修正及 stream／marker 銜接是實作前阻塞。 |
| Win 不跑模型步驟 | **已決定**：Win 的範圍限非模型步驟；不得把模型步驟當成 Win 已支援。 |
| Win 如何拒絕 | **待決定**：拒絕入口、退出碼、錯誤格式及實作方式尚未確認。現有文件對 proposer 是否已拒絕有衝突，不得宣稱 Win 已實作拒絕。 |

## 依據

- `macOS/docs/jb-opencode-runner-計畫書.md`
- `macOS/docs/solver角色-草稿-2026-12-08.md`
- `macOS/docs/子行程介面.md`
- `macOS/harness2/core/run_outcome.py`

本稿僅依文件與程式碼靜態閱讀，未執行、連網或修改檔案。
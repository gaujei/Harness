一般

### 計畫書：D-8 recursion 的 label 含 `../` 或反斜線時會寫到 work_dir 外面

**版本**: v0.3.0（JEV-20261204-019 確認 D2、作者 terra、審查全新 sol，作者 30／60 分、審查 20／40 分；要求補 a–d 四點，已補；第 3 輪 sol 抓出 tree=None 漏驗，已補；待重審）
**日期**: 2026-12-04
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-8；`win/tests/test_core_recursion_helpers.py::test_roll_label_cannot_escape_workdir`（2 個參數 `slash`、`backslash` 現為 xfail strict；反斜線只在 Windows 跑）。
## 老闆原話
「寫 D-8 計畫書」

## 目的
任何 label 都只能把 harness 寫在 `work_dir/harnesses/` 之內。這是加固：label 目前由內部產生（`base`、`c1`…），風險低。

## 問題
`win/harness2/core/recursion.py` 內多處用 `work_dir / "harnesses" / label` 組路徑（`_roll` 第 309 行，以及第 439、515、565、595 行）。label 含 `../x` 會寫到 `work_dir/x`；Windows 上含反斜線也一樣。

## 做法（最小，與 D-5 同風格）
新增一個小函式 `_harness_dir(work_dir, label) -> Path`：
1. label 含 NUL 字元（`\x00`）→ 丟 `ValueError`（訊息含 label 的 repr）。
2. 把 label 的 `/`、`\`、`:` 都換成 `__`。換掉 `:` 是為了擋 Windows 的「磁碟機相對路徑」（如 `C:x`）：它與前綴連接時會丟掉 `harnesses/` 前綴而逸出。絕對路徑 label（`/abs/x`、`C:\abs\x`）換完後只是一個長名稱，留在 `harnesses/` 內。
3. 結果若是 `""`、`"."`、`".."`，丟 `ValueError`（訊息含 label）。
4. 回傳 `work_dir / "harnesses" / 換過的名稱`。
把上述 5 處組路徑的地方都改用它（第 400 行的固定字串 `"base"` 不動）。label 本身（記帳、`run_id_of`、RunView.label）**不改**，只改磁碟路徑名；一般 label（`base`、`c1`、`agg1`…）的路徑完全不變。
`_roll` 一開始就**無條件**呼叫 `_harness_dir`（即使 `tree is None` 不寫檔也要驗證），壞 label 一律丟錯，不因為沒寫檔而放過。新增測試 `test_roll_rejects_bad_label_without_tree`：`tree=None`、label `".."` 時 `_roll` 丟 ValueError（共 5 個新測試，數字見 1-5）。
`_roll` 對壞 label 丟 `ValueError`：這是程式錯誤，不是「死掉的 rollout」，沿用既有原則（adapter／程式 bug 會 raise，不吞）。

## 已知取捨（寫明接受）
- **撞名：** `/`、`\`、`:` 都換成 `__`，所以 `a/b`、`a\b`、`a:b` 與字面的 `a__b` 會對到同一個磁碟目錄。接受：label 由內部產生且彼此不同（`base`、`c1`、`agg1`…），不會同時出現；用測試 `test_harness_dir_collision_is_known` 把這個行為釘住（`a/b` 與 `a__b` 的路徑相同），日後改動才會被看見。
- **接受（不處理，列範圍外；JEV-019 c 點允許列範圍外，故不要求測試）：** 結尾的點或空白（Windows 會自動去掉，如 `c1.`）、超長 label（超過系統路徑上限時，`write_tree` 丟 OSError，直接往上拋，不吞）、Windows 保留名稱（CON、NUL 作為完整名稱等）。

## 範圍外
不改 label 的產生方式、不改 `Ledger`、不動 macOS、不推 main；以及上面「接受（不處理）」那幾項。

## 原子任務
### 任務 1：`_harness_dir` 與轉正測試
- 改哪裡：`win/harness2/core/recursion.py`（新函式＋5 處改用）、`win/tests/test_core_recursion_helpers.py`（移除 `slash`、`backslash` 兩個 xfail；新增 4 個測試，各為單一函式、不參數化：①`test_harness_dir_rejects_bad_labels`：`""`、`"."`、`".."`、含 NUL 的 label 各丟 ValueError；②`test_harness_dir_plain_label_unchanged`：`base`、`c1` 的路徑等於 `work_dir/"harnesses"/label`；③`test_harness_dir_absolute_and_drive_labels_stay_inside`：`/abs/x`，Windows 再加 `C:\abs\x`、`C:x`、`D:x`，結果都在 `work_dir/"harnesses"` 之內（用 resolve 後 `is_relative_to`）；④`test_harness_dir_collision_is_known`：`a/b` 與 `a__b` 路徑相同。測試字串的反斜線一律寫雙反斜線或 raw string）
- 難度：D2（路徑驗證，JEV 提醒此類邊界題至少 terra 當作者；等級由 JEV 定）
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 缺陷 | label `../x` | `work_dir` 之外沒有任何新檔；檔案落在 `harnesses/` 內 | 移除 `slash` 參數的 xfail |
| 1-2 | 缺陷（Windows） | label `..\x` | 同上 | 移除 `backslash` 參數的 xfail |
| 1-3 | 新增 | label `""`、`"."`、`".."`、含 NUL | `ValueError`，訊息含 label | `test_harness_dir_rejects_bad_labels` |
| 1-3b | 新增 | 絕對路徑與磁碟機相對 label（`/abs/x`；Windows：`C:\abs\x`、`C:x`、`D:x`） | 路徑在 `work_dir/harnesses` 之內，不丟掉前綴 | `test_harness_dir_absolute_and_drive_labels_stay_inside` |
| 1-3d | 新增 | `_roll(tree=None, label="..")` | `ValueError` | `test_roll_rejects_bad_label_without_tree` |
| 1-3c | 新增 | `a/b` 對 `a__b` | 同一路徑（已知取捨，釘住） | `test_harness_dir_collision_is_known` |
| 1-4 | 不退步 | label `base`、`c1` | 路徑與修前相同 | `test_harness_dir_plain_label_unchanged`＋既有 recursion 測試全過 |
| 1-5 | 全量 | 全部測試 | 339 passed, 0 xfailed（原 332/2：轉正 +2、新增 5 個測試 +5；Windows 上跑，非 Windows 的 `C:` 項目在測試內以 `sys.platform` 條件加入，不用 skipif，數量不變）；在沙箱外實跑並逐字貼數字 | 在 `win/` 執行。PowerShell：`$env:PYTHONPATH='C:\Users\GauJei\AppData\Local\Programs\Python\Python312\Lib\site-packages'; python -m pytest tests -q`；Git Bash：`PYTHONPATH=C:/Users/GauJei/AppData/Local/Programs/Python/Python312/Lib/site-packages python -m pytest tests -q`。基準 332 passed／2 xfailed 已由主持人在沙箱外於 develop 9d90d5a 實跑確認（唯讀審查員跑不了 pytest，不算數） |
| 1-6 | 範圍 | diff | 只動上述 2 個檔；無 `shell=True`；5 處組路徑都已改用 `_harness_dir`（搜尋 `"harnesses" /` 無遺漏） | `git diff --stat`＋Grep |
| 1-7 | 反向檢查 | 拿掉 `_harness_dir` 的替換與驗證 | 轉正與新增測試要變紅（撞名測試④除外，它釘的是換名行為，拿掉換名會失敗） | 審查員實際檢查並貼證據 |

## 審查
計畫審查與成果審查由 Codex 獨立審查員執行，等級由 JEV 定。成果審查員必須寫出「讀了哪幾行、跑了哪些測試」，並逐條貼 1-1 到 1-7 的證據。

## 流程
計畫審查 → JEV 定等級 → 老闆簽開工令（開工前通知整合窗）→ 施工 → 我驗收 → 獨立審查 → 合 develop → 老闆授權才推送。

一般

### 計畫書：D-5 Library 的 task_id 含反斜線時逸出 harnesses/（Windows）

**版本**: v0.4.0（第 3 輪：釐清 retain、測試字串寫法；第 1、2 輪審查 FAIL：補 `.`/`..`/空字串、`C:evil` 換磁碟；改為統一檢查最終路徑；待重審）
**日期**: 2026-12-04
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-5；`win/tests/test_core_library.py::test_library_entry_dir_backslash_cannot_escape`（現為 xfail strict，僅 Windows 執行）。
## 老闆原話
「依顺序做」「开工」

## 目的
task_id 不論含 `/` 或 `\`，entry 目錄都留在 `harnesses/` 之內。

## 問題
`win/harness2/core/library.py` 的 `slug()` 只把 `/` 換成 `__`。Windows 上 `\` 也是路徑分隔字元，`..\evil` 會讓 `entry_dir` 跑到 `harnesses/` 外面，之後 `add`、`forget` 會在外面寫入或刪除。

## 做法（最小）
`slug()` 改為同時把 `\` 換成 `__`：`task_id.replace("/", "__").replace("\\", "__")`。含 `/` 的既有 id 輸出不變（磁碟上的舊目錄名不受影響）。已知取捨：`a/b` 與 `a\b` 會對到同一個目錄，task id 實務上不會同時出現，接受。`retain` 也用 `slug`，一併受益。測試字串在 Python 原始碼裡一律寫成雙反斜線（兩個 `\` 加 `b`）或 raw string（`r` 開頭），不可只寫單一反斜線加 `b`，那會變成退格字元。

`entry_dir` 再加一道統一防線：組出路徑後，用 `resolve()` 檢查它**嚴格位於** `harnesses/` 之內（`is_relative_to` 且不等於 `harnesses/` 本身），否則丟 `ValueError`（訊息含該 task_id）。一次擋住 `""`、`.`、`..`、`C:evil`（Windows 磁碟換位）等所有逸出。`add`、`forget` 直接經過 `entry_dir`，`retain` 經 `forget` 間接受保護；`retain` 的 keep 集合只決定「保留誰」、不產生路徑，傳 `".."` 只會讓正常項目都不在保留名單（既有語意），不是逸出，不在本單範圍；磁碟上正常目錄名不受影響。

## 範圍外
不處理 Windows 保留名稱（CON 等）；不動 macOS；不推 main。

## 原子任務
### 任務 1：`slug` 處理反斜線並轉正測試
- 改哪裡：`win/harness2/core/library.py`（`slug` 1 行、`entry_dir` 約 5 行）、`win/tests/test_core_library.py`（移除該 xfail；新增 2 個測試：`test_slug_backslash_replaced`（`slug("a\b") == "a__b"`，不分平台）、`test_entry_dir_rejects_escapes`（單一測試函式、內部用迴圈：`""`、`"."`、`".."` 各丟 ValueError；Windows 上再加「與 `tmp_path` 不同磁碟代號」的 `"X:evil"`（程式動態挑一個與 `tmp_path.drive` 不同的字母，確保必定換磁碟）；並驗證 `forget([".."])` 不刪任何東西）
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 缺陷 | `entry_dir("..\\evil")`（Python 字串寫法，已是雙反斜線） | 解析後仍在 `harnesses/` 內 | 移除 `test_library_entry_dir_backslash_cannot_escape` 的 xfail（Windows 實跑） |
| 1-2 | 新增 | `slug(r"a\b")`（raw string） | `"a__b"` | `test_slug_backslash_replaced` |
| 1-2b | 新增 | `entry_dir`／`forget` 收 `""`、`"."`、`".."`、（Windows）`"C:evil"` | `ValueError`；`harnesses/` 與其上層檔案完好 | `test_entry_dir_rejects_escapes` |
| 1-3 | 不退步 | `slug("../evil")`、既有 library 測試 | `"..__evil"`，其餘同修前 | 既有測試全過 |
| 1-4 | 全量 | 全部測試 | 330 passed, 3 xfailed（原 327/4：xfail 轉正 +1、新增 2 測試 +2；`test_entry_dir_rejects_escapes` 為單一測試函式，不得參數化） | 在 `win/` 執行 `PYTHONPATH=C:/Users/GauJei/AppData/Local/Programs/Python/Python312/Lib/site-packages python -m pytest tests -q` |
| 1-5 | 範圍 | diff | 只動上述 2 個檔；無 `shell=True` | `git diff --stat` |

## 審查
計畫審查與成果審查都由 Codex 獨立審查員（terra 以上，不是作者）執行。

## 流程
計畫審查 → 老闆確認 → Codex luna 施工 → 我驗收 → 獨立審查 → 合 develop → 老闆授權才推送。

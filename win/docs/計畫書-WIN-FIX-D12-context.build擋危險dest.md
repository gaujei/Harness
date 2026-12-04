一般

### 計畫書：D-12 context.build 對危險的 dest 不可 rmtree

**版本**: v0.2.0（第 1 輪審查 FAIL：舊 Python 無 isjunction、缺連接點測試、根目錄測試不安全；已改，待重審）
**日期**: 2026-12-04
**依據**: `win/docs/待開單-WIN-TEST發現的缺陷.md` D-12（JEV-20261204-008：既有風險，非 D-6 新增）。
## 老闆原話
「D-12 rmtree 風險」

## 目的
`context.build(dest, …)` 在 dest 是符號連結、連接點（junction）、磁碟根目錄、空字串或 `"."` 時，不得刪任何東西，直接丟 `ValueError`。這是加固：呼叫端目前傳的是自己組的目錄，風險低。

## 問題
`win/harness2/core/context.py`：`_build` 開頭 `if dest.exists(): shutil.rmtree(dest)`；D-6 新增的 `build` 失敗清理也 `rmtree(dest, ignore_errors=True)`。dest 若是 `""`（變成目前目錄 `.`）、磁碟根目錄、或指向別處的符號連結／連接點，會刪到不該刪的東西。

## 做法（最小）
新增小函式 `_check_dest(dest) -> Path`，在 `build` 一進來、`try` 之前呼叫（所以壞 dest 連失敗清理也不會跑）：
1. `str(dest)` 去空白後為 `""` 或 `"."` → `ValueError`。
2. `Path(dest).is_symlink()` 為真 → `ValueError`；Windows 上再用 `os.lstat(dest).st_file_attributes & 0x400`（重解析點，符號連結與連接點都算）為真 → `ValueError`（不依賴 `os.path.isjunction`，舊 Python 也可用；dest 不存在時略過）。
3. `Path(dest).resolve()` 等於它自己的根（`p == Path(p.anchor)`） → `ValueError`。
4. 通過則回傳 `Path(dest)`。
訊息含 dest 的 repr。其餘行為不變；一般 dest（不存在、或已存在的真目錄）完全照舊。`_build` 內容不動。

## 範圍外
不處理 dest 的上層目錄是連結（只擋 dest 本身）、不處理「dest 是別人的重要目錄」（無從判斷）；不改 library、selection、proposer 的 rmtree；不動 macOS、不推 main。

## 原子任務
### 任務 1：`_check_dest` 與測試
- 改哪裡：`win/harness2/core/context.py`、`win/tests/test_core_context.py`（新增 5 個單一函式測試，不參數化：①`test_build_rejects_empty_and_dot_dest`：`""`、`"."`、`"  "` 丟 ValueError，且目前目錄內檔案不少；②`test_build_rejects_symlink_dest`：建符號連結指向有檔案的真目錄，build 丟 ValueError、目標檔案仍在；建不了符號連結（權限）時用 `pytest.skip`；③`test_build_rejects_root_dest`：先 `monkeypatch.setattr(shutil, "rmtree", …)` 換成一被呼叫就讓測試失敗的函式，再傳 `Path(tmp_path.anchor)`，驗丟 ValueError 且 rmtree 零次呼叫（絕不真的刪）；④`test_build_rejects_junction_dest`：僅 Windows，用 `subprocess.run(["cmd", "/c", "mklink", "/J", 連接點, 目標], shell 不用)` 建連接點，build 丟 ValueError、目標內檔案仍在；非 Windows 或建不了則 `pytest.skip`；⑤`test_build_normal_dest_unchanged`：一般 dest（已存在且有舊檔）build 成功、舊檔被清掉，行為同修前）
- 難度：D2（刪除類邊界，作者等級由 JEV 定）
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 新增 | dest `""`、`"."`、`"  "` | ValueError；目前目錄檔案不少 | 測試①（測試在 `monkeypatch.chdir(tmp_path)` 的空目錄樣本內進行） |
| 1-2 | 新增 | dest 為符號連結 | ValueError；連結目標內檔案仍在 | 測試② |
| 1-3 | 新增 | dest 為磁碟根目錄 | ValueError，rmtree 零次呼叫 | 測試③ |
| 1-3b | 新增 | dest 為連接點（Windows） | ValueError；目標內檔案仍在 | 測試④ |
| 1-4 | 不退步 | 一般 dest | 成功，舊檔被清 | 測試⑤＋既有 context 測試全過 |
| 1-5 | 全量 | 全部測試 | 339＋5＝344 passed，0 xfailed（符號連結或連接點建不了時該項 skipped，須在報告說明數字） | 沙箱外在 `win/` 執行 `$env:PYTHONPATH='C:\Users\GauJei\AppData\Local\Programs\Python\Python312\Lib\site-packages'; python -m pytest tests -q`，逐字貼數字 |
| 1-6 | 範圍 | diff | 只動上述 2 個檔；無 `shell=True`；`_build` 本體未改 | `git diff --stat` |
| 1-7 | 反向檢查 | 拿掉 `_check_dest` | 測試①②③④變紅 | 審查員貼證據 |

## 審查
計畫與成果審查由 Codex 獨立審查員執行，等級由 JEV 定。成果審查員必須寫出讀了哪幾行、跑了哪些測試，逐條貼 1-1 到 1-7 證據。

## 流程
計畫審查 → JEV 定等級 → 老闆簽開工令（開工前通知整合窗）→ 施工（派工單附失敗流程 8 項自檢）→ 我驗收 → 獨立審查 → 合 develop → 老闆授權才推送。

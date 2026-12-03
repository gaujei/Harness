一般

### 計畫書：D-11 可指定 claude 執行檔路徑（`HARNESS2_CLAUDE_PATH`）

**版本**: v0.1.0（草稿，待獨立審查）
**日期**: 2026-12-03
**狀態**: 草稿。老闆只說了「D-11 指定路徑」；計畫未經審查、老闆未確認前，不改任何正式程式。
**依據**: WIN-PROP 任務 5 冒煙發現：`shutil.which("claude")` 在這台先找到 `AppData\Roaming\npm\claude.cmd`（桌面版啟動殼，rc 9009「找不到 CLI」），真正的 CLI 在 `~\.local\bin\claude.exe`。見 `win/docs/待開單-WIN-TEST發現的缺陷.md` D-11。

## 老闆原話
「D-11 指定路徑」

## 目的
讓使用者能用環境變數 `HARNESS2_CLAUDE_PATH` 指定要跑哪個 `claude`，不再靠 PATH 順序碰運氣。作法與既有 `HARNESS2_BUN_PATH` 一致。

## 做法
在 `win/harness2/core/proposer.py` 新增 `_claude_path() -> str`，**呼叫時才讀環境**（同 `_bun_path`）：
1. `HARNESS2_CLAUDE_PATH` 有設且是檔案 → 用它。
2. 有設但不是檔案 → 丟 `FileNotFoundError`，訊息含 `HARNESS2_CLAUDE_PATH` 與該值（不悄悄退回 PATH，免得設定錯誤被藏起來）。`call()` 會把它轉成 `ProposerError`（既有行為）。
3. 沒設 → 維持現況 `shutil.which("claude") or "claude"`。
`_claude_cli` 的 `cli = shutil.which("claude") or "claude"` 改成 `cli = _claude_path()`。`.cmd/.bat` 走 stdin 的既有邏輯不動。

## 範圍外
- 不改 `_opencode`、`_bun_path`、`env()` 的清洗清單。
- 不自動掃描或猜測 claude 安裝位置。
- 不改 PATH、不寫入使用者環境。
- 不推 main。

## 原子任務

### 任務 1：`HARNESS2_CLAUDE_PATH` 支援
- 做什麼：新增 `_claude_path`，`_claude_cli` 改用；測試補在 `win/tests/test_core_proposer.py` 既有 `_FakeCli` 風格之後（可用 monkeypatch，不呼叫真 claude）。
- 大概改哪裡：`win/harness2/core/proposer.py`、`win/tests/test_core_proposer.py`
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 正常 | `HARNESS2_CLAUDE_PATH` 指向存在的假 claude | `_claude_path()` 回該路徑；`_claude_cli` 實際執行的 argv[0] 是它 | `test_claude_path_env_used` |
| 1-2 | 正常 | 未設變數，PATH 上有假 claude | 行為與現況相同（回 `shutil.which` 結果） | `test_claude_path_falls_back_to_which` |
| 1-3 | 異常 | 變數設了但路徑不存在 | `call()` 丟 `ProposerError`，訊息含 `HARNESS2_CLAUDE_PATH` 與該路徑 | `test_claude_path_env_missing_file_error` |
| 1-4 | 異常 | 變數設成目錄 | 同 1-3（目錄不算檔案） | `test_claude_path_env_directory_error` |
| 1-5 | 異常 | 變數為空字串或只有空白 | 視為未設，退回 `which` | `test_claude_path_env_blank_ignored` |
| 1-6 | 正常 | 變數指向 `.cmd` 假 claude 且帶 system 提示 | 仍走 stdin、system 不在 argv（`.cmd` 規則不被繞過） | `test_claude_path_env_cmd_shim_still_stdin` |
| 1-7 | 安全 | 變數有設時 | 不使用 `shell=True`；`env()` 清洗不受影響（provider key 仍被刪） | `test_claude_path_env_keeps_scrub_and_no_shell` |

## 共同驗收
- `cd win && python -m pytest tests -q`：無失敗。基準 307 passed + 8 xfailed；預期 **314 passed + 8 xfailed**（新增 7 例，無參數化）；不少於此數。
- `git diff --stat -- win/harness2` 只含 `core/proposer.py`。
- `grep -rn "shell=True" win/tests` 無結果；測試不呼叫真 claude。
- lint 沒工具則標「交老闆」。

## 風險
| 風險 | 影響 | 緩解 |
|---|---|---|
| 守門夾具擋掉測試裡的 `shutil.which`／subprocess | 測試寫不出來 | 沿用既有 `_FakeCli` 作法（已處理守門夾具） |
| 變數指向不存在檔案時舊行為被改 | 只有設了變數的人受影響 | 沒設變數時行為完全不變（1-2） |

## 審查
- 作者：luna（D1）；第 1 輪沒過同人修，第 2 輪換 sol，第 3 輪停。
- 審計畫書：不同 AI，等級不低於作者（Sonnet）。
- 審計畫書只看：邊界是否完整、是否要拆單或縮小範圍。
- 審程式：做完後派，不是作者、等級不低於作者。

## 交件
- 結果用卡片格式。真 claude 冒煙：老闆登入後，用 PowerShell 設 `HARNESS2_CLAUDE_PATH` 重跑一次（任務 5 同法）。

## 待老闆確認
- [ ] 計畫審查 PASS 後，老闆確認開工

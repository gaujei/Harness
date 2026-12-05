一般

### 驗收單草稿：D-11 真 claude 重跑（`HARNESS2_CLAUDE_PATH`）

**狀態**: 草稿，未簽、未派。老闆簽開工令前不執行。
**日期**: 2026-12-05
**依據**: `win/docs/計畫書-WIN-FIX-D11-指定claude路徑.md`（已完成，`559dc8a` 實作，`7551178` 合併，獨立審查 PASS）。本單只處理計畫書「交件」一節留下的「真 claude 冒煙」。

## 老闆原話
（待填。目前沒有老闆的原話可引用；簽開工令時請填入。）

## 目的
在有實際 claude CLI 的 Windows 機器上，確認 `HARNESS2_CLAUDE_PATH` 能讓 Proposer 跑到正確的 claude，並回到 WIN-PROP 任務 5 的冒煙流程。單元測試用的是假 claude，這一步是唯一用真 CLI 驗證的機會。

## 為什麼要做
WIN-PROP 任務 5 冒煙時，`shutil.which("claude")` 先找到 `AppData\Roaming\npm\claude.cmd`（桌面版啟動殼，rc 9009「找不到 CLI」），真正的 CLI 在 `~\.local\bin\claude.exe`。D-11 的修正是讓使用者指定路徑；沒有真 CLI 的重跑，就無法證明修正在實機上生效。

## 範圍
- 只做冒煙：設定環境變數、跑一次既有冒煙流程、記錄結果。
- 不改程式碼、不改測試、不改計畫書。
- 不 commit、不推送、不動 main、不改 PATH 或使用者環境（環境變數只在當次 PowerShell 視窗內設定）。
- 不處理冒煙中若發現的新問題；另開單。

## 前置條件（需老闆確認）
- [ ] 老闆已登入這台機器上的 claude（Claude Code CLI 可用）。
- [ ] 真 CLI 路徑已確認：`%USERPROFILE%\.local\bin\claude.exe` 存在（執行 `Test-Path` 確認，不要猜）。
- [ ] 分支 `develop` 已含 D-11 的實作（`559dc8a` 與 `7551178` 在 develop 歷史中）。
- [ ] 老闆簽開工令，並在開工前通知整合窗。

## 步驟（老闆在 PowerShell 執行，AI 不代為登入或輸入任何認證）
1. 基準（可選，確認問題仍存在）：不設變數，執行 WIN-PROP 任務 5 的冒煙指令，記錄結果（預期：`claude.cmd` 回 rc 9009）。
2. 指定路徑：
   ```powershell
   $env:HARNESS2_CLAUDE_PATH = "$env:USERPROFILE\.local\bin\claude.exe"
   ```
3. 在同一視窗重跑 WIN-PROP 任務 5 的冒煙指令（與任務 5 完全相同，不加參數）。
4. 記錄：
   - 實際使用的 argv[0]（若冒煙流程有印出，照抄；沒有印出就註明）。
   - 退出碼與是否產生 Proposer 結果。
   - 任何錯誤訊息全文。
5. 清除變數：`Remove-Item Env:HARNESS2_CLAUDE_PATH`。

## 驗收標準
| 編號 | 條件 | 通過判準 |
|---|---|---|
| R-1 | 指定路徑後冒煙 | 退出碼 0；不再出現 rc 9009 |
| R-2 | argv[0] | 是 `claude.exe` 的完整路徑，不是 `claude.cmd` |
| R-3 | 錯誤路徑（可選） | 設成不存在的檔案，冒煙應失敗，訊息含 `HARNESS2_CLAUDE_PATH` |
| R-4 | 清理 | 變數已移除；未改 PATH |

## 失敗時
- R-1 失敗：不要改程式碼，把完整輸出交整合窗，另開單分析。
- 若 `claude.exe` 不在預期位置：記錄實際位置，不要猜測路徑；由老闆決定是否改用其他路徑。

## 交件格式
- 結果用卡片格式，列出 R-1 到 R-4 的通過或失敗，附原始輸出的關鍵行。
- 完成後：在 `win/docs/待開單-WIN-TEST發現的缺陷.md` 的 D-11 那一列，把「真 claude 重跑待老闆」改為實際結果（由整合窗或老闆決定是否更新，本單不自行改）。

## 待老闆確認
- [ ] 簽開工令（含日期與原話）
- [ ] 指定的真 CLI 路徑是否為 `%USERPROFILE%\.local\bin\claude.exe`
- [ ] 是否要做步驟 1 的基準與 R-3

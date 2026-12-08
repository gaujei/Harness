# 審查紀錄：cmd/bat 測試在 macOS 可跑（第④件）

文件等級：一般

## 結論
PASS。只改 `win/tests/test_core_proposer.py`。Windows 344 passed；macOS 378 passed、3 skipped。

## 紀錄
- 基底 4d494f5；基底檔 LF sha256 96bbcef3cf04d2bb057a11c74382803ab6fa143761c9a5461e63c8401344c4ca
- 改後檔 LF sha256 7f0064e4793fcb63201cde825b269d57a19851da5017b80e0e74ac901eb22fea
  （Windows 工作樹 CRLF sha256 1f757c816785e9f6eafe0169997d38eba7209372301eeaeb7e00d4bacab2a483）
- 作者：openai/gpt-6.2-sol#high，session ses_da948ee0effep3qMAOPNJKDCei，約 0.155 美元。
  opencode 拒絕寫檔，作者交補丁，協調者原樣套用。
- 審查：openai/gpt-6.2-astra#high，session ses_da94609bcffeQVaujR2skq3lDi，約 0.534 美元。
- 費用為 opencode 計算值。老闆在對話中確認付費。
- 突變（協調者，Windows，via_shim=False）：3 failed、60 passed。
- macOS 實跑由 harness2(mac) 回報：macOS 27.2.1、Python 3.13.18；套用前 10 failed、368 passed、3 skipped。
- 先前兩次以 terra 送出共三次，皆因 ChatGPT 訂閱用量上限失敗，沒有產出。

## 審查者指出的測試盲點（未處理）
1. 假啟動器若漏傳參數，測試可能仍通過。
2. 答案檔與 stdout 同時有內容時的優先順序沒有測到。

## 審查報告全文
PASS

10 個受影響案例逐一推演後，在一般 macOS／POSIX 測試環境均預期可執行並通過。**macOS 未實跑**；Windows 由協調者實跑，344 個測試全數通過（`EVIDENCE.txt:1–3`）。本次只讀檔，未執行指令或修改檔案。

### 10 個案例逐項核對

POSIX 啟動器使用 `#!/bin/sh` 和 LF 換行，測試當場設定 `0700`，不依賴 Git 的執行權限。它用目前的 Python 執行原有假程式；兩個路徑都有加引號，`"$@"` 逐項傳遞參數，stdin 原樣保留（`change.diff:17–23`）。Claude 仍依 `.cmd`／`.bat` 副檔名選擇 stdin；Bun 則直接執行環境變數指定的檔案（`win/harness2/core/proposer.py:281–305、352–381、502–510`）。

下表行號均指 `win/tests/test_core_proposer.py`。前兩例沿用原測試的前提：外部未另設 `HARNESS2_CLAUDE_PATH`，因此會走測試指定的 `which` 路徑。

| 案例 | POSIX 靜態推演 |
|---|---|
| `test_claude_cli_resolves_cmd_shim`（578–583） | `which` 選到同名 `.cmd` 啟動器。假 Claude 輸出 JSON；測試同時核對 `("ok", 0.02, "")` 及實際呼叫路徑的副檔名。 |
| `test_claude_cli_system_not_in_argv_on_cmd_shim`（585–600） | `.cmd` 讓短系統提示也走 stdin。測試核對完整 stdin、提示參數、子程序收到的參數，以及 `marker.txt` 未產生。 |
| `test_claude_path_env_cmd_shim_still_stdin[.cmd]`（790–814） | 環境變數指向暫存的 `claude.cmd`；測試核對精確執行路徑、回覆、提示參數、完整 stdin 和標記檔。 |
| `test_claude_path_env_cmd_shim_still_stdin[.bat]`（790–814） | 實際建立並呼叫 `claude.bat`；產品也辨識 `.bat`，同一組斷言會獨立執行。 |
| `test_opencode_reads_answer_file`（661–664） | 假 Bun 在工作目錄寫入 `output/answer.md`；產品讀回，測試要求結果恰為 `("ans", 0.0, "")`。 |
| `test_opencode_falls_back_to_stdout`（666–670） | 不設定答案檔，只輸出文字事件；測試要求產品從 stdout 取回 `"from stdout"`。 |
| `test_opencode_failure_err`（687–692） | 假 Bun 以狀態碼 1 結束；測試核對空文字、零成本及錯誤中的 `rc=1`。 |
| `test_opencode_writes_mission_and_config`（694–700） | 產品在含空格的目錄寫檔；測試讀回完整任務文字與設定 JSON，核對 `steps=7`。 |
| `test_opencode_permission_json_windows_path`（702–711） | 由子程序記錄實收的權限設定；測試核對完整允許／拒絕規則及無反斜線。POSIX 的預期路徑本來就是正斜線。 |
| `test_opencode_mission_not_in_argv`（713–721） | 測試確認任務寫入 `MISSION.md`，再從子程序實收的參數檢查四段任務文字均未出現。 |

### 斷言與 Windows 行為

**未發現斷言被削弱或繞過。** 差異只更換假程式的啟動方式。Claude 的呼叫記錄器最後仍執行真正的 `subprocess.run`；兩支 Python 假程式也從子程序內記錄實收資料，沒有由測試預填結果（`change.diff:44–88`；`win/tests/test_core_proposer.py:459–468`；`win/tests/fixtures/fake_claude.py:17–32`、`fake_bun.py:20–44`）。

**Windows 的 `copyfile` 改了腳本位置，保留了受測行為。** 舊寫法把 Python 腳本路徑寫死在批次檔；新寫法將原批次檔複製成 `claude.cmd` 或 `claude.bat`，再把同一支 `fake_claude.py` 複製到旁邊。批次檔以 `"%~dp0fake_claude.py"` 找同目錄腳本，仍以 `%*` 轉交參數。兩個案例都繼續經過真正的 Windows 批次檔，並核對精確路徑和 stdin。其餘 Windows 案例仍用原版 `fake_claude.cmd` 或 `fake_bun.cmd`（`change.diff:33–38、64–72、76–87`；`win/tests/fixtures/fake_claude.cmd:1`；`win/tests/test_core_proposer.py:799–814`）。

### 突變核對與範圍

- **已實證抓到：** Windows 強制 `via_shim=False` 後，短系統提示的 `.cmd` 案例及環境變數的 `.cmd`、`.bat` 兩例都失敗。`resolves_cmd_shim` 傳入空系統提示，本來就無法區分這個突變（`EVIDENCE.txt:4–8`；`win/tests/test_core_proposer.py:578–583`）。
- **仍有的盲點：** 若啟動器漏傳全部參數，假程式仍可依環境變數產生答案；「子程序參數不含任務」對空參數也成立。另若一律優先採用 stdout，答案檔與 stdout 分開測的兩例無法抓到兩者同時有值時的優先順序錯誤（`win/tests/test_core_proposer.py:591–600、661–670、713–721`）。這兩項是靜態判斷，沒有實跑突變。
- **平台差異：** 若把權限路徑的 `cwd.as_posix()` 改成 `str(cwd)`，一般 POSIX 路徑看不出差異；原有 Windows 案例仍會檢查反斜線。POSIX 的標記檔檢查也不能驗證 `cmd.exe` 的解析，但 Windows 的批次檔檢查仍在（`win/harness2/core/proposer.py:343–348`；`win/tests/test_core_proposer.py:595–600、702–711、810–814`）。
- **範圍符合工單：** `change.diff:1–88` 只改 `win/tests/test_core_proposer.py`，未改產品碼、未加入 `skip`／`xfail`，也未刪除或改名測試。協調者比對前後 344 個測試名稱完全相同（`AUTHOR_TASK.md:7–16`；`EVIDENCE.txt:2`）。

# 變更紀錄（Harness² Windows 版）

## 0.1.1

- 打包排除 `harness2.benchmarks`（未核對第三方授權，核心程式不使用）。
- 版本號同步更新為 0.1.1；`install.cmd` 改為安裝 0.1.1 wheel。
- 其餘行為與 0.1.0 相同。

## 0.1.0

首次發布（GitHub Release `win-v0.1.0`）。

- 新增 `harness2 --version`：輸出一行 `harness2-windows 0.1.0`，結束碼 0。
- `harness2 --help` / `-h`：輸出說明，結束碼 0。
- 無效子命令：結束碼 2，錯誤訊息寫到 stderr，第一段為固定代碼（`invalid_command`）。
- 參數錯誤：結束碼 2，stderr 第一段為 `invalid_argument`；別名錯誤為 `unknown_model_alias`。
- `demo` 子命令：內建示範，不呼叫模型。
- `check-env` 子命令：檢查前置條件（bun、OpenCode 檢出目錄、Visual Studio 建置工具、PowerShell、git）。
- Windows 平台調整：子程序不經 `cmd.exe`、檔案鎖使用 `msvcrt`、模型管理直接呼叫 `lms.exe` 與 `ollama.exe`。
- 選用 AppContainer 沙箱（預設關閉，`HARNESS2_SANDBOX=appcontainer` 才啟用）。
- 安裝說明與詳細說明（`docs/安裝說明.md`、`docs/詳細說明.md`）。

已知限制：

- `bridge` 為 stub。
- 步數上限與「不可寫出工作目錄」的 Windows 實機驗收尚未完成。
- `install.cmd` 未在一般使用者環境實測。
- PyPI 尚未上傳。

# Harness² Windows 版（本機模型）

把 Harness²（遞迴式 agent harness 最佳化）移植到 Windows，改用本機模型執行。內容由 `git/macOS` 同步而來，核心、CLI、基準與測試與 macOS 版相同；只有平台相關的部分保留 Windows 的寫法。

## 重要限制（先讀）

- **Windows 上 proposer 不會執行。** OpenCode 的寫入範圍限制依賴 macOS 的 `sandbox-exec`，Windows 沒有對等的工具。沒有這層隔離時，`Proposer.call()` 會拋出 `SandboxUnavailable`，不會無沙盒地跑。因此在 Windows 上，`run` 與 `judge` 中需要模型的步驟無法完成；`demo`（腳本化 proposer，不需要模型）與 `check`、`setup`、`status` 可以使用。
- **尚未在實體 Windows 上驗證。** 本 repo 的測試在 macOS 上跑過（`win/` 的原始碼與測試），但 Windows 專屬的程式路徑（`msvcrt` 檔案鎖、`.cmd` 測試替身、`fake_oc.cmd`）沒有在 Windows 上執行過。
- 上游的 `jb`、`wb`、`lab` 需要上游的 `dataset/` 目錄，本 repo 沒有附，不執行。

## 需求

- Windows 10 或更新版本
- Python 3.12 或 3.13
- [LM Studio](https://lmstudio.ai/)，已下載並載入一個模型（GGUF 版本）
- [OpenCode](https://opencode.ai/)，且 `opencode` 在 PATH 中（`shutil.which` 能找到）

## 安裝（PowerShell）

```powershell
cd git\win
py -3.13 -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\pip install pytest        # 只有要跑測試時才需要
.venv\Scripts\harness2 --help
```

## 模型與 LM Studio

模型別名使用 GGUF 版本（見 `harness2/core/spec.py` 與 `harness2/platform/model_manager.py`）：

- `moe` / `35b`：`lmstudio-community/qwen3.6-35b-a3b-gguf`
- `27b`：`lmstudio-community/qwen3.8-27b-gguf`

LM Studio 載入後實際的模型 key 需要用 `lms ls` 對照，確認與上面的 ID 一致。若伺服器不在預設埠，設定 `HARNESS2_LOCAL_BASE_URL`。

## 指令

| 指令 | 狀態 | 說明 |
|------|------|------|
| `demo` | 可用 | 本機帳本 demo，不需模型 |
| `run` | 可用（僅 `--bench demo`） | 執行 sweep；Windows 上需要模型的步驟會拒絕執行 |
| `judge`、`report` | 可用（僅 `--bench demo`） | 評分與報告 |
| `check` | 可用（僅 `--bench demo`） | 檢查 Python、opencode、`sandbox-exec`（Windows 上會顯示缺少）、LM Studio |
| `setup` | 可用（僅 `demo`） | 同 `check`，不安裝任何東西 |
| `status`、`check-env` | 可用 | 環境檢查與 LM Studio 已載入的模型 |
| `switch`、`unload` | 依賴 `llm` 輔助工具 | 不在本 repo 內 |
| `bridge` | 未移植 | 印出說明並回傳 1 |
| `setup jb\|lab\|wb`、`check --bench jb\|lab\|wb` | 上游專用 | 印出說明並回傳 2 |

## 測試

```powershell
.venv\Scripts\pytest -q          # 預設不跑 live 測試
.venv\Scripts\pytest -q -m live  # 需要 LM Studio 在運作
```

`sandbox-exec` 相關的測試只在 macOS 上執行，其他平台會跳過。

## 環境變數

| 變數 | 預設 | 用途 |
|------|------|------|
| `HARNESS2_LOCAL_BASE_URL` | `http://127.0.0.1:1234/v1` | LM Studio 端點 |
| `HARNESS2_IMPROVER_MODEL` | （空） | proposer 使用的模型 ID |
| `HARNESS2_OPENCODE_BIN` | `opencode`（從 PATH 找） | OpenCode 執行檔路徑 |
| `HARNESS2_CODEX_DIST` | `%LOCALAPPDATA%\codex-dist` | Codex 執行檔目錄 |
| `HARNESS2_BUN_PATH` | `~\.bun\bin\bun.exe` | bun 執行檔路徑 |

## 授權

Apache-2.0（與上游 Harness² 相同）。

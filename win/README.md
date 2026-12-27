# Harness² Windows 版本

Harness²（Recursive Agent Harnessing for an Open World）的 Windows 平台移植，
由 `git/macOS` 衍生；`core/`、`substrate/`、`cli/`、`benchmarks/` 與平台無關，
僅 `platform/` 與檔案鎖（`core/schedule.py`，改用 `msvcrt`）針對 Windows 調整。

## 安裝

```powershell
pip install -e .
pip install pytest
py -3.12 -m pytest tests
```

（`pyproject.toml` 沒有 `dev` 額外依賴，所以 pytest 要另外安裝。）

## 注意

- 2026-12-25 唯讀驗證：`py -3.12 -m pytest tests` 388 passed（在 Windows 11 上）。早先 2026-12-03 的 163 個測試為舊數字，已不適用。
- 模型管理直接呼叫 `lms.exe`（`%USERPROFILE%\.lmstudio\bin\`）與 `ollama.exe`（PATH，或 `%LOCALAPPDATA%\Programs\Ollama\`），不再依賴 `llm` 腳本。這台沒裝 LM Studio，`lms` 那一邊尚未實機驗證。
- 模型別名已改為 GGUF，對應的 Hugging Face repo 已確認存在且未設閘：`lmstudio-community/Qwen3.6-35B-A3B-GGUF`（`moe`/`35b`）、`lmstudio-community/Qwen3.8-27B-GGUF`（`27b`）。`o64`/`ollama` 使用 Ollama 的 `hf.co/…:Q4_K_M` 格式。LM Studio 載入後的實際模型 key 仍需在有 LM Studio 的 Windows 機器上用 `lms ls` 對照（Phase 5b）。
- Codex 與 bun 的執行檔在 Windows 上自動加 `.exe`，預設 Codex 路徑為 `%LOCALAPPDATA%\\codex-dist`。

詳見 `docs/開發計畫書.md`。授權：Apache-2.0（見 `LICENSE`）。

本版是 Google Research 的 Harness² 專案（[google-research/harness2](https://github.com/google-research/harness2)，Apache-2.0）的 Windows 移植版，來源與修改說明見 `NOTICE`。第三方模型與外部工具各有自己的授權，商用前請逐一確認。

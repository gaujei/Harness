# Harness² Windows 版本

Harness²（Recursive Agent Harnessing for an Open World）的 Windows 平台移植，
由 `git/macOS` 衍生；`core/`、`substrate/`、`cli/`、`benchmarks/` 與平台無關，
僅 `platform/` 與檔案鎖（`core/schedule.py`，改用 `msvcrt`）針對 Windows 調整。

## 安裝

```powershell
pip install -e ".[dev]"
pytest
```

## 注意

- 尚未在實體 Windows 上驗證。
- 模型別名已改為 GGUF，對應的 Hugging Face repo 已確認存在且未設閘：`lmstudio-community/Qwen3.6-35B-A3B-GGUF`（`moe`/`35b`）、`lmstudio-community/Qwen3.8-27B-GGUF`（`27b`）。`o64`/`ollama` 使用 Ollama 的 `hf.co/…:Q4_K_M` 格式。LM Studio 載入後的實際模型 key 仍需在 Windows 上用 `lms ls` 對照。
- Codex 與 bun 的執行檔在 Windows 上自動加 `.exe`，預設 Codex 路徑為 `%LOCALAPPDATA%\\codex-dist`。

詳見 `docs/開發計畫書.md`。授權：Apache-2.0。

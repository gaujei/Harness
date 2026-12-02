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
- 模型別名已由 MLX 改為 GGUF 識別碼（`-gguf` 後綴、`@q4_k_m`），這些名稱是依命名慣例推得的預設值，需對照 LM Studio / Ollama 實際模型名確認。
- Codex 與 bun 的執行檔在 Windows 上自動加 `.exe`，預設 Codex 路徑為 `%LOCALAPPDATA%\\codex-dist`。

詳見 `docs/開發計畫書.md`。授權：Apache-2.0。

# 打包草稿（2026-12-21）

- `harness2.rb`：Homebrew Formula **草稿**，沒有發布、沒有用 `brew install` 試過。原始碼庫是私有的，檔內不含真實網址、擁有者、金鑰或雜湊值；網址與 sha256 由老闆填入。
- 草稿由本機 35B 寫、Codex 審並更正（沒有 `Language::Python::Virtualenv`、命令沒連結到 `bin`、`--no-deps` 仍需建置依賴，已改用離線 `wheelhouse/`）。
- 版本標籤：`v0.1.0`（已推送）、`v0.1.1`（已推送）、`v0.1.2`（已推送）、`v0.1.3`（見 `git tag`）。
- 5b／5c（上游的 `install.py`、`preflight.py`）沒有移植：上游版本綁 Vertex／ADC、docker、`wb`、`lab` 與 git clone 安裝，這些在 macOS 版刻意不支援；macOS 已有 `check` 與 `setup`（`demo`、`jb`）。

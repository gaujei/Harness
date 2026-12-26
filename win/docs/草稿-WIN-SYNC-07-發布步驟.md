# WIN-SYNC-07 草稿：Windows 版本標籤與發布步驟（只寫文件，未執行）

狀態：草稿，已由老闆於 2026-12-26 核可（僅限草稿內容本身）。核可不等於授權：第二節五項決定仍待老闆逐項回答；第三節 S1–S6 每一步仍須老闆逐次授權。本文件不打標籤、不發布、不改版本號、不推送、不建立 winget 套件或 pip 套件。
對應計畫書：Phase 6（文件與發布，winget manifest 或 pip 發布）；WIN-SYNC-07（Mac 待辦 7、7a／7b：版本標籤、Homebrew）。
基準：`win/pyproject.toml` 現況版本 `0.1.0`，套件名 `harness2-windows`，授權 Apache-2.0，`requires-python = ">=3.12,<3.14"`。

## 一、現況（事實，依倉庫檔案）

- 套件設定：`win/pyproject.toml`，build backend 為 setuptools；入口點 `harness2`、`harness2-demo`、`harness2-judge`、`harness2-report`、`harness2-setup`、`harness2-check`、`harness2-bridge`。
- 本機已有的 CLI 指令：`status`、`switch`、`unload`、`check-env`，以及轉送的 `run`、`judge`、`report`、`check`、`setup`、`demo`、`bridge`（`bridge` 為 stub，見 WIN-SYNC-05a 不適用）。
- 尚無 winget 套件定義、尚無 pip 發布紀錄、倉庫內沒有 Windows 版的 git 標籤紀錄（待 Mac 窗確認 `v0.1.x` 標籤是否適用 Windows 版）。
- 測試：`py -3.12 -m pytest tests` 為 402 passed（2026-12-25，本窗唯讀驗證）。

## 二、需要老闆逐項決定的事（本草稿不替老闆決定）

1. 發布管道：只做 winget、只做 pip，或兩者都做。
   - **老闆決定（2026-12-26）：A．只做 winget。**
2. 版本號策略：沿用 `0.1.0`，或與 Mac 版 `0.1.x` 對齊。
   - **老闆決定（2026-12-26）：A．沿用 `0.1.0`。**
3. 標籤命名：是否使用 `win-v<版本>` 與 Mac 版區分，或沿用 `v<版本>`。Mac 版的 `v0.1.x` 標籤已在兩個遠端存在，不得覆寫。
   - **老闆決定（2026-12-26）：A．使用 `win-v<版本>`。**
4. 發布目的地：公開、私有倉庫或僅內部使用。
   - **老闆決定（2026-12-26）：A．公開。**
5. 安裝前提：winget、VS Build Tools、Git 是否列為必要相依，依 WIN-SYNC-05b 的 `install` 檢查項目。
   - **老闆決定（2026-12-26）：A．全部列為必要。**

以上只是決定內容，不等於授權執行。第三節 S1–S6 每一步仍須老闆逐次授權。

## 三、步驟草稿（每一步都需要老闆授權後才能執行）

| 步驟 | 內容 | 需要的授權 | 驗收 |
|---|---|---|---|
| S1 | 版本號確定，改 `pyproject.toml` 的 `version` | 老闆授權改版本號 | `py -3.12 -m pytest tests` 全過；`python -m build` 產物的版本與設定一致 |
| S2 | 本機建立 wheel 與 sdist（不上傳） | 老闆授權本機建置 | 產物檔名、大小、SHA-256 記錄；內容不含本機路徑、金鑰、個資（掃描結果附上） |
| S3 | 乾淨環境試裝（拋棄式 venv 的 `pip install` 該 wheel），執行 `harness2 --help` 與 `check-env` | 老闆授權在沙箱外試裝 | 指令正常結束；記錄輸出 |
| S4 | winget manifest 草稿（只寫檔，不提交到 winget 社群倉庫） | 老闆授權寫草稿 | 草稿列出套件識別碼、版本、安裝程式網址與 SHA-256（網址與雜湊由老闆提供，不自行填入） |
| S5 | 打標籤（例如 `win-v<版本>`） | 老闆逐次授權（推送標籤屬於推送） | 標籤指向的 commit 與 S2 產物一致 |
| S6 | 發布到 pip 或提交 winget 套件 | 老闆逐次授權（對外發布） | 發布後以公開來源安裝一次，記錄結果 |

## 四、不做的事（本草稿範圍外）

- 不簽章、不公證（Windows 程式簽章需要老闆提供憑證，不在本草稿內）。
- 不寫入任何金鑰、權杖、帳號或個人資料。
- 不推送 main，不覆寫既有標籤。

## 五、未驗證項目

- 本草稿所有步驟均未執行，無任何產物。
- S3 試裝尚未在乾淨環境驗證。
- winget 草稿的安裝程式網址與雜湊尚未產生。

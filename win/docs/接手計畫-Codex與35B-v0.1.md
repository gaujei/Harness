# 接手計畫（給 Codex 與 35B）v0.1

日期：2026-12-27。本檔只描述現況與待辦，不含金鑰、內網位址、信箱。存於本機，尚未提交推送（老闆另說才推）。

## 1. 現況與停點

- 倉庫：`Harness-gitlab`，分支 `develop`。
- develop：`611970b`，origin 與 github 一致；本機無未推送的 win 變更。
- 發布：tag `win-v0.1.1` → `0f8908a`（移除 benchmarks、版本 0.1.1）；GitHub Release `win-v0.1.1` 已公開，三個檔案雜湊已核對。
- 舊版 tag `win-v0.1.0` → `0406dc8` 保持不動。
- 本機未提交：`win/docs/交接-2026-12-27-額度用盡待命.md`、本檔（僅文件）。
- 分支：本機只剩 `develop`、`main`。
- 測試：`py -3.12 -m pytest tests`（在 `win/` 下）為 415 passed（0.1.1 前後皆同）。

## 2. 待辦（依優先序）

1. **win 端實機驗收 WIN-SYNC-13（步數上限）**：需要能做真正工具呼叫的本機模型。win 端 qwen2.5-coder:7b 與 qwen3:14b 都失敗。Mac 35B 已有證據（見計畫書 WIN-SYNC-13 那列）。
2. **win 端實機驗收 WIN-SYNC-12（工作目錄外寫入被擋）**：同樣卡在模型。設定與單元測試已存在。
3. **WIN-SYNC-08 沙箱完整路徑**：`D:\` 根目錄權限不是通則，需老闆指定可用路徑；目前維持預設關閉。
4. **`install.cmd` 一般使用者實測**：會安裝到使用者環境，需老闆同意，且只在乾淨環境做。
5. **PyPI 上傳**：老闆決定之後再說；上傳前需老闆自行設定 token，我不建立、不輸入。
6. **授權：LM Studio 條款全文**：商用前由人讀一次（目前只有摘要）。
7. **授權：benchmark 第三方元件**：已排除於發布，若日後納入須先核對。

## 3. 誰做什麼

- **Codex 補審**：`win/harness2/cli/__init__.py`（--version、錯誤代碼）、`win/tests/test_cli_entry.py`、`win/pyproject.toml`（排除 benchmarks）。審查標準：入口行為、結束碼、錯誤代碼格式、打包內容。
- **老闆逐項決定**：第 3、4、5 項；第 1、2 項的模型選擇；任何推送、tag、Release 重發。
- **35B 第一輪（唯讀）**：35B 在 Mac，不能直接跑 Windows 的環境。可代跑的範圍：
  - WIN-SYNC-13 的 win 端 steps 探測（需 Windows 工作目錄與 opencode 版本 1.14.18 的差異說明；Mac 已用 v2.4.1 跑過）。
  - 授權清單的文件核對（唯讀，只回報發現，不改檔）。
  - 不要求 35B 改程式或推送。

## 4. 測試怎麼跑

```powershell
cd <倉庫路徑>\win
py -3.12 -m pytest tests -q
py -3.12 -m harness2 --version
py -3.12 -m harness2 demo
```

預期：415 passed；`--version` 輸出 `harness2-windows 0.1.1`（打包後）或同版本字串；demo 結束碼 0。

## 5. 不能做的事

- 不付費、不購買、不開新帳號。
- 不安裝軟體（含 `install.cmd` 實測，除非老闆同意）。
- 不碰任何金鑰或 token（包括 PyPI）；不建立 token。
- 不強制推送（`--force`）；不動 `main`；不動既有 tag（含 `win-v0.1.0`）；不重發 Release，除非老闆在 win 窗說。
- 不提交 `software/`、`win/sandbox-work/`、`win/runs/`。
- 不開放埠、不設定開機自動啟動、不改系統權限。

## 6. 需要老闆在 win 窗說的話

- 「推送」或「提交並推送」：才可推送程式或文件。
- 「移動標籤」或「重發 Release」：才可動 tag 或 Release。
- 「指定沙箱路徑為 ___」：才可改沙箱路徑設定。
- 「安裝 install.cmd 測試」：才可在使用者環境安裝。
- 「上傳 PyPI」：只在老闆自行設定 token 之後。

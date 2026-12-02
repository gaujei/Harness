一般

# 派工稿：win 任務 WIN-MM-01 模型管理改為直接呼叫 lms／ollama

狀態：**完工（2026-12-03）。** 第 2 輪機器驗收通過、獨立審查 PASS、合回 develop。lint 無工具未跑，交老闆。原：定案並開工。 老闆 2026-12-03：「可以，照建議開工」（作者 luna、分支 feat/win-mm-01）。
依據：`win/docs/開發計畫書.md` Phase 2；§1.3 寫明「`model_manager` 依賴 `~/.local/bin/llm`，Windows 上不存在，所有模型操作會失敗」。

## 一句話
把 `win/harness2/platform/model_manager.py` 從「呼叫 Mac 的 `llm` 殼層腳本」改成「直接呼叫 `lms.exe` 與 `ollama.exe`」，讓 `harness2 status／switch／unload` 在 Windows 真的能動。

## 盤點（2026-12-03 實機）
- 這台 Windows 11：`ollama.exe` 0.35.0 在 `%LOCALAPPDATA%\Programs\Ollama\`，有 4 個模型；**沒有** LM Studio。
- `win/tests` 163 個在實體 Windows 全過（Phase 1 的「實機跑過」這一項今天已成立）。
- 現有 `model_manager` 的 6 個函式與 CLI 的 3 個呼叫點（status／switch／unload）介面不變。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 Phase 2 |
| 任務 | WIN-MM-01 模型管理改直接呼叫 lms／ollama |
| 難易 | D2 |
| 作者（工人） | luna（接案單預設；屬修既有功能，若第 1 輪沒過依規則升 sol） |
| 審查 | Phase 2 這一單做完即派審查員（不是作者、等級不低於作者，JEV 記決策） |
| 分支 | 從 `develop` 切 `feat/win-mm-01`，合回 `develop`；不碰 `main` |
| 預估 | 1 個工作階段 |

## 做什麼
- 做什麼：`model_manager.py` 改成兩個後端：
  - `lms`：`%USERPROFILE%\.lmstudio\bin\lms.exe`，命令 `lms ps`（狀態）、`lms load <key>`、`lms unload --all`。
  - `ollama`：`shutil.which("ollama")` 或 `%LOCALAPPDATA%\Programs\Ollama\ollama.exe`，命令 `ollama ps`、`ollama run <model> ""`（載入）、`ollama stop <model>`（卸載）。
  - 別名表維持 moe／35b／27b／o64／ollama／off，各別名標明後端與模型 key（key 值沿用 README 已確認的 GGUF repo）。
  - 找不到某後端：那一邊回「未安裝」，另一邊照常；兩邊都沒有：`get_status()` 回空、`switch_model` 回 (False, 原因)。
  - 子程序一律 list 形式、`shell=False`、有 timeout；不經 `cmd.exe`。
  - 公開函式名與回傳型別不變（`get_status／unload_all／load_model／list_available_models／switch_model／check_llm_available`）；`check_llm_available` 改為「任一後端存在」並保留舊名。
- 大概改哪裡：win/harness2/platform/model_manager.py、win/tests/test_platform.py（改 fake_llm 夾具為 fake_lms／fake_ollama）、win/docs/開發計畫書.md（Phase 1、2 狀態）、win/README.md（注意事項那段）
  - **整合窗修訂（2026-12-03，第 1 輪後）**：加 win/harness2/cli/__init__.py（只動 `_cmd_status`，拿掉 `llm` 字樣、印每後端一行）與新增 win/harness2/__main__.py（讓 `python -m harness2` 能跑）。原因：1-9 要驗的輸出在 cli 層，派工時漏列；1-9 字句同時改明確。依總表建議條 8，驗收時列出，審查員可擋。
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | 假 ollama 夾具回 `ollama ps` 有 1 個模型，lms 不存在 | `get_status().ollama_models` 長度 1，`lmstudio_models` 空，不丟例外 | 測試 test_status_ollama_only |
| 1-2 | 正常 | 假 lms 與假 ollama 都在 | 兩邊模型都列出 | 測試 test_status_both_backends |
| 1-3 | 正常 | `switch_model("o64")`（假夾具） | 先呼叫兩邊卸載，再呼叫 `ollama run`；回 (True, 訊息) | 測試 test_switch_unloads_then_loads |
| 1-4 | 異常 | 兩個後端都不存在 | `get_status()` 回空；`switch_model` 回 (False, 含「未安裝」) ；`check_llm_available()` False | 測試 test_no_backends |
| 1-5 | 異常 | `switch_model("xxx")` | 回 (False, 含可用別名清單)，不呼叫任何子程序 | 測試 test_switch_unknown_alias |
| 1-6 | 異常 | 假 ollama 回非 0 | `load_model` False，`switch_model` 回 (False, 含 stderr 摘要) | 測試 test_backend_failure_reported |
| 1-7 | 攻擊 | 別名或模型 key 含 `" & del *`、空白、換行 | 子程序以 list 形式收到原字串，`shell=False`；不合法別名直接拒絕 | 測試 test_no_shell_injection |
| 1-8 | 攻擊 | 假 ollama 輸出 10 MB 亂碼 | `get_status()` 不當機，回空或部分解析，耗時 < 5 秒 | 測試 test_garbage_output_safe |
| 1-9 | 正常 | 實機：`python -m harness2 status` | `== models ==` 下每個後端一行：LM Studio「未安裝」、Ollama「可用，已載入 N」（N 依 `ollama ps`，可為 0）；之後列已載入模型；退出 0 | 命令 `cd win && python -m harness2 status`（輸出貼卡片） |

## 共同驗收
- `cd win && python -m pytest tests -q`：全過，案例數 ≥ 163 + 本單新增（不得少於 163）。
- `ruff check win/`（若未安裝 ruff，寫明並改用 `python -m pyflakes`，兩者都沒有就標「交老闆」）。
- 不裝任何新套件、不下載模型、不改 `macOS/`。
- 交件卡片格式。

## 完成定義
- 9 列全過，附 pytest 輸出與 1-9 的實機輸出。
- 改到的檔只在清單內；多改的在卡片列出。
- 提交到 `feat/win-mm-01`，**不推送**。

## 輪次紀錄
- 第 1 輪（工人 luna，commit 4532f3e）：1-1～1-8 過、163 測試過；1-9 未過（status 沒印後端狀態、無 `__main__`）；lint 無工具交老闆。→ 同人修第 1 輪。
- 第 2 輪（工人 luna，commit 24d95f6）：1-1～1-9 全過（整合窗重跑：165 測試、實機 status 退出 0、無 shell=True、10 個測試名齊）。lint 無工具，交老闆。
- 程式審查（獨立實例 Sonnet，高於作者）：PASS，無必改。建議（未做、另單可選）：1-3 補「有模型時呼叫 ollama stop」測試；`switch_model` 加 isinstance(str) 檢查。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 不做
- 不碰 LM Studio 的真實 key 核對（這台沒裝；Phase 5b 另單，標「交老闆」在有 LM Studio 的機器上做）。
- 不改 `core/`、`substrate/`、`cli/` 的介面。
- 不推送、不碰 main。

## 老闆確認紀錄
- [x] 作者等級 luna（老闆 2026-12-03 確認）
- [x] 分支名 `feat/win-mm-01`（老闆 2026-12-03 確認）
- [x] 開工令：老闆 2026-12-03「照建議開工」

# WIN-SYNC-08 工單草稿：proposer 沙箱（Windows）

狀態：草稿，待老闆簽。本草稿不改程式、不提交、不推送。簽署前任何實作都不開始。
對應計畫書：WIN-SYNC-08（Mac S1，proposer 沙箱不可讀家目錄）。核對依據見計畫書該列（2026-12-26 唯讀核對）。

## 一、目標

讓 Windows 版 proposer 的子程序：
1. 不能讀取家目錄（`USERPROFILE`、`HOME` 指向的位置，含其下的設定與金鑰檔）。
2. 只能連本機模型與自己的伺服器，不走外部代理。
3. 不跟隨符號連結或接點（reparse point）逃出工作目錄。

## 二、現況（來自唯讀核對）

- 沒有 OS 層級沙箱，`win/harness2/core/` 無 sandbox 模組。
- `env()` 複製整個 `os.environ`，只移除金鑰類變數；`USERPROFILE`、`HOME` 保留。
- `proposer.py` 無 proxy 處理，無 symlink／reparse 限制。
- OpenCode 路徑有 `OPENCODE_PERMISSION`（external_directory 預設 deny）與 XDG 目錄導到工作目錄，但這不是 OS 隔離。

## 簽署紀錄（2026-12-26，老闆於本窗簽署）

- **工單已簽**：範圍為本草稿第四節、驗收 A1–A5、第六節不做事項。
- **允許新增模組**：`win/harness2/core/sandbox_win.py`（AppContainer 實作所需）。
- **系統設定已授權（僅限本機測試）**：建立 AppContainer 設定檔，並設定工作目錄的權限，供 A1–A4 測試使用。
- **仍不授權**：提交、推送、併 main、改安全核心的環境變數清單、安裝其他系統元件。提交與推送須另行授權。

## 驗收結果（2026-12-26）

| 項目 | 結果 | 證據 |
|---|---|---|
| A1 家目錄不可讀（含正向對照） | ✅ 通過 | `win/tests/test_sandbox_win.py`；對照組 `cmd /c exit 7` 回 7，沙箱內 `type` 家目錄探針失敗 |
| A2 代理變數移除（任何大小寫） | ✅ 通過 | `test_sandbox_win.py` |
| A3 外部 junction 被拒 | ✅ 通過 | `test_sandbox_win.py`（D4） |
| A4 本機模型一次最小呼叫 | ✅ 通過（僅 `/api/tags`，未載入模型生成） | 沙箱內 curl 連 `127.0.0.1:11434` 回 200；非本機位址對照失敗（結束碼 7）。首次失敗原因：AppContainer 預設擋 loopback；已以 `CheckNetIsolation LoopbackExempt -a -p=<沙箱 SID>` 加例外（老闆 2026-12-26 授權） |
| A5 全套測試 | ✅ 通過 | 410 passed（推送前全套執行結果） |

**未完成（不影響 A1–A5 判定，但開關仍關閉）**：proposer 的完整路徑（沙箱內跑 OpenCode 一次）未通過。`HARNESS2_SANDBOX=appcontainer` 預設關閉。
- 失敗點：沙箱程序讀取 `D:\` 根目錄屬性時被拒（`EPERM lstat 'D:\'`）。工作目錄不論放在使用者家目錄、系統 Temp、`D:\harness2-sandbox` 或專案內 `win\sandbox-work\`，都會經過 `D:\` 根目錄，只給工作目錄本身權限不夠。
- 嘗試過：給 AppContainer 對 `D:\` 根目錄讀取（RX、不遞迴）。一般視窗無系統管理員權限，指令被拒；老闆以系統管理員重試後，ACL 仍未出現該項目。依規定未自行提權。
- 結論：此路線暫停。要繼續，需老闆本人決定：由系統管理員完成 `D:\` 根目錄授權，或改由其他方式處理。在此之前，沙箱維持關閉。

## 三之一、已決定（2026-12-26 老闆裁定）

- **D1 = (b) AppContainer**（或低權限帳號）。建立 AppContainer 設定檔屬於**系統設定**，須老闆另外授權，本工單不含該授權。
- **D2 = 不改家目錄變數**，由 AppContainer 擋讀取，避免工具找不到設定。
- **D3 = 移除** `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY`（大小寫不敏感）等代理變數。
- **D4 = 寫入前檢查 reparse point**（符號連結、junction），指向工作目錄外即拒絕。

以上為方向決定，尚未代表工單已簽署；允許改的檔案、驗收 A1–A5、不做的事仍待老闆確認。

## 三、需要老闆先決定的技術方向（本草稿不替老闆選）

| 決策 | 選項 | 影響 |
|---|---|---|
| D1 OS 隔離機制 | (a) Windows Job Object 限制行程；(b) AppContainer／低權限帳號；(c) 只靠應用層權限設定（現況延伸） | (a) 不擋讀檔；(b) 較強但需安裝與權限設定，屬系統設定，需另授權；(c) 無法擋子程序直接讀家目錄 |
| D2 家目錄處理 | (a) 子程序環境把 `USERPROFILE`、`HOME` 改指向工作目錄；(b) 保留但靠 D1 擋 | (a) 可能讓工具找不到設定，需實測；(b) 依賴 D1 |
| D3 代理 | (a) 移除 `HTTP(S)_PROXY`、`ALL_PROXY` 等；(b) 只允許本機位址 | 需確認本機模型連線不受影響 |
| D4 連結 | (a) 寫入前檢查路徑 reparse point；(b) 不檢查 | 檢查需涵蓋工作目錄內的建立與讀取 |

**注意**：本草稿不改「安全核心的環境變數清單」（`_SCRUB_NAMES` 等）。若要改清單，須另案簽署。

## 四、允許改動的檔案（待簽署時確認）

- `win/harness2/core/proposer.py`：`env()`、`_opencode()`、`_claude_cli()` 的環境與權限相關段落。
- `win/tests/` 內新增對應測試。
- 若 D1 選 (a) 或 (b)，可能需新增模組（例如 `win/harness2/core/sandbox_win.py`），須簽署時明列。

## 五、驗收標準（草擬）

每一項都要有 Windows 實機測試，不是只看程式碼：
- A1：子程序嘗試讀取 `%USERPROFILE%` 下一個測試檔，被拒絕或讀不到，測試紀錄輸出。
- A2：子程序環境中不含 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY`（大小寫不敏感）。
- A3：工作目錄內的 symlink／junction 指向外部，子程序寫入或讀取被拒絕。
- A4：本機模型的一次最小呼叫仍可成功（確認沒有因收緊而壞掉）。
- A5：`py -3.12 -m pytest tests` 全過，且新增測試數列出。
- 所有測試結果附原始輸出；未實測的項目標 NOT_RUN，不得宣告完成。

## 六、不做的事

- 不改安全核心的環境變數清單（除非另案簽署）。
- 不提交、不推送、不併 main。
- 不安裝任何系統元件，不改系統權限設定（D1 若需要，另案授權）。
- 不動 Mac 端檔案。

## 七、需要老闆簽署的項目

1. 選定 D1～D4 的方向（或授權我先提出建議再由你選）。
2. 確認允許改的檔案範圍（第四節）。
3. 確認驗收 A1～A5 為必要。
4. 確認第六節「不做的事」。

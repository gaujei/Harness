# Solver 契約共同計畫 — Mac 端核定提案

**文件等級：待老闆核定（D0～D5；未核定前不得派工）**  
**版本：Mac 端提案 v1｜2026-12-14**  
**適用範圍：`macOS/`、`win/` 的共同 solver 契約**

> 本文逐項回答 `macOS/docs/solver契約-共同計畫-Mac端草案.md` 中的「待決定」事項。所有建議值均為 Mac 端提案，由老闆決定，尚未經 Win 端共同審查。
>
> 本文依目前目錄內的程式碼及文件靜態核對。未執行程式、測試、Git 操作或修改檔案。目錄內未提供《老闆規定總表》，因此無法核對其完整規定。

> **起稿**：`openai/gpt-6.3-astra`（經 opencode，2026-12-14）。**審查**：Claude（Mac 端）。
>
> ## 審查意見（核定前請先看）
>
> **已對照程式碼確認屬實：**
> 1. Mac 的 `marker.json` 在最終結果之前就發布（`core/run_outcome.py` 寫入後，`jb_opencode_runner.py` 還會改寫 `result.json`，可能把成功改成失敗）。這是現行缺陷，不論契約怎麼定都該修。
> 2. Win 的 Lab、WorkBuddy launcher 讀 `request.timeout_seconds`，但 `RunRequest` 只有 `timeout`。
> 3. Win 的 `substrate/opencode.py` 仍讀 `HARNESS2_SOLVER_MODEL_OC`，與 `config.py` 不一致。
>
> **建議與本文不同的地方：**
> - 決策卡 06 建議選 **B**：現行上限是為了保護讀取與評分程式，不宜直接變成解題失敗條件。
> - 決策卡 08 建議選 **B**：先保留四個必要鍵、其餘選填，並修正 marker 時序。A 一次加八個必要鍵，超出原草案的「待決定」範圍。
> - 新增的上限（timeout 86400 秒、drain 60 秒、max_bytes 1 GiB）、四個逾時環境變數、自動重試規則，都沒有現行依據。建議第一版不加；決策卡 11 選 **B**（一律不自動重試）。
> - 退出碼 7 是新介面，核定前需確認外部框架能接受。
>
> **收斂狀態（2026-12-16，Codex 審查後修訂）：** 正文與上列 Claude 審查意見在決策卡 06、08 的建議仍不同，**尚未收斂**；正文標「Mac 建議」的選項不是共同建議。Codex 審查（`gpt-6-sol`，唯讀）指出三處與老闆規定衝突，已修正：FAIL-03 與決策卡 11（不自動重試）、IN-03A 與決策卡 04（付費金鑰執行排除）、OUT-03 與決策卡 07（失敗後不自動重跑）。Win 端程式的描述**這次沒有重新查證**（審查用副本沒有 `win/`）。
>
> **審查範圍：** 只抽查了上述三項、供應商限制與「Win 不跑模型」的依據；其餘行號引用未逐一核對。Win 端尚未共同審查。

---

## 一、建議核定摘要

建議以 **Mac 現行 JobBench runner 的實作為共同契約基礎**，補齊結果格式、marker 發布時序、錯誤分類及 Windows 拒絕機制。

| 編號 | 待決定項目 | Mac 端建議值 |
|---|---|---|
| IN-01 | `task_id` | 依 benchmark 定義格式，以 adapter 實際任務清單查找 |
| IN-02 | `run_id` | `<namespace>/<task_id>/<label>`，與實體目錄名稱分離 |
| IN-03 | `model` | OpenCode 統一使用 `HARNESS2_SOLVER_MODEL`，各平台獨立設定 |
| IN-04 | `timeout` | 有限正數，預設 1,800 秒 |
| IN-05 | `task_folder`、`run_dir`、`base_harness` | adapter 解析來源，run 獨占，隔離工作區 |
| IN-06 | `drain_grace` | 有限正數，預設 5 秒 |
| IN-07 | `max_bytes` | 正整數，預設 52,428,800 bytes，stdout、stderr 共用 |
| OUT-01 | stream、stderr | stdout 直接寫 `stream.jsonl`，保留 `stderr.txt` |
| OUT-02 | 交付物 | `work/deliverable/`，允許子目錄及二進位檔，禁止連結 |
| OUT-03 | 重複 run、清理 | 成功且輸入相同才重用；失敗封存，**不自動重跑**（重跑須人工或新的明確呼叫）；不同輸入拒絕 |
| RES-01 | `result.json` | 保留原四鍵，增加版本、識別及結構化失敗資訊 |
| RES-02 | 準備失敗、結果寫入失敗 | 可安全寫入才寫結果；否則 stderr 結構化回報 |
| MARK-01 | marker 內容與發布 | 最終結果完成後原子發布，只證明輸出保存完整 |
| EXIT-01 | 退出碼優先序 | 先分辨是否啟動；已啟動後 `6 > 3 > 4 > 5 > 0` |
| FAIL-01 | 權限提示 | 結構化事件辨識；已知提示即使程序回 0 仍判 5 |
| FAIL-02 | 各 benchmark 逾時 | 全域 1,800 秒，允許 benchmark 及本次呼叫覆寫 |
| FAIL-03 | 連線失敗、context 超限 | **一律不自動重試**（老闆規定）；連線失敗直接回報，是否再跑由人工決定；context 超限不重試 |
| WIN-01 | Windows 拒絕模型步驟 | CLI 與 Python 入口雙層拒絕，建議退出碼 7 |

**共同測試原則：兩平台永遠不跑同一個模型，跨平台契約測試只比較資料形狀（shape）。** 此為老闆本次提供的既有規則，不列為待核定選項。

---

## 二、原草案與現行程式碼的落差

原草案部分內容已經落後於目前程式碼。建議共同審查時先更新現況，避免把已存在的實作重新派工。

| 項目 | 原草案描述 | 靜態核對後的現況 | 證據 |
|---|---|---|---|
| JobBench runner | 仍以計畫及草案描述 | Mac 已有 `run_rollout()`、CLI、退出碼映射及 adapter 串接 | `macOS/harness2/benchmarks/jb_opencode_runner.py:388–528,561–627`；`macOS/harness2/benchmarks/jobbench.py:398–487` |
| run 目錄 | `task/`、`harness/`、`deliverable/` 位於 run 根目錄 | Mac 已改放在 `work/` 下；執行期間使用隨機名稱 | `macOS/harness2/benchmarks/jb_opencode_runner.py:18–36,433–448,510` |
| stdout 銜接 | `run_bounded` 只能寫 `stdout.txt` | 已支援 `stdout_name`；JobBench 直接指定 `stream.jsonl` | `macOS/harness2/core/run_outcome.py:67–82,112–113`；`macOS/harness2/benchmarks/jb_opencode_runner.py:492–501` |
| stderr | 是否保留尚待確認 | Mac 已以原始位元組寫入 `stderr.txt` | `macOS/harness2/core/run_outcome.py:112–113` |
| 環境清理 | 列為實作前阻塞 | Mac `wrap_solver()` 已使用環境白名單，runner 亦已呼叫 | `macOS/harness2/core/sandbox.py:259–275`；`macOS/harness2/benchmarks/jb_opencode_runner.py:457–488` |
| 模型設定名稱 | 指出名稱不一致 | Mac 已統一；Win 仍有 `_OC` 名稱差異 | `macOS/harness2/config.py:80`；`macOS/harness2/substrate/opencode.py:58`；`win/harness2/config.py:92`；`win/harness2/substrate/opencode.py:54` |
| 啟動失敗原因 | 引用 `run_outcome.py:112–113` | 現在 `launch_error` 位於第 123–124 行；112–113 行是開啟輸出檔 | `macOS/harness2/core/run_outcome.py:112–124` |
| `3` 與 `6` | 邊界待確認 | Mac 已先判斷 `launch_error → 3`，再判斷輸出不完整 `→ 6` | `macOS/harness2/benchmarks/jb_opencode_runner.py:561–570` |
| 程序回 0 | 原草案主要討論權限提示 | Mac 已檢查 error event 及無交付物，兩者均可能把成功改判為失敗 | `macOS/harness2/benchmarks/jb_opencode_runner.py:370–385,519–527` |
| 權限提示 | 辨識方式未決 | Mac 程式明確註明目前未辨識權限提示 | `macOS/harness2/benchmarks/jb_opencode_runner.py:61–62` |
| 模型供應商 | 舊設計以本機模型為主 | Mac 已有 OpenAI relay，支援受控的 `openai/` 模型路徑 | `macOS/harness2/benchmarks/jb_opencode_runner.py:249–279,489–514,593–595` |
| 額外參考資料 | 原目錄規格未列出 | Mac 已支援 `work/reference/`，並記錄 `reference_files` | `macOS/harness2/benchmarks/jb_opencode_runner.py:170–190,445–447,515–518` |
| Win 拒絕模型 | 文件說法衝突 | Win 部分 CLI 限制非 demo 操作，但 proposer 及舊 runner 仍存在實際子行程呼叫程式碼 | `win/harness2/cli/run_sweep.py:83–89,119–122`；`win/harness2/core/proposer.py:274–294,321–370`；`win/harness2/benchmarks/jb_opencode_runner.py:79–88` |

### 特別注意：現行 marker 並非最後一步

Mac 現行執行順序是：

1. `run_bounded()` 寫入初步 `result.json`。
2. `run_bounded()` 發布 `marker.json`。
3. runner 清理程序，將隨機工作目錄改名為 `work/`。
4. runner 視情況補寫 `api_usage`、`reference_files`。
5. runner 檢查 error event 及交付物，可能再次改寫 `result.json`。

證據：

- `macOS/harness2/core/run_outcome.py:241–258`
- `macOS/harness2/benchmarks/jb_opencode_runner.py:489–528`

因此，**stdout 與 stream 的銜接已實作，但 marker 與最終結果的發布時序仍有缺口**。外部讀取者可能在看到 marker 後，讀到尚未完成後處理的結果。

---

# 三、輸入契約

## IN-01｜`task_id` 格式與查找規則

### 現況與證據

**Mac：**

- JobBench 使用 `<profession>/<taskN>`。
- 任務探索要求第二層目錄名稱以 `task` 開頭，且包含 `task_folder/`。
- 直接查找時只驗證兩段、非空、不得為 `..` 等條件，沒有嚴格要求 `task` 後面全為數字。
- Lab、WorkBuddy 使用 JSON 檔名去除副檔名後的字串。

證據：

- `macOS/harness2/benchmarks/tasks.py:26–57`
- `macOS/harness2/benchmarks/jobbench.py:353–386`

**Win：**

- JobBench、Lab、WorkBuddy 目前均透過 `*.json` 探索。
- JobBench adapter 亦直接以 `<task_id>.json` 查找。

證據：

- `win/harness2/benchmarks/tasks.py:26–48`
- `win/harness2/benchmarks/jobbench.py:46–59,96–100`

### 建議核定值

`task_id` 定義為 UTF-8 可表示的非空字串，由 benchmark adapter 負責解析。

| Benchmark | 格式 | 查找位置 |
|---|---|---|
| JobBench | `<profession>/task<十進位數字>` | `<dataset_root>/<profession>/<taskN>/task_folder/` |
| Lab | 單一名稱，不含副檔名 | `<dataset_root>/<task_id>.json` |
| WorkBuddy | 單一名稱，不含副檔名 | `<dataset_root>/<task_id>.json` |

共同驗證規則：

1. 不得有空白首尾、空路徑段、`.`、`..`、反斜線、NUL、控制字元、磁碟機代號或絕對路徑。
2. JobBench 第二段須符合 `task[0-9]+`。
3. 每個路徑段採用雙平台可接受的檔名，拒絕 Windows 保留裝置名稱及保留字元。
4. 以 adapter 探索到的完整識別字精確比對，不自行猜測大小寫、補副檔名或改寫識別字。
5. 格式錯誤或找不到任務，runner 退出碼為 `2`；未建立 run 目錄。

上述數字限定及跨平台檔名限制是新增提案。目前目錄未提供完整資料集，無法證明所有既有任務都能通過。

### Win 端需調整

- JobBench 改為與 Mac 相同的目錄式任務探索。
- Lab、WorkBuddy 保留 JSON 形式，補上共同驗證。
- 非模型步驟可以解析任務，不因此取得執行模型的權限。

### 風險

較嚴格的格式可能排除現有特殊任務名稱。核定前應以任務清單檢查相容性；若實際存在非數字 JobBench 名稱，由老闆決定是否放寬。

---

## IN-02｜`run_id`、實體路徑與重複識別

### 現況與證據

兩平台的 `Namespace.run_id()` 都產生：

```text
<namespace>/<task_id>/<label>
```

證據：

- `macOS/harness2/core/schedule.py:98–112`
- `win/harness2/core/schedule.py:111–112`

Mac JobBench 已將邏輯識別字轉為扁平目錄名稱：

- 以 `__` 串接各段。
- 取 UTF-8 前 120 bytes，忽略被截斷的不完整字元。
- 後接 `-` 及原始 `run_id` 的 SHA-1 前 10 個十六進位字元。

證據：`macOS/harness2/benchmarks/jobbench.py:61–70`。

Win 舊 runner 則直接使用 `workspace_base / task_id`，並未依 `run_id` 隔離每次執行。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:46–61`。

### 建議核定值

1. 邏輯格式沿用兩平台現行 `Namespace.run_id()`。
2. `namespace`、`label` 各為非空單一路徑段；`task_id` 依 IN-01。
3. 禁止空段、以 `.` 開頭的段、反斜線、NUL、控制字元及不安全檔名。
4. `run_id` 大小寫有別，原值完整保存在 metadata。
5. 實體目錄名稱沿用 Mac 現行扁平化演算法。
6. 不以目錄名稱或短雜湊單獨判斷 run 相同，須再比對完整 `run_id` 及輸入指紋。
7. 單次 runner CLI 若未取得排程產生的識別字，建議新增 `--run-id`；未提供時由 runner 產生 `manual/<task_id>/<32位小寫十六進位UUID>`。

第 7 點為新增提案。現行 Mac CLI 只有 `task_id`、`model`、`run_dir` 三個位置參數。

證據：`macOS/harness2/benchmarks/jb_opencode_runner.py:545–557`。

### Win 端需調整

保留現有 `Namespace.run_id()`，增加相同的識別字驗證與扁平名稱轉換，供離線讀取、匯入及契約測試使用。

### 風險

短雜湊有碰撞可能；Windows 另有路徑長度限制。若目錄名稱相同而 metadata 不符，必須拒絕，不得覆寫。

---

## IN-03｜`model` 設定來源、空值與供應商

### 現況與證據

| 項目 | Mac | Win |
|---|---|---|
| OpenCode 設定 | `HARNESS2_SOLVER_MODEL` | `HARNESS2_SOLVER_MODEL` |
| OpenCode substrate 預設 | `HARNESS2_SOLVER_MODEL` | `HARNESS2_SOLVER_MODEL_OC` |
| Codex 設定 | `HARNESS2_CODEX_MODEL` | `HARNESS2_CODEX_MODEL` |

證據：

- `macOS/harness2/config.py:80–85`
- `win/harness2/config.py:92–95`
- `macOS/harness2/substrate/opencode.py:58`
- `win/harness2/substrate/opencode.py:54`

Mac JobBench adapter 在 `model is None` 時使用 `config.SOLVER_MODEL_OC`；CLI 要求明確傳入模型。

證據：

- `macOS/harness2/benchmarks/jobbench.py:336–346`
- `macOS/harness2/benchmarks/jb_opencode_runner.py:550–551,590–597`

### 建議核定值

#### 設定來源

| 順序 | 來源 |
|---|---|
| 1 | 本次呼叫明確指定的 `model` |
| 2 | `HARNESS2_SOLVER_MODEL` |
| 3 | 無有效設定，拒絕執行 |

- 只有未提供或 Python `None` 可以使用下一順位。
- 明確傳入空字串、全空白或含首尾空白，視為無效，退出碼 `2`。
- 不使用 `HARNESS2_SOLVER_MODEL_OC` 作為第二套正式設定。
- Codex 保留 `HARNESS2_CODEX_MODEL`，不把它當作 JobBench OpenCode runner 的備用模型。

#### 字串格式

```text
<provider>/<model_id>
```

只在第一個 `/` 切割，允許 `model_id` 本身含有 `/`。供應商與模型 ID 均不得為空。

Mac 現有模型 ID 含斜線的文件依據：`macOS/docs/開發計畫書.md:103,135`。

#### 供應商範圍

| Provider | 建議契約 |
|---|---|
| `lmstudio/` | Mac 本機模型 |
| `ollama/` | Mac 本機模型 |
| `openai/` | **第一版不納入**：付費金鑰暫停使用（老闆 2026-12-14）；僅保留結果格式欄位，無啟用路徑 |
| 其他 | 拒絕，退出碼 `2` |

模型 ID 各平台獨立設定，不要求名稱、權重、量化方式或模型家族相同。

不得由框架手動載入、卸載或變更模型 context。

依據：`macOS/docs/solver契約-共同計畫-Mac端草案.md:23`、`macOS/docs/solver角色-草稿-2026-12-08.md:43–47`。

### Win 端需調整

- 將 `win/harness2/substrate/opencode.py:54` 與 `config.py` 統一。
- 保留平台自己的模型設定，不複製 Mac 模型 ID。
- 模型設定存在仍須遵守 Win 不執行模型步驟的規定。

### 風險

舊環境若只設定 `_OC` 變數，改名後會失效。建議核定時一併決定是否提供過渡期。

---

## IN-03A｜OpenAI relay 補充契約

原草案未涵蓋目前已存在的 OpenAI relay，建議納入共同資料格式及 Mac 專屬執行邊界。

### 現況與證據

Mac runner 目前已有：

- `openai/` 模型辨識及 relay 建立。
- 在沙箱內使用 localhost relay URL 與臨時 token。
- relay 在沙箱外持有實際 API key。
- 僅允許指定模型及 `POST /v1/responses`。
- 跨 run 累計 token 預算。
- 將累計使用量及前 20 筆拒絕原因寫進 `result.json`。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:249–279,489–514`
- `macOS/harness2/benchmarks/openai_relay.py:1–17,95–142,159–204,259–292,386–413`

必要設定：

```text
HARNESS2_OPENAI_KEY_FD
HARNESS2_OPENAI_MAX_INPUT_TOKENS
HARNESS2_OPENAI_MAX_OUTPUT_TOKENS
```

目前提供的 Win 目錄沒有找到對應 relay 實作。

### 建議核定值

1. **本版契約排除付費金鑰執行。** 老闆 2026-12-14 暫停使用付費金鑰，共同契約只定義結果格式裡 `api_usage` 這類欄位，不提供啟用路徑，也不預留「取得授權後可啟用」的選項。恢復使用須老闆另行指示，並重新核定本節。Mac runner 程式裡確實有 `openai/` relay，但程式存在不等於許可；契約層一律拒絕 `openai/`（歸入「其他」，退出碼 `2`）。
2. 不允許 solver 直接取得真實 API key 或直接連接外部 API。
3. 本版沒有付費執行，所以**沒有 relay 專屬的失敗分類**：任何 `openai/` 請求都在契約層被拒絕（第 1 點，退出碼 `2`）。
4. 第 5 點起只規範**結果格式欄位**；欄位在本版不會有付費用量，只在日後恢復付費並另行核定後才會填入。

#### 備考：恢復付費後才適用（本版不生效，不得當成實作要求）

以下是原提案在 relay 路徑上的失敗分類，保留供日後核定參考；**本版契約不要求實作、也不得據此啟用付費路徑**：

- 缺少必要設定、預算無效、relay 無法建立：準備失敗，退出碼 `3`。
- 執行中預算耗盡、relay 拒絕或 API 回報失敗：solver 失敗，退出碼 `5`；輸出不完整時依 `6` 優先。

5. `api_usage` 維持選填物件（本版恆為空或缺席），明確標示其為 ledger 累計值：

```json
{
  "requests": 3,
  "input_tokens": 12000,
  "output_tokens": 1800,
  "refused": [],
  "scope": "ledger_total"
}
```

`scope` 為新增提案，其餘鍵有現行程式依據。

6. 不將 API key、relay token、完整授權標頭寫入結果、錯誤摘要或 marker。

### Win 端需調整

僅支援解析含有 `api_usage` 的結果及相應測試資料，不需移植 relay 或執行付費模型。

### 風險

- 現行累計值若被當成本次 run 用量，會造成成本統計錯誤。
- relay 對中斷請求可能保留完整預扣額度，重試可能增加費用。
- 原 runner 檔頭仍聲稱只有本機模型可用，與實際 relay 分支不一致。

最後一點證據：`macOS/harness2/benchmarks/jb_opencode_runner.py:38–41,249–255`。

---

## IN-04｜`timeout` 型別、範圍及預設值

### 現況與證據

- Mac runner 預設 `1800.0` 秒，CLI 接受有限正數。
- Mac `run_bounded()` 接受有限且非負數值，允許 `0`。
- Mac adapter 的型別標註為 `int | None`，實際使用 `timeout or DEFAULT_TIMEOUT`，因此 `0` 會被替換為預設值。
- Win 舊 JobBench runner 使用固定 300 秒。
- 雙平台 `RunRequest` 的 `timeout` 為 `int`。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:93,531–535,555`
- `macOS/harness2/core/run_outcome.py:73–76,83–84`
- `macOS/harness2/benchmarks/jobbench.py:398–400,464`
- `win/harness2/benchmarks/jb_opencode_runner.py:82–88`
- `macOS/harness2/substrate/base.py:42–47`
- `win/harness2/substrate/base.py:42–47`

### 建議核定值

| 屬性 | 值 |
|---|---|
| 單位 | 秒 |
| 型別 | JSON number；Python `int` 或 `float`，排除 `bool` |
| 有效範圍 | `0 < timeout <= 86400` |
| 預設 | `1800.0` |
| 拒絕 | `0`、負數、NaN、Infinity、布林值、非數值 |
| 未提供 | 使用 FAIL-02 的預設及覆寫順位 |

- 容許小數秒。
- 以單調時鐘計算子行程執行時間。
- `drain_grace` 另計。
- 不承諾整個 CLI 在 `timeout + drain_grace` 內完成，因準備、檔案系統及程序建立另有耗時。

86,400 秒是建議新增的防誤設上限，未找到現行程式依據。

### Win 端需調整

統一參數形狀、型別與驗證；現有 300 秒不作為共同預設。`RunRequest` 若要承接此契約，兩端均須調整型別及避免 `int(timeout)` 截斷。

### 風險

允許小數需要同步處理底層型別轉換；若只改 CLI，可能發生各入口接受範圍不同的問題。

---

## IN-05｜`task_folder`、`run_dir`、`base_harness` 來源與路徑安全

### 現況與證據

Mac 已有：

- `task_folder` 由 adapter 查找。
- `base_harness` 預設為隨附的 `third_party/jb_runner/harness_baseline_oc`。
- `run_dir` 可為新目錄或空目錄。
- 檢查來源樹符號連結、禁止 run 位於來源目錄內。
- 另要求 `private` 參數，隱藏資料集及其他 run。
- 執行時以獨立 `work.<random>` 作為可寫區。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:90–92,193–203,388–448,470–488`
- `macOS/harness2/benchmarks/jobbench.py:343–351,370–392`

Win 舊 runner 使用 `/tmp/hevo_ws` 與 `workspace_base / task_id`，沒有對應的獨占工作區契約。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:30–32,46–77`。

### 建議核定值

| 欄位 | 來源 | 驗證 |
|---|---|---|
| `task_folder` | adapter 依 `task_id` 解析 | 必須位於核准資料集內，存在且為實體目錄 |
| `run_dir` | 排程依 `runs_root`、`run_id` 建立；手動 CLI 可明確指定 | 必須位於核准輸出根目錄內，本次獨占 |
| `base_harness` | 預設隨附 baseline；可指定核准的 harness | 必須為實體目錄，含非空 UTF-8 `systemprompt.md` |
| `private` | adapter 自動提供 | 至少涵蓋資料集根目錄、其他 runs 及本次受保護輸出區 |

共同路徑規則：

1. 以解析後的實體路徑及檔案身分驗證包含關係，不只比較字串前綴。
2. `task_folder`、`base_harness` 與 `run_dir` 不得互相包含或指向同一實體目錄。
3. 拒絕符號連結、Windows junction、reparse point、特殊檔案及不允許的硬連結。
4. 來源複製不得跟隨連結；檢查與開檔不得依賴可被替換的路徑。
5. solver 只能寫入本次工作區；結果、marker、metadata 在其可寫區之外。
6. 沙箱不可用，停止並回傳 `3`。
7. 不使用共享的背景 OpenCode server，不以 `--auto` 自動核准權限。

其中硬連結與 Windows reparse point 的全面限制屬新增提案。Mac 目前對 reference 檔案已有單一硬連結檢查，但不能據此聲稱所有來源及交付物都已實作。

證據：`macOS/harness2/benchmarks/jb_opencode_runner.py:135–165,193–203`。

### Win 端需調整

- 解析及檢查 Windows 路徑語意。
- 離線匯入結果時執行相同的來源與連結安全檢查。
- 不將 Mac POSIX 沙箱函式直接移植或視為 Windows 已有等價隔離。

### 風險

單純使用 `resolve()`、`is_symlink()` 或先檢查後複製，仍可能有檔案在檢查後被替換的問題。Mac 讀取交付物已有較嚴格的逐層開檔作法，但兩平台未必能使用同一套系統 API。

---

## IN-06｜`drain_grace`

### 現況與證據

Mac runner 預設 5 秒，CLI 要求正數；底層 `run_bounded` 接受有限非負值。

程序結束或逾時後，收集器等待管線到達 EOF；超過期限記錄 `drain_timeout`。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:94,531–535,556`
- `macOS/harness2/core/run_outcome.py:73–76,85–86,134–149`

Win 舊 runner 只使用 `subprocess.run(capture_output=True)`，未找到對應的 drain 參數。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:79–88`。

### 建議核定值

| 屬性 | 值 |
|---|---|
| 型別 | 有限數值，排除 `bool` |
| 單位 | 秒 |
| 預設 | `5.0` |
| 範圍 | `0 < drain_grace <= 60` |
| CLI | `--drain-grace` |
| Python | `drain_grace=` |

以直接子行程退出或觸發 timeout 時作為開始點，兩個輸出管線共用同一期限。期限到仍未收到 EOF：

```text
output_complete = false
incomplete_reason 包含 drain_timeout
退出碼 = 6
不得發布 marker
```

60 秒上限為新增提案，沒有現行上限的程式證據。

### Win 端需調整

在共同參數驗證、結果解析及合成測試資料中支援此欄位；現階段不需實作真實模型收集器。

### 風險

期限太短可能誤判大量輸出，期限太長則延後失敗回報。不得把 drain 當成模型額外執行時間。

---

## IN-07｜`max_bytes`

### 現況與證據

Mac runner 預設 `50 * 1024 * 1024`，CLI 要求正整數；底層容許非負整數，並排除布林值。

stdout、stderr 共用上限。超限後仍繼續讀取並丟棄額外內容。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:95,538–542,557`
- `macOS/harness2/core/run_outcome.py:21–22,87–88,165–178`

Win 舊 runner 直接擷取子行程輸出，未找到共同位元組限制。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:82–88`。

### 建議核定值

| 屬性 | 值 |
|---|---|
| 型別 | 正整數，排除 `bool` |
| 單位 | bytes |
| 預設 | `52428800`（50 MiB） |
| 範圍 | `1` 至 `1073741824`（1 GiB） |
| CLI | `--max-bytes` |
| Python | `max_bytes=` |

- 兩個輸出串流共用一個計數器。
- 正好達到上限仍算完整；收到超過上限的第一個 byte 才算截斷。
- 不保證 stdout 與 stderr 的相對順序或各自配額。
- 超限記錄 `max_bytes_exceeded`，退出碼 `6`，不得發布 marker。
- 此限制不包含交付物、metadata、result 或 marker。

1 GiB 上限是防誤設的新增建議，現行程式未設定此上限。

### Win 端需調整

採用一致的欄位型別及離線測試資料，不能用字元數代替 byte 數。

### 風險

截斷可能發生在 UTF-8 字元或 JSON 行中間。讀取器必須先判斷輸出完整性，不能將截斷當成正常完整事件。

---

# 四、輸出契約

## OUT-01｜run 目錄、`stream.jsonl` 與 `stderr.txt`

### 現況與證據

Mac 已直接將 stdout 寫入 `stream.jsonl`，stderr 寫入 `stderr.txt`。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:18–29,492–501`
- `macOS/harness2/core/run_outcome.py:67–82,112–113`

Win 舊 runner 以 `RunResult` 回傳結果，`save_trajectory()` 寫的是 `metadata.json`，沒有相同目錄及輸出契約。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:35–43,119–148`。

### 建議核定值

正式 run 目錄採用：

```text
<run_dir>/
├── stream.jsonl
├── stderr.txt
├── result.json
├── marker.json                  # 僅完整保存時存在
└── work/
    ├── task/
    ├── harness/
    ├── deliverable/
    ├── reference/               # 有額外參考資料時存在
    ├── AGENTS.md
    └── ...                      # 執行所需的其他工作檔
```

執行期間允許：

```text
work.<16位小寫十六進位隨機值>/
```

輸出規則：

1. stdout 原始 bytes 直接寫入 `stream.jsonl`，不另外保存 `stdout.txt`。
2. stderr 原始 bytes 直接寫入 `stderr.txt`；即使為空也建立檔案。
3. 兩者均不自動補換行、不轉換編碼、不重新序列化。
4. 解析事件時以 UTF-8、逐行 JSON 物件為預期格式。
5. 空行可略過；非空行若不是合法 UTF-8 JSON 物件，記為 `invalid_event_stream`。
6. 原始資料完整保存但格式錯誤，判 solver 失敗 `5`；實際保存不完整判 `6`。
7. `marker.json` 必須在最終結果完成後發布。

第 5、6 點為新增提案。Mac 現行 `_reports_error()` 遇到 JSON 解碼失敗會跳過；`iter_event_lines()` 則會代換無效 UTF-8 字元，過長行回傳 `None`。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:370–385`
- `macOS/harness2/substrate/opencode.py:424–439`

### Win 端需調整

新增此目錄格式的唯讀解析及測試資料支援。既有 `metadata.json` 不能直接視為新版 `result.json`。

### 風險

部分 OpenCode 版本可能在 stdout 混入非 JSON 訊息。嚴格判定格式錯誤前，需取得受支援版本的事件樣本，避免誤判。

---

## OUT-02｜交付物種類、編碼、大小、子目錄及連結

### 現況與證據

Mac 現行交付物檢查：

- 位於 `work/deliverable/`。
- 只計算非空的一般檔案。
- 不跟隨符號連結。
- 最多探索 10,000 個項目，最大深度 32。
- 文字預覽最多 200 個檔案，每檔最多讀取 200,000 bytes。
- Office 檔讀取上限為 20 MiB。
- judge 暫存最多 1,000 個檔案、合計 300 MiB。
- Office 壓縮內容解開後上限 500 MiB。
- 對過大的檔案，judge 暫存階段可能以說明檔取代。

證據：

- `macOS/harness2/benchmarks/jobbench.py:51–58,73–166,175–190,193–248,512–521`

Win 舊 runner 只將工作區第一層項目交給 `shutil.copy2()`，未找到同等的交付物驗證。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:128–134`。

### 建議核定值

#### A. 交付物存在條件

- 至少一個可讀取、非空、一般檔案。
- 允許子目錄。
- 空目錄及空檔案不計為有效交付物。
- 不以副檔名白名單限制交付格式。
- 允許文字、Office、PDF、圖片、SQLite 及其他二進位格式；可交付不代表 judge 一定可解析。

#### B. 安全及容量限制

| 項目 | 建議值 |
|---|---:|
| 最大目錄深度 | 32 |
| 最多探索項目 | 10,000 |
| 最多有效交付檔案 | 1,000 |
| 單一檔案 | 20 MiB |
| 合計檔案大小 | 300 MiB |
| Office 解壓後大小 | 每檔 500 MiB |
| 符號連結、junction、reparse point | 禁止 |
| 多重硬連結、特殊檔案 | 禁止 |

上述容量數字取自現行 Mac 探索及 judge 暫存限制；**將它們提升為正式交付驗收條件，是新增提案**，目前 `delivered()` 並沒有執行全部限制。

#### C. 編碼及預覽

- 原始交付物以 bytes 保存，不改寫。
- 文字預覽以 UTF-8 解碼，無效字元以替代字元呈現。
- 二進位檔不強制解碼。
- 文字預覽最多 200 檔，每檔 200,000 bytes。
- 相對路徑使用 `/`，按相對路徑排序。
- 交付物預覽截短不得直接改判 stdout、stderr 保存不完整。

#### D. 失敗分類

| 情況 | 建議判定 |
|---|---|
| 無有效交付物 | `failed / no_deliverable / 5` |
| 違反交付物安全規則 | `failed / unsafe_deliverable / 5` |
| 超過交付物驗收限制 | `failed / deliverable_limit_exceeded / 5` |
| 主機系統錯誤導致無法檢查 | `internal_error / 3`，若影響輸出保存則 `6` |

### Win 端需調整

- 支援遞迴讀取及共同限制。
- 禁止跟隨 reparse point 及其他連結。
- 匯入結果時不得直接信任 Mac 交付物目錄內容。
- 不要求 Win 已具備 Office 或 SQLite 的相同評分能力。

### 風險

單檔 20 MiB 可能排除大型簡報、試算表等合法交付物。現行限制原本部分用途是保護讀取器；是否要變成 solver 的失敗條件，須由老闆核定。

---

## OUT-03｜既有目錄、重複 run、清理及封存

### 現況與證據

Mac JobBench adapter 已有：

- `.meta/` 保存 run 身分及輸入指紋。
- 依 `run_id` 取得獨占鎖。
- 成功且輸入相同的 run 可以重用。
- 不同輸入拒絕。
- 失敗或中斷的 run 移至 `.failed/`。
- 部分準備階段失敗會清除新建目錄。

證據：`macOS/harness2/benchmarks/jobbench.py:398–501`。

Mac 的 `task_inputs()` 已將存在的 reference 資料納入輸入指紋。

證據：`macOS/harness2/core/runmark.py:198–217`。

Win 舊 runner 使用 `mkdir(..., exist_ok=True)`，未找到相同的獨占與封存機制。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:57–61,128–134`。

### 建議核定值

區分兩層政策：

#### 直接 runner

| 狀態 | 處理 |
|---|---|
| 目錄不存在 | 獨占建立 |
| 目錄已存在且為空 | 取得獨占鎖後使用 |
| 目錄已存在且非空 | 拒絕，退出碼 `2` |
| 目錄正在使用 | 拒絕，退出碼 `2` |

直接 runner 不自動重用既有結果。

#### 排程 adapter

| 狀態 | 處理 |
|---|---|
| 相同 `run_id`、相同輸入、成功、完整且 marker 有效 | 重用原結果 |
| 相同 `run_id`、相同輸入、已失敗或中斷 | 確認舊執行已停止，封存舊成果並保留執行身分；**不自動重跑**。重跑只能由人工或新的明確呼叫發起，且是一次新的嘗試（新嘗試識別），不得由排程或框架觸發 |
| 相同 `run_id`、不同輸入 | 拒絕，不覆寫 |
| metadata 缺漏、損毀或成功結果缺 marker | 拒絕自動重用，保留現場 |
| 同一 `run_id` 已被鎖定 | 拒絕並行執行 |

輸入身分至少包含：

```text
run_id
task_id
task_inputs_fingerprint（含 reference）
harness_fingerprint
model
timeout
drain_grace
max_bytes
contract_version
```

最後四項建議新增。Mac 目前的 `wanted` 未納入這些參數。

證據：`macOS/harness2/benchmarks/jobbench.py:421–427`。

#### 清理方式

- 封存位置沿用 `<runs_root>/.failed/<run_name>/attempt-*/`。
- 已啟動的 run 不自動刪除。
- 未啟動且沒有任何診斷資料時，只能刪除本次自行建立的空工作區。
- 未取得明確保留期限決議前，不自動刪除歷史成果。
- 不把空的 `stream.jsonl` 當成程序確實啟動的證據，應使用明確啟動旗標。

最後一點的理由是 Mac 收集器在 `Popen()` 之前就會建立輸出檔。

證據：`macOS/harness2/core/run_outcome.py:112–124`。

### Win 端需調整

離線匯入、診斷及測試資料建立採用相同的身分比較及禁止覆寫規則。現階段不需要實作模型重跑。

### 風險

- 重新執行可能產生額外模型費用。
- 舊結果缺少新增指紋欄位，不能直接認定相同。
- 保留失敗成果會增加磁碟用量。
- 不能保證所有脫離程序群組的子行程已經停止。

---

# 五、`result.json` 契約

## RES-01｜必要鍵、型別及擴充欄位

### 現況與證據

Mac `run_bounded()` 基本結果只有四個必要鍵：

```json
{
  "status": "success",
  "returncode": 0,
  "output_complete": true,
  "incomplete_reason": null
}
```

runner 可能再加入 `failure_reason`、`api_usage` 或 `reference_files`。

證據：

- `macOS/harness2/core/run_outcome.py:94–99,185–191,234–258`
- `macOS/harness2/benchmarks/jb_opencode_runner.py:511–527`

Win 舊 `RunResult` 使用 `label`、`status`、`score`、`duration_seconds`、`artifacts_dir`，失敗值為 `failure`，與 Mac 的 `failed` 不一致。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:35–43,91–116`。

### 建議核定值

共同契約第一版採用以下必要鍵：

| 鍵 | 型別 | 規則 |
|---|---|---|
| `schema_version` | integer | 固定 `1` |
| `task_id` | string | IN-01 的完整識別字 |
| `run_id` | string | IN-02 的完整識別字 |
| `model` | string | 本次有效模型 ID |
| `status` | string | 見下表 |
| `returncode` | integer 或 null | 真實直接子行程退出碼，無法取得時為 null |
| `output_complete` | boolean | 受收集輸出是否完整保存 |
| `incomplete_reason` | string 或 null | 完整時必為 null，不完整時為非空原因 |
| `failure_code` | string 或 null | 穩定、可供程式判斷的錯誤代碼 |
| `failure_reason` | string 或 null | 已移除敏感資訊的人類可讀說明 |
| `phase` | string | `prepare`、`launch`、`execute`、`finalize` |
| `started` | boolean | 是否已成功建立受收集子行程 |

`schema_version: 1` 是本 solver 契約的版本，不代表與 sweep、summary 共用同一種 schema。

#### `status` 列舉

| 值 | 定義 |
|---|---|
| `success` | 程序成功、無已知 solver 錯誤且存在合規交付物 |
| `failed` | 程序非零或 solver 判定失敗 |
| `timeout` | 執行超過期限 |
| `launch_error` | 無法建立子行程 |
| `prepare_error` | 準備階段失敗 |
| `internal_error` | runner 自身錯誤，無法正常完成判定 |

前四項沿用 Mac，後兩項為新增提案。

輸出保存完整性獨立於 `status`。例如程序逾時且輸出截斷時，保留 `status: "timeout"`，並以 `output_complete: false` 表示保存失敗。

#### 選填鍵

| 鍵 | 型別 | 何時存在 |
|---|---|---|
| `api_usage` | object | 使用受控 API relay |
| `reference_files` | array of string | 使用額外參考檔案 |
| `retry_count` | integer | 有重試能力的路徑；建議無重試時填 `0` |
| `duration_seconds` | number | 能取得實際耗時時 |
| `limits` | object | 記錄實際生效的三個限制參數 |

#### 成功範例

```json
{
  "schema_version": 1,
  "task_id": "example/task1",
  "run_id": "example-ns/example/task1/base-0",
  "model": "lmstudio/example-model",
  "status": "success",
  "returncode": 0,
  "output_complete": true,
  "incomplete_reason": null,
  "failure_code": null,
  "failure_reason": null,
  "phase": "finalize",
  "started": true,
  "retry_count": 0,
  "limits": {
    "timeout": 1800.0,
    "drain_grace": 5.0,
    "max_bytes": 52428800
  }
}
```

以上為合成格式範例，不是真實執行結果。

#### 相容性

- 未知選填鍵可以保留或忽略。
- 未知 `schema_version` 拒絕當作已支援版本解讀。
- 缺少版本的舊結果只允許以舊格式唯讀檢視，不自動升級或作為新版快取成功證明。
- `score` 不列為 solver 必要欄位，評分由 judge 契約處理。

### Win 端需調整

- 建立共同結果的解析與驗證。
- 不以 `RunResult.status == "failure"` 直接充當新版 `"failed"` 的完整證明。
- 若需要舊資料轉換，必須標示未知欄位，不得推測已保存完整或已成功啟動。

### 風險

增加必要鍵會使舊資料無法直接通過新驗證。建議採用版本化讀取，避免靜默補值造成錯誤重用。

---

## RES-02｜準備失敗、結果檔寫入失敗及 stderr 回報

### 現況與證據

Mac runner：

- 準備階段多數錯誤直接拋例外。
- CLI 將部分例外對應 `2`，其餘一般例外對應 `3`。
- `run_bounded` 第一次結果寫入失敗後，會標記不完整並再嘗試一次。
- 第二次仍失敗時，例外可傳回上層。
- runner 後續改寫結果失敗，也可能被 CLI 歸類為一般內部錯誤。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:405–431,511–527,573–623`
- `macOS/harness2/core/run_outcome.py:241–257`

Win 舊 runner 遇到找不到任務檔案時回傳 `RunResult(status="failure")`，沒有同等的結果檔失敗回報介面。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:63–74`。

### 建議核定值

#### 回報矩陣

| 情況 | `result.json` | stderr | 退出碼 |
|---|---|---|---:|
| 參數無效、任務不存在 | 不建立 | 必須回報 | 2 |
| run 目錄衝突、不安全 | 不寫入既有目錄 | 必須回報 | 2 |
| 已取得安全目錄，準備失敗 | 盡力寫入 `prepare_error` | 必須回報 | 3 |
| 子行程無法啟動 | 盡力寫入 `launch_error` | 必須回報 | 3 |
| 已啟動後結果保存失敗 | 最多再寫一次 | 必須回報 | 6 |
| marker 發布失敗 | 更新為保存不完整 | 必須回報 | 6 |
| 尚未啟動且結果也無法寫入 | 不假稱已寫入 | 必須回報兩項失敗 | 3 |

#### stderr 格式

建議 runner 自身的最終錯誤以單行 UTF-8 JSON 寫入 CLI stderr：

```json
{"schema_version":1,"component":"solver","exit_code":6,"phase":"finalize","error_code":"result_write_error","message":"Unable to save result.json","result_written":false,"task_id":"example/task1","run_id":"example-ns/example/task1/base-0"}
```

必要鍵：

```text
schema_version
component
exit_code
phase
error_code
message
result_written
task_id
run_id
```

尚未解析出的識別字允許 `null`。

- `result_written: true` 只表示最終結果已成功寫入。
- 一律不得輸出 API key、relay token 或完整敏感環境變數。
- CLI stderr 是 runner 回報管道；`<run_dir>/stderr.txt` 是受收集子行程的輸出，兩者不得混用。
- Python 介面若不能回傳結果，建議拋出具備相同欄位的 `SolverRunError`。

### Win 端需調整

拒絕模型步驟及離線資料解析錯誤使用同一 stderr 結構。沒有真正執行時不得建立虛假的成功結果。

### 風險

改成 JSON stderr 可能影響既有只讀取人類文字訊息的工具。需明確版本化，並保留 `message` 供人工閱讀。

---

# 六、Marker 契約

## MARK-01｜內容、發布時序及跨平台機制

### 現況與證據

Mac `run_bounded`：

- 使用同目錄暫存檔及 `os.replace()` 原子替換 JSON。
- 先寫 `result.json`，完整時再寫 marker。
- 未提供 `marker_metadata` 時，marker 基本內容只有 `output_complete: true`。

證據：`macOS/harness2/core/run_outcome.py:45–57,238–257`。

Mac runner 目前未傳入 `marker_metadata`，且在 marker 發布後仍可能改寫結果。

證據：`macOS/harness2/benchmarks/jb_opencode_runner.py:492–527`。

兩平台另有 `core/runmark.py` 的快取及輸入身分標記機制。

證據：

- `macOS/harness2/core/runmark.py:20–23,145–174`
- `win/harness2/core/runmark.py:20–23,145–174`

這些標記的用途與 solver 輸出完整性不同，不能互相替代。

### 建議核定值

#### marker 內容

```json
{
  "schema_version": 1,
  "run_id": "example-ns/example/task1/base-0",
  "output_complete": true
}
```

只要求上述三鍵，不將以下資訊作為 marker 的成功證明：

- `status`
- `returncode`
- `score`
- 交付物是否正確
- judge 是否通過

#### 發布順序

1. 取得本次 run 獨占權。
2. 完成 stdout、stderr 收集並關閉檔案。
3. 完成程序收尾及工作目錄改名。
4. 完成 stream、交付物、reference、API 用量等後處理。
5. 寫入最終 `result.json`，關閉並原子替換。
6. 確認結果可讀且 `output_complete == true`。
7. 以同目錄暫存檔寫入 marker，關閉後原子替換為 `marker.json`。
8. 發布後不再修改本次受發布的結果及收集輸出。

建議由 runner 掌握最後發布權；底層 `run_bounded()` 增加延後發布選項，其他既有呼叫端可保留原行為。

#### 發布判定

| 執行情況 | marker |
|---|---|
| 成功且保存完整 | 有 |
| 非零結束且保存完整 | 有 |
| 逾時且保存完整 | 有 |
| 已知權限提示且保存完整 | 有 |
| 無交付物但收集輸出完整 | 有 |
| 尚未啟動 | 無 |
| 輸出截斷或讀寫失敗 | 無 |
| 最終結果無法寫入 | 無 |
| marker 寫入失敗 | 無 |

讀取者須驗證 marker 是一般檔案、JSON 合法、版本正確、`run_id` 與結果一致、`output_complete` 為布林真值。不能只驗證檔案存在。

### Win 端需調整

- 解析並驗證同一 marker schema。
- 離線測試資料發布使用 Windows 可支援的同目錄原子替換方式。
- 不得把舊 `metadata.json`、`runmark` 或單純目錄存在解讀為此 marker。

### 風險

- 原子替換可以避免讀到半份 JSON，但不等於保證突然斷電後資料一定落盤。
- Windows 上若檔案被其他程序占用，替換可能失敗，須按保存失敗處理。
- 工作區殘留程序仍可能持有已開啟的檔案。marker 不應延伸解讀為所有交付物永久不可變。

---

# 七、退出碼與優先序

## EXIT-01｜`3` 與 `6` 的邊界及完整判定順序

### 現況與證據

Mac 已有以下映射：

```text
launch_error                 → 3
輸出不完整或缺少 marker      → 6
timeout                      → 4
success                      → 0
其他                         → 5
```

證據：`macOS/harness2/benchmarks/jb_opencode_runner.py:561–570`。

但有兩個缺口：

1. `run_bounded` 開始時預設 `status="launch_error"`，輸出檔開啟失敗時也可能保留此狀態。
2. 最終結果寫入例外傳到 CLI 時，可能走一般例外分支回 `3`。

證據：

- `macOS/harness2/core/run_outcome.py:94–124,241–257`
- `macOS/harness2/benchmarks/jb_opencode_runner.py:599–615`

Win 舊 runner 沒有對應的完整 solver CLI 退出碼映射。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:35–43,79–116`。

### 建議核定值

**以子行程是否已成功啟動作為 `3` 與 `6` 的主要邊界。**

| 退出碼 | 名稱 | 定義 |
|---:|---|---|
| 0 | `OK` | solver 成功、交付合規、輸出完整且 marker 有效 |
| 2 | `USAGE` | 參數、任務、路徑或 run 身分無效 |
| 3 | `INTERNAL` | 準備、啟動、沙箱或 runner 內部錯誤 |
| 4 | `TIMEOUT` | 已啟動且逾時，輸出保存完整 |
| 5 | `SOLVER_FAILED` | 程序非零、模型錯誤、權限提示或交付物失敗 |
| 6 | `INCOMPLETE` | 已啟動後受收集輸出、最終結果或 marker 保存不完整 |
| 7 | `PLATFORM_UNSUPPORTED` | 依平台政策拒絕模型步驟，新增提案 |

不使用 `1` 作為單次 solver runner 的一般失敗碼，避免與既有其他 CLI 語意混淆。

#### 判定順序

| 優先序 | 條件 | 回傳 |
|---:|---|---:|
| 1 | 指定平台不允許此模型步驟 | 7 |
| 2 | 參數、任務或路徑無效 | 2 |
| 3 | 未成功建立子行程 | 3 |
| 4 | 已啟動，輸出不完整、結果未發布完成或 marker 缺失／無效 | 6 |
| 5 | 保存完整，但 runner 發生內部錯誤 | 3 |
| 6 | 逾時 | 4 |
| 7 | 非零、錯誤事件、權限提示、交付物不合規 | 5 |
| 8 | 全部成功條件成立 | 0 |

CLI 語法本身無法解析時，仍由參數解析器回 `2`。平台拒絕應在成功辨識出模型操作後、讀取模型設定或建立工作區之前發生。

#### 必測組合

| 情況 | 退出碼 | marker |
|---|---:|---|
| 啟動失敗，`output_complete=false` | 3 | 無 |
| 啟動前無法開啟 stdout | 3 | 無 |
| 程序回 0，交付合規，保存完整 | 0 | 有 |
| 程序回 0，但有 error event | 5 | 有 |
| 程序回 0，但無交付物 | 5 | 有 |
| 非零且保存完整 | 5 | 有 |
| 逾時且保存完整 | 4 | 有 |
| 逾時且輸出截斷 | 6 | 無 |
| 非零且輸出截斷 | 6 | 無 |
| 成功但缺 marker | 6 | 無 |
| 已啟動，最終 `result.json` 無法寫入 | 6 | 無 |
| Windows 拒絕模型步驟 | 7 | 無 |

### Win 端需調整

新增明確的模型步驟拒絕碼及共同結果退出碼解析。既有 demo、sweep、judge 各自的非模型 CLI 退出碼不直接全部改成此表。

### 風險

平台拒絕碼 `7` 是新增介面；外部呼叫端若只認得 `0、2–6`，需要同步更新。

---

# 八、失敗與逾時

## FAIL-01｜權限提示的可靠辨識與退出碼

### 現況與證據

Mac 現行 runner：

- 不使用 `--auto`。
- 使用 OpenCode JSON 事件。
- 辨識頂層 `error` 或含有效 `error` 欄位的事件。
- 略過 `retry` 事件。
- 明確註明無法辨識權限提示。

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:31–32,61–62,305–323,370–385`
- `macOS/docs/jb-opencode-runner-計畫書.md:75–84`

目前目錄沒有提供足以確認 OpenCode 各版本權限事件名稱、欄位及完整事件樣本的證據。

### 建議核定值

1. 以受支援 OpenCode 版本的結構化權限事件為唯一正式辨識來源。
2. 只有經實際事件樣本確認的事件型別及欄位組合才能加入辨識清單。
3. 不以一般文字中的 `permission`、`approve` 或模型自行輸出的句子直接判定。
4. 不送出自動核准回覆。
5. 發現已確認的權限請求後，記錄：

```json
{
  "status": "failed",
  "failure_code": "permission_prompt",
  "failure_reason": "Solver requested interactive permission."
}
```

6. 程序即使回 `0`，仍判 `5`。
7. 若因此卡住直到 timeout，判 `4`；輸出同時不完整，判 `6`。
8. 未取得可驗證事件格式的 OpenCode 版本，不列入已支援的權限辨識版本。

**實作前缺口：** 需要受支援版本的事件樣本，才能制定實際事件比對表。目前不能捏造事件名稱，也不能宣稱現行 runner 已能可靠攔截所有提示。

### Win 端需調整

離線解析相同 `failure_code` 與事件測試樣本；不得為了驗證權限提示而在 Windows 啟動模型。

### 風險

事件格式可能隨 OpenCode 版本變動。只依賴文字比對容易把任務內容誤判成權限請求；只檢查程序退出碼則可能漏判。

---

## FAIL-02｜各 benchmark 的逾時預設與覆寫規則

### 現況與證據

| Benchmark | Mac | Win |
|---|---|---|
| JobBench | runner 預設 1,800 秒 | 舊 runner 固定 300 秒 |
| Lab | launcher 目前直接拋出未具備入口的錯誤 | launcher 引用 `request.timeout_seconds` |
| WorkBuddy | launcher 目前直接拋出未具備入口的錯誤 | launcher 引用 `request.timeout_seconds` |

證據：

- `macOS/harness2/benchmarks/jb_opencode_runner.py:93`
- `macOS/harness2/benchmarks/lab.py:105–107`
- `macOS/harness2/benchmarks/workbuddy.py:103–105`
- `win/harness2/benchmarks/jb_opencode_runner.py:82–88`
- `win/harness2/benchmarks/lab.py:116–122`
- `win/harness2/benchmarks/workbuddy.py:114–120`

Win `RunRequest` 實際定義的是 `timeout`，沒有 `timeout_seconds`。

證據：`win/harness2/substrate/base.py:42–47`。

因此不能把 Win launcher 的參數引用視為已經可用的逾時機制。

### 建議核定值

| Benchmark | 建議預設秒數 | 依據 |
|---|---:|---|
| JobBench | 1800 | Mac 現行 runner |
| Lab | 1800 | 暫用共同預設，無實測證據 |
| WorkBuddy | 1800 | 暫用共同預設，無實測證據 |
| 其他未指定 benchmark | 1800 | 共同預設提案 |

覆寫順位：

```text
本次 CLI／Python 明確指定
    > benchmark 設定
    > 全域 solver 設定
    > 1800.0 秒
```

建議設定名稱：

```text
HARNESS2_SOLVER_TIMEOUT
HARNESS2_JB_SOLVER_TIMEOUT
HARNESS2_LAB_SOLVER_TIMEOUT
HARNESS2_WB_SOLVER_TIMEOUT
```

這四個名稱為新增提案，未找到目前已實作的依據。

- 每一層有效值均遵循 IN-04。
- 明確設定無效時直接報錯，不靜默退回預設。
- 記錄最終生效值於 `result.json.limits.timeout`。
- solver、proposer、judge 的 timeout 分開，不互相套用。

### Win 端需調整

修正 `RunRequest` 欄位引用，採用相同的設定解析規則。Win 不跑模型的限制仍優先於這些預設值。

### 風險

Lab、WorkBuddy 缺乏可用真實執行資料，1,800 秒只是統一介面的初始值，不能據此宣稱符合實際任務耗時。

---

## FAIL-03｜連線失敗是否重試、context 超限回報

### 現況與證據

角色草稿建議：

- 不以模型是否已載入作為離線判斷。
- 只對連線類錯誤重試一次。（角色草稿的原文；**與老闆「不自動重試」規定衝突，本提案不採用**，見下方建議核定值。）
- context 超限不重試，不自行調整或重新載入模型。

證據：`macOS/docs/solver角色-草稿-2026-12-08.md:43–47,73–78`。

Mac runner 現行對 `retry` 事件不立即判失敗，但沒有找到共同 solver 層的明確一次重試控制。

證據：`macOS/harness2/benchmarks/jb_opencode_runner.py:370–385,489–501`。

Mac relay 已有預算預扣、失敗後拒絕後續要求、上游中斷等機制。

證據：`macOS/harness2/benchmarks/openai_relay.py:178–204,272–292,315–347`。

Win 舊 runner 是單次 `subprocess.run()`，未找到相同的 solver 重試契約。

證據：`win/harness2/benchmarks/jb_opencode_runner.py:79–116`。

### 建議核定值

#### 重試矩陣

| 錯誤類型 | 額外重試次數 | `failure_code` |
|---|---:|---|
| 本機模型連線建立被拒絕 | 0 | `connection_refused` |
| 本機模型連線建立逾時 | 0 | `connection_timeout` |
| 連線已建立、回應中途斷線 | 0 | `connection_interrupted` |
| context 超限 | 0 | `context_exceeded` |
| 模型 ID 無效 | 0 | `invalid_model` |
| 認證或授權失敗 | 0 | `authentication_error` |
| relay 預算耗盡（**恢復付費後才適用，本版不生效**） | 0 | `budget_exhausted` |
| relay 拒絕請求（**恢復付費後才適用，本版不生效**） | 0 | `relay_refused` |
| 付費 API 請求失敗（**恢復付費後才適用，本版不生效**） | 0 | `provider_error` |
| 無法可靠分類的錯誤 | 0 | `unknown_model_error` |

標「恢復付費後才適用」的三列只保留作日後核定參考；本版沒有付費執行（見 IN-03A），不得據此實作或啟用付費路徑。

**不自動重試**（老闆規定，審查後修正）：

1. solver 層與 runner 都不得自動重試任何模型錯誤，包含連線建立被拒絕或逾時；錯誤直接以對應 `failure_code` 回報。
2. 是否再跑一次由人工或新的明確呼叫決定；再跑是一次新的嘗試，用新的嘗試識別，保留舊結果。
3. 底層工具（OpenCode 等）自己的重試不由本契約控制；若偵測到底層已重試，只記錄在結果裡（見 `retry_count`），不再疊加。
4. 無法判斷請求是否已送達時，一律當作可能已送達，不重送。

（原提案曾建議「僅限可確認尚未送達的本機連線失敗，等待 1 秒重試一次」；因與「不自動重試」規定衝突，已刪除。）

#### Context 超限結果

```json
{
  "schema_version": 1,
  "task_id": "example/task1",
  "run_id": "example-ns/example/task1/base-0",
  "model": "lmstudio/example-model",
  "status": "failed",
  "returncode": 1,
  "output_complete": true,
  "incomplete_reason": null,
  "failure_code": "context_exceeded",
  "failure_reason": "Model context limit exceeded.",
  "phase": "execute",
  "started": true,
  "retry_count": 0
}
```

此為合成範例，實際 `returncode` 必須保留程序原值，包括 `0`。

- 子行程已啟動且保存完整：退出碼 `5`。
- 輸出保存不完整：退出碼 `6`。
- 不調整 context、不換模型、不重新載入。
- 若上層要寫入 summary，維持 `errors: list[str]`，格式建議：

```text
[context_exceeded] <run_id>: Model context limit exceeded.
```

兩平台 `errors` 現行型別依據：

- `macOS/harness2/core/schedule.py:266`
- `win/harness2/core/schedule.py:263`

### Win 端需調整

支援上述錯誤代碼及合成結果解析。現階段不建立真實模型連線來測試重試次數。

### 風險

目前缺少各模型服務完整的結構化錯誤樣本，無法證明所有錯誤都能被可靠分類。沒有可靠證據時應保留 `unknown_model_error`，避免錯誤重試及重複計費。

---

# 九、Mac／Win 實作邊界

## WIN-01｜Windows 如何拒絕模型步驟

### 現況與證據

文件規定 Win 只能執行非模型步驟。

證據：

- `macOS/docs/solver契約-共同計畫-Mac端草案.md:104–110`
- `macOS/docs/子行程介面.md:52–53`

但程式碼現況如下：

| Win 入口 | 現況 | 證據 |
|---|---|---|
| sweep CLI | 非支援 benchmark 回 `2`，正常流程使用 DemoAdapter、DemoProposer | `win/harness2/cli/run_sweep.py:83–89,119–122` |
| judge CLI | 非支援 benchmark 回 `2`，使用 DemoAdapter | `win/harness2/cli/judge.py:128–145` |
| adapter factory | 仍有 `NotImplementedError` | `win/harness2/cli/_common.py:46–61` |
| proposer | 存在實際 `subprocess.run()` | `win/harness2/core/proposer.py:190–268,274–294,321–370` |
| JobBench runner | 存在呼叫 `run_task.py` 的程式碼 | `win/harness2/benchmarks/jb_opencode_runner.py:79–88` |
| JobBench launcher | 存在啟動 runner 的程式碼 | `win/harness2/benchmarks/jobbench.py:96–121` |
| Lab launcher | 存在實際子行程呼叫 | `win/harness2/benchmarks/lab.py:97–122` |
| WorkBuddy launcher | 存在實際子行程呼叫 | `win/harness2/benchmarks/workbuddy.py:95–120` |

**結論：Win 已有部分 CLI 限制，但不能宣稱所有模型入口都已拒絕。** 存在子行程呼叫程式碼，也不代表目前能成功執行真實模型。

### 建議核定值

#### A. 拒絕範圍

| 操作 | Win 政策 |
|---|---|
| demo、非模型 check、離線報告 | 允許 |
| 任務探索、參數驗證 | 允許 |
| 既有產物與契約格式驗證 | 允許 |
| solver 真實模型 rollout | 拒絕 |
| proposer 真實模型呼叫 | 拒絕 |
| judge 真實模型評分 | 拒絕 |
| 透過 substrate 或 benchmark launcher 直接啟動模型 | 拒絕 |
| OpenAI relay 或其他付費模型呼叫 | 拒絕 |

#### B. 拒絕入口

使用兩層防線：

1. **CLI 層**：辨識到模型操作後立即拒絕。
2. **Python 層**：在所有真正會啟動模型的公開執行入口，再執行共同平台能力檢查。

建議統一介面：

```text
require_model_execution_supported(operation)
```

Win 不支援時拋出：

```text
ModelExecutionUnsupported
```

以上名稱為新增提案。

拒絕必須發生在以下動作之前：

- 建立 run 工作區。
- 存取模型認證或付費 API key。
- 建立模型連線。
- 啟動子行程。
- 嘗試載入、卸載模型。
- 寫入任何表示已執行的 result 或 marker。

#### C. 退出碼及錯誤格式

建議保留專用退出碼 `7`：

```json
{"schema_version":1,"component":"solver","exit_code":7,"phase":"prepare","error_code":"platform_unsupported","message":"Model execution is disabled on Windows.","result_written":false,"task_id":null,"run_id":null}
```

- CLI 回 `7`。
- Python 呼叫端收到明確例外。
- 不回傳成功、空交付物或假造 `RunResult`。
- 不以缺少套件、找不到執行檔、欄位錯誤等意外例外充當政策拒絕。

### Mac 端需調整

- 更新文件中「Windows proposer 已經拒絕」的斷言，改為政策要求及實作狀態分列。
- 共同解析器認得 `platform_unsupported`。
- 保留 Mac 專屬 `sandbox.wrap_solver()` 及 `run_bounded()` 執行路徑。

### Win 端需調整

- 由 Win 端負責共同拒絕函式及所有模型入口的覆蓋檢查。
- 補齊直接 Python 呼叫的拒絕，不能只有 CLI 檢查。
- 以合成資料驗證拒絕時沒有模型呼叫、沒有工作區、沒有 marker。

### 風險

- 只檢查 CLI，直接 import Python 模組仍可能繞過限制。
- 只檢查底層子行程，可能已經讀取金鑰或建立工作區。
- 將平台限制與「尚未實作」混在一起，會使外部呼叫端無法判斷是否應重試。

---

# 十、跨平台契約測試

## 10.1 已知共同規則

**Mac 與 Win 永遠不跑同一個模型。**

本項為老闆本次明示的專案規則；目前提供的目錄內未找到同等完整的書面規定。

因此跨平台驗收只比較 **shape**，不比較模型能力、回覆內容或實際執行結果是否相同。

## 10.2 建議比較項目

| 項目 | 跨平台比較方式 |
|---|---|
| 輸入欄位 | 名稱、必要性、型別、可否為 null |
| `task_id` | 格式規則及驗證結果的形狀 |
| `run_id` | 結構、合法性、扁平名稱演算法 |
| `result.json` | 必要鍵集合、型別、列舉及條件約束 |
| `marker.json` | 必要鍵、型別、發布條件 |
| `api_usage` | 選填物件及內部鍵型別 |
| `reference_files` | 選填字串陣列 |
| stderr | JSON 錯誤物件形狀 |
| 目錄 | 必要相對路徑及條件性檔案 |
| 錯誤分類 | 相同合成案例對應的契約規則 |

## 10.3 不比較項目

- 模型 ID 的實際值。
- 模型權重、量化、推論引擎。
- stdout 或 JSON 事件的文字內容。
- 實際交付物內容及雜湊。
- 實際 token 使用量、費用。
- 回覆長度、推論耗時。
- 真實模型的成功率、分數。
- 真實作業系統的路徑字串、PID、時間戳。
- 不同平台真實模型的退出結果是否一致。

## 10.4 建議共同合成測試案例

下表為驗收提案，**尚未執行**。

| 測試 ID | 合成案例 | 預期驗收 |
|---|---|---|
| CT-01 | 合法 JobBench `task_id` | 兩端接受相同識別字結構 |
| CT-02 | `task_id` 含 `..`、反斜線或絕對路徑 | 拒絕 |
| CT-03 | 合法 `run_id` 含 JobBench 兩段任務名稱 | 扁平目錄格式一致 |
| CT-04 | 空白模型、缺少 provider、空模型 ID | 參數驗證失敗 |
| CT-05 | `timeout` 為 0、負數、NaN、布林值 | 拒絕 |
| CT-06 | 小數秒 timeout、drain | 型別及範圍正確 |
| CT-07 | stdout、stderr 合計正好達上限 | 完整 |
| CT-08 | 合計超限一個 byte | 不完整、`6`、無 marker |
| CT-09 | 成功結果 | 必要鍵及型別完整 |
| CT-10 | 非零但輸出完整 | `failed`、`5`、有 marker |
| CT-11 | 逾時且保存完整 | `timeout`、`4`、有 marker |
| CT-12 | 逾時且 drain 失敗 | `timeout`、`6`、無 marker |
| CT-13 | 啟動失敗 | `launch_error`、`started=false`、`3` |
| CT-14 | `returncode=0` 但確認出現權限提示 | `permission_prompt`、`5` |
| CT-15 | `returncode=0` 但沒有有效交付物 | `no_deliverable`、`5` |
| CT-16 | 最終結果寫入失敗 | 結構化 stderr、無 marker |
| CT-17 | marker 存在但 `run_id` 不符 | 不得重用 |
| CT-18 | 含 `api_usage` 的結果 | 接受選填物件及累計範圍 |
| CT-19 | 含 `reference_files` 的結果 | 接受字串陣列 |
| CT-20 | context 超限 | `context_exceeded`、不重試 |
| CT-21 | 符號連結、junction 或特殊交付物 | 拒絕讀取或驗收 |
| CT-22 | 同 run 身分、不同輸入 | 拒絕覆寫 |
| CT-23 | 未知 schema 版本 | 拒絕當作已支援版本 |
| CT-24 | Win 模型入口 | `platform_unsupported`、無執行副作用 |

Mac 可用非模型的受控假子行程驗證收集器；Win 使用固定合成結果及拒絕測試。

真實模型執行及基準資料測試不列入共同 shape 測試。涉及 SP-4 時仍須遵守專案規定，取得老闆明確同意。

依據：`AGENTS.md`「本專案特有規定」的受控執行條款。

---

# 十一、證據不足及共同審查前缺口

| 缺口 | 目前能確認的事 | 仍需補充的證據 |
|---|---|---|
| OpenCode 權限事件 | 現行 runner 明確表示未辨識 | 受支援版本的真實事件樣本及欄位規格 |
| JobBench 任務命名 | Mac 探索名稱以 `task` 開頭 | 完整資料集是否全部符合 `task[0-9]+` |
| Lab、WorkBuddy 逾時 | Mac launcher 尚無可執行入口 | 真實任務耗時資料 |
| Windows 完整拒絕 | 部分 CLI 有限制；仍存在子行程呼叫 | 全部模型入口的拒絕覆蓋證據 |
| 交付物硬限制 | Mac 已有探索、預覽及 judge 暫存限制 | 合法大型交付物的實際分布 |
| 連線及 context 分類 | 有角色草稿建議及 relay 錯誤處理 | 各供應商可穩定辨識的錯誤樣本 |
| Marker 最終時序 | 已確認現況早於 runner 後處理 | 延後發布後的驗證證據 |
| OpenAI 付費政策 | relay 程式已存在 | 老闆核定的可用模型、預算及啟用範圍 |
| 跨平台只比 shape | 老闆本次明示 | 建議補入正式共同契約 |
| 老闆總表 | `AGENTS.md` 要求先讀 | 本次目錄未提供，無法核對 |

上述缺口均不得以「程式已存在」取代實際驗收證據。

---

# 十二、僅老闆可決定的事項

以下將技術提案中涉及政策、成本、相容性及驗收取捨的事項集中列出，供老闆逐項核定。

## 決策卡 01｜共同契約基準

**問題：** 是否以現行 Mac JobBench runner 作為共同契約基礎？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 採 Mac 現行 JobBench 結構，補齊本文缺口 |
| B | 維持原草案根目錄結構，Mac 回改 |
| C | 另訂全新結構，兩端重新對接 |

**影響：** Mac 改動量、Win 匯入成本、既有成果相容性。

---

## 決策卡 02｜JobBench 任務名稱

**問題：** 第二段是否必須是 `task` 加數字？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 嚴格限定 `task[0-9]+`，核定前檢查資料相容性 |
| B | 維持目前探索規則，只要求以 `task` 開頭 |
| C | 僅要求任務清單存在，不限定 `task` 名稱 |

**影響：** 上游任務相容性及識別字驗證嚴格程度。

---

## 決策卡 03｜模型設定名稱及過渡期

**問題：** Win 舊 `_OC` 環境變數如何處理？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 正式名稱統一為 `HARNESS2_SOLVER_MODEL`，舊名稱提供一版過渡及警告 |
| B | 直接停用 `_OC` 舊名稱 |
| C | 永久支援兩個名稱，另訂衝突順位 |

**影響：** 既有 Windows 設定及維護成本。

---

## 決策卡 04｜OpenAI relay 是否納入正式支援

**問題：** 已存在的付費 relay，在共同契約中採取何種地位？

| 選項 | 內容 |
|---|---|
| **A** | 納入結果格式，Mac 預設關閉，取得明確授權及預算後才可啟用 |
| **B（建議，已依老闆規定修正）** | 第一版契約只支援本機模型；僅保留結果格式欄位，無付費啟用路徑 |
| C | 將 relay 列為 Mac 正式可用供應商，另核定固定模型與預算政策 |

**注意：** 老闆 2026-12-14 暫停使用付費金鑰，A、C 在恢復前不可核准；恢復須老闆另行指示。

**影響：** API 成本、資料外送範圍、使用量紀錄及驗收方式。

若日後恢復並選 A 或 C，仍須由老闆決定實際允許的模型、輸入及輸出 token 預算，以及 ledger 重設權限。現有程式不能代替這些授權。

---

## 決策卡 05｜逾時及輸出限制

**問題：** 是否採用本文統一參數？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | `timeout=1800`、`drain_grace=5`、`max_bytes=50 MiB`，接受本文上下限及覆寫規則 |
| B | 採相同預設，暫不增加本文建議的最大上限 |
| C | 各 benchmark 分別核定數值，未核定者不執行 |

**影響：** 執行時間、磁碟占用，以及 Lab、WorkBuddy 後續接入成本。

---

## 決策卡 06｜交付物容量限制是否屬於成功條件

**問題：** 現行讀取及 judge 暫存限制，要不要升級成 solver 契約的硬限制？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 單檔 20 MiB、合計 300 MiB、最多 1,000 檔，超限判 `5` |
| B | 保留超限原檔，僅限制預覽及 judge，另記錄警告 |
| C | 各 benchmark 自訂交付物容量限制 |

**影響：** 大型 Office 文件可接受性、評分完整性及資源消耗。

---

## 決策卡 07｜重複 run 與失敗成果保留

**問題：** 是否允許成功快取重用？失敗成果如何保留、誰能發起重跑？

| 選項 | 內容 |
|---|---|
| **A（建議，已依老闆規定修正）** | 相同輸入成功重用；失敗封存並保留執行身分，**不自動重跑**，重跑須人工或新的明確呼叫；不同輸入拒絕；不自動刪除 |
| B | 所有重複 `run_id` 一律拒絕 |
| C | 同 A，且每次重跑須老闆逐次確認 |

**影響：** 成本、磁碟占用、重現性及自動化程度。

若允許自動清理，還須另核定保存天數或容量門檻。

---

## 決策卡 08｜新版結果與 marker 發布

**問題：** 是否採用版本化結果及最後發布 marker？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 採 RES-01 完整必要鍵及 MARK-01 最終發布順序，舊資料唯讀 |
| B | 保留四個必要鍵，其餘全部選填，但修正 marker 時序 |
| C | 第一版先沿用現行結果及 marker，另外增加最終完成通知 |

**影響：** 外部讀取介面、舊快取、資料一致性及 Mac 改動量。

---

## 決策卡 09｜錯誤與退出碼

**問題：** 是否同意以程序是否啟動區分 `3` 與 `6`，並保留 Windows 專用拒絕碼？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 未啟動失敗 `3`；已啟動保存失敗 `6`；Win 政策拒絕 `7` |
| B | 同意 `3/6` 邊界，但 Win 拒絕沿用 `2` |
| C | 同意 `3/6` 邊界，但 Win 拒絕沿用 `3` |

**影響：** 外部框架能否區分參數錯誤、暫時性故障及永久平台限制。

---

## 決策卡 10｜權限提示與事件格式

**問題：** 尚未取得可靠權限事件樣本時，是否限制可正式支援的 OpenCode 版本？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | 只核准已有事件樣本可驗證的版本；已知提示回 `5` |
| B | 先維持現行逾時及非零判定，明列尚未完整辨識的限制 |
| C | 權限事件可靠辨識完成前，暫不核准正式模型執行 |

**影響：** 可支援版本及正式執行時程。

三個選項都維持不得使用 `--auto`、不得移除沙箱的既有規則。

---

## 決策卡 11｜連線失敗重試

**問題：** 共同契約是否允許自動重試？

**老闆規定：不自動重試。** 原提案的 A、C 與此衝突，不可核准，已改列為已排除。

| 選項 | 內容 |
|---|---|
| ~~A（原 Mac 建議）~~ | 只重試可確認尚未送達的本機連線建立失敗一次——**已排除**（違反不自動重試規定） |
| **B（建議）** | 所有模型錯誤一律不自動重試；錯誤直接回報，再跑由人工或新的明確呼叫決定 |
| ~~C~~ | 本機及付費連線均可重試一次——**已排除**（違反不自動重試規定，且付費金鑰暫停） |

**影響：** 模型可用率、執行時間、重複副作用及 API 成本。

---

## 決策卡 12｜第一版核定及派工範圍

**問題：** 本次共同契約第一版要涵蓋哪些 benchmark？

| 選項 | 內容 |
|---|---|
| **A（Mac 建議）** | JobBench 正式定義全部契約；Lab、WorkBuddy 先採用共同欄位及預設，執行能力另案核定 |
| B | 三個 benchmark 必須同時完成契約及執行驗收 |
| C | 第一版只處理 JobBench，其餘完全延後 |

**影響：** 共同審查規模、派工順序及驗收時程。

**所有選項均維持既有邊界：Mac 模型步驟必須受沙箱限制，Win 僅執行非模型步驟，兩平台永遠不跑同一個模型，跨平台契約測試只比較 shape。**
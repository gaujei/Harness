# Harness² macOS 本機版

把 Harness²（遞迴式 agent harness 最佳化）移植到 macOS，改用本機模型執行：

- 模型服務：LM Studio 的 OpenAI 相容端點（預設 `http://127.0.0.1:1234/v1`）
- 執行器：OpenCode（`opencode run`），在 macOS 沙盒（`sandbox-exec`）內執行，寫入範圍限制在工作目錄
- 提案後端另支援 `ChannelSpec(kind="claude_cli", model="claude-sonnet-4-20250514")`，使用 PATH 上的 `claude`，僅支援 Claude 訂閱登入。若使用者設定含有 API 金鑰輔助程式、API 金鑰或其他驗證設定，後端會拒絕啟動。子程序只會繼承允許清單中的環境變數。執行時透過 `--model` 傳入 `ChannelSpec.model`。預設停用內建工具，並保留 Claude CLI 的權限檢查。設定 `skip_permissions=True` 可啟用工具並略過權限檢查，稽核檔會記錄此設定。
- 可執行的範圍：內建的 `demo` 任務（帳本加總）與 JobBench（`jb`），都走 `run → judge → report` 流程

`jb` 需要另外準備資料集與官方評審程式（本 repo 不附，見下方 JobBench 說明），真實執行要加 `--allow-real-run`。`wb`、`lab` 在 macOS 不執行，見「已知限制」。

## 需求

- macOS（OpenCode 提案後端需要 `/usr/bin/sandbox-exec`）
- Python 3.12 或 3.13
- [LM Studio](https://lmstudio.ai/)，已下載並載入一個模型
- [OpenCode](https://opencode.ai/)（本專案以 v2.4.1 測試）

## 安裝

```bash
cd git/macOS
python3.13 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/pip install pytest        # 只有要跑測試時才需要
.venv/bin/harness2 --help
```

之後的指令都用 `.venv/bin/harness2`，或先 `source .venv/bin/activate`。

## LM Studio 設定

1. 在 LM Studio 下載模型，本專案測試過的是 `lmstudio-community/qwen3.6-35b-a3b-mlx`。
2. 不需要手動載入模型。Harness² 依請求的模型 id 由 LM Studio 即時載入；請勿用 `lms load`、`lms unload` 或伺服器 API 手動載入或卸載。
3. 開啟本機伺服器（Developer 頁籤 → Start Server），預設埠號 1234。
4. 確認伺服器與模型可用：

   ```bash
   curl -s http://127.0.0.1:1234/v1/models
   ```

   回傳的 `data[].id` 必須包含你要用的模型 ID。proposer 在呼叫前會檢查這一點，找不到會直接報錯。

若伺服器不在預設埠，設定 `HARNESS2_LOCAL_BASE_URL`（見下表）。

## 快速開始

先確認環境：

```bash
.venv/bin/harness2 check-env
```

跑內建的 demo（不需要模型，腳本化的 proposer）：

```bash
.venv/bin/harness2 demo --output runs/demo --k 2
```

跑完整的 sweep → 評分 → 報告：

```bash
OUT=runs/sweep
.venv/bin/harness2 run    --bench demo --k 2 --modes parallel,sequential --output $OUT
.venv/bin/harness2 judge  --bench demo --k 2 --modes parallel,sequential --output $OUT
.venv/bin/harness2 judge  --bench demo --k 2 --modes parallel,sequential --bases --output $OUT
.venv/bin/harness2 report --bench demo --k 2 --modes parallel,sequential --output $OUT
```

輸出位置：

| 檔案 | 內容 |
|------|------|
| `$OUT/sweep.json` | sweep 的摘要（每個 domain、每個任務的狀態） |
| `$OUT/runs/<ns>/<task>/summary.json` | 每個任務的 base、各模式的候選與選擇結果 |
| `$OUT/runs/<ns>/judged.json` | 被選中的執行結果的評分 |
| `$OUT/runs/<ns>/base_judged.json` | 參考執行的評分（`--bases`） |
| `$OUT/report.txt` | 報告文字 |

`--dry-run` 可以只預覽任務順序，不寫入任何檔案：

```bash
.venv/bin/harness2 run --bench demo --dry-run
```

## 指令

| 指令 | 狀態 | 說明 |
|------|------|------|
| `demo` | 可用 | 本機帳本 demo，不需模型 |
| `run` | 可用（`--bench demo`、`--bench jb`） | 執行 sweep，寫入 `sweep.json`；`jb` 會真的啟動 solver，必須加 `--allow-real-run`（`--dry-run` 不用） |
| `judge` | 可用（`--bench demo`、`--bench jb`） | 評分被選中的結果（或 `--bases` 評分參考結果） |
| `report` | 可用（`--bench demo`、`--bench jb`） | 輸出報告文字 |
| `check-env` | 可用 | 檢查 macOS 版本、Homebrew、Xcode CLT、git |
| `check` | 可用（僅 `--bench demo`） | 檢查 Python、opencode、`sandbox-exec`、LM Studio；若設定了模型，還檢查該模型是否可用。任一必要項目失敗時回傳 1 |
| `setup` | 可用（僅 `demo`） | 同 `check` 的檢查，**不安裝任何東西**（demo 不需要安裝） |
| `status` | 可用 | 環境檢查，以及 LM Studio 目前已載入的模型 |
| `switch`、`unload` | 已停用 | 不在本 repo 內 |
| `bridge` | 未移植 | 僅保留介面，會印出說明並回傳 1 |
| `setup jb\|lab\|wb`、`check --bench jb\|lab\|wb` | 上游專用 | 印出說明並回傳 2 |

## 環境變數

| 變數 | 預設 | 用途 |
|------|------|------|
| `HARNESS2_LOCAL_BASE_URL` | `http://127.0.0.1:1234/v1` | LM Studio 端點 |
| `HARNESS2_IMPROVER_MODEL` | （空） | proposer 使用的模型 ID，例如 `lmstudio-community/qwen3.6-35b-a3b-mlx` |
| `HARNESS2_OPENCODE_BIN` | `opencode`（從 PATH 找） | OpenCode 執行檔路徑 |
| `HARNESS2_JUDGE_MODEL` | （空） | JobBench 評審模型 ID；沒設定就不評分 |
| `HARNESS2_JUDGE_BASE_URL` | 同 `HARNESS2_LOCAL_BASE_URL` | 評審的 OpenAI 相容端點。指向別台主機時，交付物和評分標準會傳過去 |
| `HARNESS2_JUDGE_API_KEY` | （空） | 評審端點的金鑰；端點在本機時不需要 |
| `HARNESS2_JB_JUDGE_PYTHON` | `dependencies/job-bench-eval/.venv/bin/python` | 執行 JobBench 官方評審程式的 Python |

JobBench 的評分使用官方的 `eval/judge.py`（放在 `dependencies/job-bench-eval/`，本 repo 不附）：

- 必須套用上游的修補檔（`tests/fixtures/job-bench-eval/job-bench-eval-judge.diff`），否則會拒絕評分。
- 評審用的 Python 需要 `openai`、`pandas`、`openpyxl`、`mammoth>=1.11.0`、`pdfplumber`、`python-pptx`；缺任何一個會拒絕評分，因為官方評審遇到缺套件時不報錯，會把錯誤訊息當成交付物打 0 分。
- 評審模型讀取交付物時用的記憶體上限是 4 GiB，同時最多跑 2 個評審。
- 沒有分數（`None`）和 0 分不同：評審失敗、環境不齊、任務根本沒跑起來都是沒有分數。

**solver 的文件套件**：題目多半要交 Excel、Word、PDF，沙箱裡的 solver 不能自己安裝套件。建一個獨立的虛擬環境（位置固定為 `dependencies/jb-solver-venv`，它和專案內的上層目錄都不能是符號連結）：

```bash
python3.13 -m venv dependencies/jb-solver-venv
dependencies/jb-solver-venv/bin/python -m pip install openpyxl python-docx python-pptx reportlab pdfplumber pandas matplotlib
```

有 `pyvenv.cfg` 時，solver 可以讀（不能寫）這個目錄，並排在 `PATH` 最前面；目錄與家目錄、資料集、執行結果重疊時會拒絕啟動。裡面不要放任何私人內容。沒有這個環境時行為照舊。

**題目要求自行搜尋的資料**：solver 沒有網路。資料集附的 `files_required_to_search/` 會複製到 solver 的 `reference/`，提示詞會說明；同一層的評分標準不會給。這比官方條件寬鬆（不用自己找資料），這類成績**不能直接和官方或上游比較**；`result.json` 的 `reference_files` 記錄給了哪些檔案。

**OpenAI 模型（付費）**：`openai/<id>` 經本機轉送程式使用，沙箱不開對外網路、金鑰不進沙箱；需設定讀金鑰的描述符與用量上限，見 `docs/jb-solver-隔離方案.md`。題目內容會送到 OpenAI。

指令列：`harness2 run|judge --bench jb --dataset <資料集目錄> --output <目錄>`（`--dataset` 預設是 `dependencies/job-bench-eval/dataset/main`）；`report --bench jb --output <目錄>` 只讀已評分的檔案，不需要資料集，也沒有 `--dataset`。
`run` 沒加 `--allow-real-run` 會拒絕執行；找不到資料集回傳 3；`judge` 沒有分數的列會記成錯誤並回傳 1。

## 測試

**注意：** solver 沙箱測試要求直譯器不在家目錄內。虛擬環境放在家目錄下時，直接用 `.venv/bin/pytest` 會有約 44 個沙箱相關測試失敗（不是程式錯誤）。改用系統 Python 載入虛擬環境的套件：

```bash
PYTHONPATH="$PWD/.venv/lib/python3.13/site-packages" python3.13 -m pytest -q
```

2026-12-17 實測：813 通過、1 個依預設不跑。以下為一般用法：

```bash
.venv/bin/pytest -q                 # 預設不跑 live 測試
.venv/bin/pytest -q -m live         # 需要 LM Studio 在運作；沒有時會顯示 skipped
```

`live` 測試會呼叫真實的本機模型，測試 `Proposer.call()` 能否寫出檔案。

## 本機模型的開發流程（給開發者）

`scripts/run_local_task.py` 讓本機模型依計畫書的任務編號（例如 `PR-01`）修改程式碼。它以 OpenCode 執行，權限限制在 repo 內，禁止 shell，只允許編輯。測試由審查端執行，不由本機模型執行。詳見 `docs/開發計畫書.md` 與 `docs/接手計畫.md`。

## 已知限制

- **上游專用的基準**：`wb`、`lab` 需要上游的 `dataset/` 目錄。這些模組仍可匯入，但不會執行。
- **`setup jb`、`check --bench jb`** 沒有移植；`jb` 的資料集與評審環境要自己準備。
- **跨機接頭（`harness2/mesh/`）** 是草稿，沒有任何 `harness2` 指令使用它，也沒有對真實後端驗收。
- **`switch`、`unload`** 已停用（手動載入/卸載模型的功能不啟用）。`status` 的模型列表直接向 LM Studio 查詢。
- **OpenCode 不要裝在家目錄下**，除非它是單一執行檔：proposer 的沙盒讀不到家目錄，啟動器要讀旁邊的檔就會啟動失敗。
- **OpenCode 沙盒只支援 macOS**：OpenCode 提案後端需要 `sandbox-exec` 才能執行。
- **Windows** 目錄 `git/win` 有自己的移植，本 README 只描述 macOS 版。

## 專案結構

```
git/macOS/
├── harness2/
│   ├── cli/            # harness2 指令（demo、run、judge、report、check-env 等）
│   ├── core/           # 核心：proposer、sandbox、schedule、selection、recursion、judge、report
│   ├── platform/       # 平台相關：環境檢查、LM Studio 端點、model_manager
│   ├── substrate/      # 執行器介面（OpenCode）
│   ├── benchmarks/     # 基準的 adapter（jb 可用；lab、wb 為上游專用）
│   ├── mesh/           # 跨機接頭草稿（排隊、回覆終態、取消紀錄）
│   ├── third_party/    # 第三方檔案（jb_runner，附授權與出處）
│   ├── demo.py         # 本機帳本 demo 的 adapter 與腳本化 proposer
│   └── config.py       # 環境變數與路徑
├── scripts/
│   └── run_local_task.py   # 開發用：以本機模型執行計畫書中的任務
├── tests/              # pytest 測試
├── docs/
│   ├── 開發計畫書.md   # 移植計畫與任務紀錄
│   ├── 接手計畫.md     # 接手指引
│   └── 跨機接頭-*.md   # 跨機接頭的草稿與說明
├── pyproject.toml
└── README.md
```

## 授權

Apache-2.0（與上游 Harness² 相同）。

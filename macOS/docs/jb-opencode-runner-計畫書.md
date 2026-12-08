文件等級：待老闆核定（等級採總表正文 D0～D5；未核定前不得派工）

# 派工稿／計畫書：JobBench OpenCode runner（T1～T6）

狀態：計畫草稿，待實作、定級及審查；未具派工條件。依 BENCH-B「完整移植」決定，本計畫屬於 jobbench 的最小執行路徑。
日期：2026-12-09
依據：原 JobBench OpenCode runner 實作計畫書；`macOS/docs/開發計畫書.md` 的 BENCH-B；格式參考 `Windows/docs/派工稿-任務2-WIN-BUILD-02.md`。
基底提交：待確認；目前工作樹 HEAD 為 `4cda2fdb7947f735be766a67cd974c514b5702e7`，不代表已核定為派工基底。
分支：派工分支及其起點待確認；目前工作樹為 `jb-opencode-runner`。

## 老闆原話

待老闆填入。只有老闆可填；格式為「老闆 YYYY-MM-DD 原話：『……』，出處：……」。找不到原文就留待補，不得以轉述冒充原話。

原話：待老闆填入
出處：待老闆填入

## 文件等級與任務定級（待核定）

- 文件等級：待老闆核定（D0～D5，總表正文用語）。
- 任務定級：由 JEV 提出，老闆核定。

| 任務 | JEV 建議等級 | 老闆核定 |
|---|---|---|
| T1 假的 opencode 執行檔 | 待 JEV 提出 | 待老闆核定 |
| T2 run_rollout | 待 JEV 提出 | 待老闆核定 |
| T3 marker 規則 | 待 JEV 提出 | 待老闆核定 |
| T4 入口與退出碼 | 待 JEV 提出 | 待老闆核定 |
| T5 launcher 與 adapter | 待 JEV 提出 | 待老闆核定 |
| T6 package-data | 待 JEV 提出 | 待老闆核定 |

## 一句話

讓 JobBench 的一個 rollout 在獨立 run 目錄執行任務，保存輸出與交付物，並依 `run_bounded` 規則發布 marker。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | JobBench OpenCode runner |
| 任務 | T1～T6，依序執行；正式任務 ID 待確認 |
| 難易 | 採總表正文 D0～D5。T1～T6 的等級由 JEV 提出，老闆核定；未核定前不得派工 |
| 作者（工人） | 由 JEV 依定級提出人選，老闆確認 |
| 審查 | 計畫審查者：須與作者不同，等級高一級（最高級則同級）；最終獨立審查者：由 JEV 依定級提出，老闆確認 |
| 分支 | 派工分支及起點待確認；不推送、不碰 main |
| 時限 | 作者與審查時限待確認；開始時間待實際執行時記錄 |
| 能否拆單 | 已列 T1～T6；各任務能否再拆及是否拆單待評估與裁定 |

## 目的

讓 JobBench 的一個 rollout 能在獨立 run 目錄中，以 OpenCode 執行一個任務，產生 `stream.jsonl` 與 `deliverable/`，並經 `run_outcome.run_bounded` 發布 marker。

## 範圍外

`score` 判分的新實作（沿用既有 `compute_score`，見「待確認及派工阻塞」）、真實 OpenCode／模型執行（測試一律使用假的執行檔）、codex 路徑、lab 與 workbuddy。

## 給工人的話（說人話）

- 依序處理 T1～T6；設計依第 3 節，逐項依審核表驗證。
- 測試只使用假的執行檔，不呼叫真實 opencode、任何模型或連網；不下載資料或安裝依賴。
- 不提交；遇到待確認事項或原設計與既有介面衝突時停下回報，不自行假定。
- 下列「大概改哪裡」是規劃，不等於已核定的修改檔案清單；派工前須確認實際允許修改的檔案。

## 2. 已有的前提

- `harness2/third_party/jb_runner/harness_baseline_oc/`：上游 baseline harness，含 `systemprompt.md`（commit `4cda2fd`）。
- `harness2/core/run_outcome.py`：`run_bounded` 與 marker 規則（commit `3dff01d`）。
- `harness2/core/sandbox.py`：`wrap_solver`（commit `1844896`）。
- `harness2/substrate/opencode.py`：`_scrub_env`、`_provider_keys`。
- `harness2/benchmarks/jobbench.py`：adapter 已能列出任務、讀取 `TASK_INSTRUCTIONS.txt`、回傳 `task_folder`。

## 3. 設計

### 3.1 run 目錄格式（已決定）
```
<run_dir>/
  task/          任務輸入（複製自 task_folder）
  harness/       baseline harness（複製自 third_party）
  deliverable/   交付物（由 OpenCode 寫入）
  stream.jsonl   OpenCode 的 JSON 事件串流（即 stdout）
  result.json    run_bounded 寫入
  marker.json    僅在輸出完整時由 run_bounded 發布
```

### 3.2 執行
- `run_rollout(task_folder, run_dir, *, model, base_harness, timeout, drain_grace, max_bytes)`。
- 命令：`opencode run --format json -m <model> <提示詞>`，提示詞取自 `task/TASK_INSTRUCTIONS.txt`，並要求交付物寫入 `deliverable/`。
- 一律經 `sandbox.wrap_solver` 包裝，寫入範圍限制在 run 目錄。
- 經 `run_bounded` 執行；環境只保留提供者金鑰（沿用 `_scrub_env`、`_provider_keys`）。

### 3.3 無人值守的權限（已決定：不使用 `--auto`）
- 不使用 `--auto`。接受可能因權限提示而卡住的風險。
- 執行時遇到權限提示，視為未完成（見 3.5 的退出碼 4 或 5），不得自動核准。
- 不得為了避免卡住而移除沙箱或放寬權限。
- 若日後要評估 `--auto`，須先核實效果與防護證據，另行決定。

### 3.4 網路
JobBench 的資料公開於 Hugging Face，RUBRICS 可能被 solver 取得。本計畫不實作網路封鎖，列為風險（見第 6 節）。

### 3.5 入口
- `python -m harness2.benchmarks.jb_opencode_runner <task_id> <model> <run_dir>`。
- 退出碼（已決定採細分）：
  - 0：solver 成功結束，輸出完整保存，marker 已發布。
  - 2：參數或 task_id 無效。
  - 3：啟動失敗或內部錯誤。
  - 4：執行逾時（輸出仍會盡量保存，marker 是否發布依 run_outcome 規則）。
  - 5：solver 非零結束（含權限提示卡住後被判定失敗的情況）。
  - 6：輸出不完整、stream 保存失敗或 marker 未發布。
- 多種錯誤同時發生時，優先回傳 6；詳細原因寫入 result.json。
- marker 只證明輸出保存完整，不代表 solver 成功；成功與否以退出碼與 result.json 的狀態為準。

### 3.6 adapter 與 launcher
- `_JobBenchLauncher.__call__`：對每個 run_id 呼叫 `run_rollout`，回傳 run 目錄清單。model 由 adapter 建立 launcher 時傳入（`config.SOLVER_MODEL_OC`）。
- `base_harness()`：回傳 `harness2/third_party/jb_runner/harness_baseline_oc`。
- `validate_tree()`：harness 必須含 `systemprompt.md`。
- `delivered`、`trajectory`、`deliverable_text`、`deliverable_files`：依 3.1 的格式實作。

### 3.7 打包（package-data）
`pyproject.toml` 加入 package-data，讓 `harness2/third_party/**`（含 LICENSE、PROVENANCE.md）進入 wheel。以 setuptools 在本機建 wheel，確認內容（不連網）。

## 原子任務

依序執行；測試名稱為派工時要建立或對應的名稱，並非已存在或已通過的測試。

### 任務 1：假的 opencode 執行檔（T1）

- 做什麼：以 Python 腳本印 JSON 事件並寫入 `deliverable/`；測試可單獨呼叫。
- 大概改哪裡：`macOS/tests/`。
- 難度：待 JEV 定級及老闆確認。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | 在測試工作目錄單獨呼叫假執行檔 | 印出 JSON 事件，並寫入 `deliverable/` | 測試 `test_fake_runner_standalone` |
| 1-2 | 異常 | 假執行檔的非零結束情境 | 程序以非零結束，供後續測試使用 | 測試 `test_fake_runner_nonzero` |

### 任務 2：run_rollout（T2）

- 做什麼：複製、包裝、執行，寫入 stream 與 deliverable；依 3.1、3.2 和 3.3。
- 大概改哪裡：`macOS/harness2/benchmarks/jb_opencode_runner.py`、`macOS/tests/`。
- 難度：待 JEV 定級及老闆確認。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | 有任務資料及 baseline harness，假執行檔成功 | 目錄內容、JSON stream 與 deliverable 符合 3.1；經沙箱與 `run_bounded` 執行 | 測試 `test_rollout_success` |
| 2-2 | 異常 | 假執行檔非零結束 | 記錄非零結果，不當作成功結束 | 測試 `test_rollout_nonzero` |
| 2-3 | 異常 | 假執行檔超過 timeout | 記錄逾時結果 | 測試 `test_rollout_timeout` |
| 2-4 | 攻擊 | 假執行檔嘗試寫入 run 目錄外 | 依 3.2 的沙箱寫入限制，外部不產生目標檔案 | 測試 `test_rollout_sandbox_blocks_external_write` |

### 任務 3：marker 規則（T3）

- 做什麼：marker 只在輸出完整後發布。
- 大概改哪裡：`macOS/harness2/benchmarks/jb_opencode_runner.py`、`macOS/tests/`。
- 難度：待 JEV 定級及老闆確認。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | 輸出完整的假執行檔 | 依 `run_bounded` 規則發布 marker | 測試 `test_marker_complete_output` |
| 3-2 | 異常 | 輸出超過 `max_bytes` 而截斷 | 無 marker | 測試 `test_marker_absent_on_truncation` |
| 3-3 | 異常 | 模擬輸出寫入失敗 | 無 marker | 測試 `test_marker_absent_on_write_failure` |

### 任務 4：入口與退出碼（T4）

- 做什麼：實作 3.5 的 `__main__` 入口及退出碼。
- 大概改哪裡：`macOS/harness2/benchmarks/jb_opencode_runner.py`、`macOS/tests/`。
- 難度：待 JEV 定級及老闆確認。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | 有效 task_id、model、run_dir，且 marker 已發布 | 入口退出碼為 0 | 測試 `test_runner_cli_marker_exit_zero` |
| 4-2 | 異常 | 輸出不完整，marker 未發布 | 入口退出碼非零 | 測試 `test_runner_cli_no_marker_exit_nonzero` |
| 4-3 | 攻擊 | 含 `..` 路徑片段的 task_id | 既有 adapter 檢查拒絕該 task_id，不執行任務 | 測試 `test_runner_cli_rejects_traversal_task_id` |

### 任務 5：launcher 與 adapter（T5）

- 做什麼：實作 `_JobBenchLauncher.__call__`、`base_harness`、`validate_tree`、`delivered`、`trajectory`、`deliverable_text`、`deliverable_files`；依 3.6。
- 大概改哪裡：`macOS/harness2/benchmarks/jobbench.py`、`macOS/tests/`。
- 難度：待 JEV 定級及老闆確認。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 5-1 | 正常 | 每個 run_id 使用假執行檔完成 rollout | launcher 回傳 run 目錄清單；adapter 依 3.1 讀出交付物與 trajectory | 測試 `test_jobbench_launcher_fake_end_to_end` |
| 5-2 | 異常 | harness 缺少 `systemprompt.md` | `validate_tree()` 不認定為有效 harness | 測試 `test_jobbench_validate_tree_missing_systemprompt` |
| 5-3 | 攻擊 | 含 `..` 路徑片段的 task_id | 既有 adapter 檢查拒絕該 task_id | 測試 `test_jobbench_rejects_traversal_task_id` |

### 任務 6：package-data（T6）

- 做什麼：在 `pyproject.toml` 加入 package-data，本機建 wheel 並確認 third_party 內容；依 3.7。
- 大概改哪裡：`macOS/pyproject.toml`、`macOS/tests/`。
- 難度：待 JEV 定級及老闆確認。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 6-1 | 正常 | 本機已有 setuptools 與 wheel，以不連網方式建 wheel | wheel 清單含 `LICENSE`、`PROVENANCE.md`、`systemprompt.md` | 測試 `test_wheel_contains_jb_runner_package_data` |
| 6-2 | 異常 | 對照缺少上述任一檔案的 wheel 清單 | 檢查失敗並指出缺少的檔案 | 測試 `test_wheel_check_rejects_missing_package_data` |

## 共同驗收

### 5. 驗收
- 整個 macOS 套件以 Python 3.13 通過。
- 測試不呼叫真實 opencode、不呼叫任何模型、不連網。
- 不 commit；完成後回報測試結果與 wheel 檢查指令與輸出。
- 每項任務執行對應審核表；全套測試、wheel 建置及清單檢查的確切離線命令待確認，不得以安裝依賴補足。
- 案例數不得減少、突變測試及卡片格式檢查的適用方式與命令待確認；未確認前不得宣稱共同驗收通過。

## 6. 風險與未涵蓋
- `--auto` 的權限風險（見 3.3）。
- solver 可能經網路取得 RUBRICS（見 3.4）。
- `compute_score` 沿用既有實作（已決定，選項 A），本計畫不改其行為；它依 run 狀態給分，不等同於 rubric 判分。
- 真實執行需要老闆同意，本計畫不含。

## 審查

- 作者：待指派及確認。
- 計畫審查：待指派高一級、不同人的審查者；檢查邊界是否完整、是否須拆單或縮小範圍。
- 子計畫最終獨立審查：人選及等級待確認；不得由作者自審。審查前未完成的定級、欄位與衝突不得視為已通過。

## 重做規則

依最新失敗流程：第一次失敗由同一作者修正；第二次依定級與規則處理升級、換人或評估拆單；第三次停下，依規則交老闆決定。退件與失敗分開計數，拆單不得自行決定。

## 完成定義

T1～T6 審核表及共同驗收通過，附測試證據與 wheel 檢查命令及輸出，並完成獨立審查；本次原計畫要求不 commit。專案對合併 develop 的完成條件仍適用，但本次不授權提交或合併，不得將未合併的成果宣稱為專案完工。

## 交件

用卡片格式回報改動、測試結果、wheel 檢查指令與完整輸出，以及阻塞或未確認事項；不 commit。

## 待確認及派工阻塞

- 文件等級未定；第一行尚非四個已核定等級之一，格式門檻未通過，不得派工。
- 老闆原話、正式任務 ID、各任務難度、作者、審查者、時限、派工分支、基底提交及允許修改檔案清單均未定。
- 派工人選規則已定（見七欄接案單），實際人選待 JEV 提出、老闆確認。
- 3.3 已決定不使用 `--auto`（見 3.3）。
- `run_bounded` 目前寫入 `stdout.txt`／`stderr.txt`，而 3.1 要求 `stream.jsonl`；如何銜接及確保 marker 發布時 stream 已完整，原計畫未交代。
- 退出碼已採細分方案（見 3.5）。
- `compute_score` 已決定保留既有實作（選項 A）。其給分規則與 rubric 判分的關係仍須在判分任務中確認。
- 共同驗收的離線建置、案例數、突變測試及卡片格式命令，以及測試名稱與既有測試的對應，待確認。

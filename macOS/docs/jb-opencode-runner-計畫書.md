文件等級：待老闆核定（D0～D5，總表正文用語；未核定前不得派工）


# 計畫書：JobBench OpenCode runner（T1～T6）

**狀態：計畫草稿；未具派工條件。**  
**正式任務 ID：待填。**  
**派工分支：待填。**  
**基底提交：待填。**

本稿只提出實作與驗收草案。測試名稱、命令和介面均未執行或驗證；不代表功能已完成。

## 老闆原話

- 原話：待老闆填。
- 日期：待老闆填。
- 出處：待老闆填。

只填老闆原文，不以轉述冒充。

## 目的

讓 JobBench 的單次 rollout 在獨立 run 目錄執行，保存 OpenCode 事件串流和交付物，並由 `run_bounded` 依輸出完整性發布 marker。

本案是 BENCH-B「完整移植」中的最小執行路徑，不代表整個 JobBench 已完成移植。

## 範圍外

- 新增 rubric 判分；**保留既有 `compute_score` 的行為**。
- 真實 OpenCode、模型或基準資料的執行。
- 下載資料、安裝依賴、連網測試。
- Codex、lab、workbuddy 路徑。
- 網路封鎖實作。
- 修改上游唯讀副本。
- 本次提交、推送或合併。

真實基準執行另須老闆明確同意、隔離環境與網路封鎖；不得在主環境下載基準資料或安裝依賴。

## 派工與前置條件

| 欄位 | 內容 |
|---|---|
| 文件等級 | 待老闆核定 |
| T1～T6 定級 | 待 JEV 提出、老闆核定；均為待填 |
| 作者 | 待 JEV 依定級提出、老闆確認；人選待填 |
| 計畫審查者 | 待填；與作者不同，等級高一級，作者為最高級時同級 |
| 最終獨立審查者 | 待 JEV 依定級提出、老闆確認；人選與等級待填，不得由作者自審 |
| 派工分支及基底提交 | 均待填；不得把目前工作樹資訊當成已核定基底 |
| 時限 | 待填 |
| 可否拆單 | 待評估及裁定；不得自行拆單派工 |
| 允許修改檔案清單 | 待核定；下文路徑均為規劃，不是授權清單 |

同專案同時一件事、一位工人。任務依 T1→T6 順序進行；前項未通過不得進下一項。計畫審查須先解決未通過或有條件的項目，才可派工。

本稿第一行尚非已核定的四種文件等級之一；老闆原話、定級、人選、分支、基底及下列介面阻塞均未完成，**不得派工**。

## 已決定的執行契約

以下為已決定的部分。標為「阻塞」的項目未決，派工前必須解決，不得自行假定。

### run 目錄

```text
<run_dir>/
  task/           任務輸入，複製自 task_folder
  harness/        本次使用的 harness
  deliverable/    solver 交付物
  stream.jsonl    solver stdout 的 JSON 事件串流
  result.json     run_bounded 執行結果
  marker.json     僅輸出完整時發布
```

`run_bounded` 目前另使用 `stdout.txt`、`stderr.txt`；是否保留這些檔案及如何銜接 `stream.jsonl`，見下方阻塞事項。

### 執行與權限

- 命令形式：`opencode run --format json -m <model> <提示詞>`。
- 提示詞讀自 `task/TASK_INSTRUCTIONS.txt`，並要求交付物寫入 `deliverable/`。
- 一律經 `sandbox.wrap_solver` 包裝，OS 沙箱寫入範圍限制在 run 目錄；沙箱不可用就停止，不得降級成無沙箱執行。
- 以 `run_bounded` 控制執行時間及輸出收集。
- 沿用 `_scrub_env`、`_provider_keys`，保留必要環境變數及對應提供者設定。
- **實作前置修正：** 目前 `sandbox.wrap_solver` 回傳的是 `dict(os.environ)` 加上 TMPDIR，即完整繼承的環境，未做清理。必須先修正為只保留白名單變數，才可接上 runner；在此之前不得使用 `wrap_solver` 執行 solver。
- **不使用 `--auto`，不自動核准權限。** 遇到權限提示即視為未完成：逾時可回傳 4，非零結束可回傳 5；不得因程序退出碼為 0 就忽略已知權限提示。
- 不得為避免卡住而移除沙箱或放寬權限。權限提示的可靠辨識方式尚未確定，是派工阻塞；不得宣稱已處理所有提示。

### 入口與退出碼

```text
python -m harness2.benchmarks.jb_opencode_runner <task_id> <model> <run_dir>
```

| 退出碼 | 意義 |
|---|---|
| 0 | solver 成功結束、輸出完整保存，且 marker 已發布 |
| 2 | 參數或 `task_id` 無效 |
| 3 | 啟動失敗或內部錯誤 |
| 4 | 執行逾時；盡量保存輸出，marker 依 `run_bounded` 規則決定 |
| 5 | solver 非零結束，包括權限提示後被判定失敗 |
| 6 | 輸出不完整、`stream.jsonl` 保存失敗或 marker 未發布 |

**多種錯誤同時發生時，6 優先。** 其他錯誤同時發生的完整排序尚未決定，不得自行擴充為已核定規則。

`run_bounded` 在啟動失敗時是否同時標記輸出不完整，**尚未驗證**；須由審查確認後，才能依上述優先序決定是否回傳 6。若在輸出收集前即發生啟動或內部錯誤，且尚無可判定的輸出完整性結果，回傳 3 的具體邊界須在派工前確認。

詳細原因盡量寫入 `result.json`；若連結果檔都無法寫入，須以 stderr 回報，不能假稱已記錄。

**marker 只證明輸出保存完整，不代表 solver 成功。** 非零退出或逾時仍可能有 marker；成功與否以退出碼及 `result.json` 狀態判斷。

## 介面草案

以下為待審查的簽名與回傳契約；與現有程式或核定介面衝突時停止，不自行改變既有呼叫契約。

```python
def run_rollout(
    task_folder: Path,
    run_dir: Path,
    *,
    model: str,
    base_harness: Path,
    timeout: float,
    drain_grace: float,
    max_bytes: int,
) -> dict:
    """回傳 run_bounded 的結果字典；正常情況與 result.json 對應。"""
```

- 結果至少沿用現有 `status`、`returncode`、`output_complete`、`incomplete_reason`。
- 準備階段失敗、結果檔寫入失敗及權限提示辨識的回傳／例外方式待確認。
- `run_dir` 須由本次獨占；既有內容、重複 run 與清理政策待確認，不得覆寫既有成果。
- 來源目錄與目的目錄的路徑及符號連結安全政策須先核定。

```python
def main(argv: list[str] | None = None) -> int:
    """解析入口參數，回傳上表退出碼；模組入口以該值結束。"""
```

```python
def create_launcher(self, install: Install) -> Launcher: ...
```

```python
class _JobBenchLauncher:
    def __call__(self, request: RunRequest, install: Install) -> list[Path]:
        """依 request.run_ids 次序回傳各自的 run 目錄。"""
```

- `RunRequest` 現有欄位為 `task_ref`、`run_ids`、`timeout`。
- model 由 adapter 建立 launcher 時傳入 `config.SOLVER_MODEL_OC`；空值處理待確認。
- 使用呼叫時的 `install.staging_dir` 作為本次 harness 的候選設計；不得默默改用 baseline 而忽略 install。
- run 根目錄、`run_id` 路徑規則、重複 ID、部分失敗時回傳或例外方式待確認。不得以不安全的 `run_id` 寫出指定根目錄。

```python
def base_harness(self) -> Path:
    """回傳打包後可存取的 harness_baseline_oc 目錄。"""

def validate_tree(self, tree: dict[str, str]) -> None:
    """有效時回傳 None；缺少 systemprompt.md 時 raise ValueError。"""

def delivered(self, run_dir: Path) -> bool:
    """判斷 deliverable/ 是否有可接受的交付物。"""

def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
    """讀取 stream.jsonl，回傳可讀事件文字。"""

def deliverable_text(self, run_dir: Path) -> str:
    """回傳從交付物取得的可讀文字。"""

def deliverable_files(self, run_dir: Path) -> dict[str, str]:
    """回傳交付物相對名稱到可讀文字的對應。"""
```

`delivered` 的空檔案、子目錄與符號連結規則；文字編碼、二進位檔、排序、大小上限及 `trajectory` 的 `max_chars`，均待核定。交付物存在、marker 存在與 solver 成功是三件不同的事。

### 必須先解決的 stream／marker 銜接（派工阻塞）

現有 `run_bounded` 先寫 `stdout.txt`，完成後發布 marker。若 runner 在呼叫結束後才複製成 `stream.jsonl`，marker 可能早於 `stream.jsonl` 完整保存，違反本計畫。

**候選方案，尚未核定：** 擴充 `run_bounded`，允許呼叫者指定 stdout 檔名為 `stream.jsonl`，並保留既有呼叫預設 `stdout.txt`。marker 仍由 `run_bounded` 在收集、關閉及結果寫入完成後發布。此方案需核准 `harness2/core/run_outcome.py` 納入修改清單，並補既有呼叫相容性測試。**派工前須由老闆與 JEV 核准此方案或另一方案；未核准前，任務 2、3、4 不得開始。**

若此方案不獲核准，須先核定另一個能保證相同順序的方案；不得先派工後自行假定。

## 原子任務

所有測試使用假執行檔及測試資料。下列名稱是**待建立或對應**的測試，不代表已存在或已通過。

命令均以 `macOS/` 為工作目錄，供未來審查者執行；本次只列出文字，不執行。`$PY313` 指向已備妥的 Python 3.13 環境（3.12 或 3.13，並已安裝本套件與 pytest）；未設定或缺少 pytest、建置工具時停止，不安裝補足。

### 任務 1：假的 opencode 執行檔（T1）

- **做什麼：** 建立或擴充 Python 測試替身，支援成功、非零、逾時、輸出過量、權限提示及記錄 argv／cwd 等情境。
- **輸入：** 測試控制參數、工作目錄及模擬事件。
- **輸出：** JSONL stdout、可控退出碼，以及 `deliverable/` 中的測試檔。
- **大概改哪裡：** `tests/fixtures/`、`tests/conftest.py`、`tests/test_jb_fake_opencode.py`；實際清單待核定。先檢查既有 fake fixture，避免破壞其他測試。
- **難度：** 待 JEV 提出、老闆核定。

**審核標準**

| 編號 | 類別 | 輸入 | 應有輸出與斷言 | 怎麼驗 |
|---|---|---|---|---|
| 1-1 | 正常 | 成功模式 | stdout 每行為預期 JSON 事件；`deliverable/` 有指定內容；退出碼 0 | `test_fake_runner_standalone` |
| 1-2 | 異常 | 非零模式 | 退出碼非零，事件及 stderr 符合測試設定 | `test_fake_runner_nonzero` |
| 1-3 | 異常 | 逾時模式 | 程序持續至測試端停止，供後續逾時測試使用 | `test_fake_runner_timeout_mode` |
| 1-4 | 攻擊 | 外部寫入模式 | 假程式確實嘗試指定外部路徑，供 T2 驗證沙箱阻擋 | `test_fake_runner_external_write_mode` |

**驗收命令**

```bash
"$PY313" -m pytest -q tests/test_jb_fake_opencode.py
```

**停止條件：** 替身需要真實 OpenCode、模型或網路；既有 fixture 介面衝突；測試無法可靠控制程序；或需要修改未核准檔案。

### 任務 2：run_rollout（T2）

- **做什麼：** 準備 run 目錄、複製任務與 harness、建立交付物目錄、組命令與環境，經沙箱及 `run_bounded` 執行。
- **輸入：** `task_folder`、獨占 `run_dir`、model、harness、timeout、drain grace、位元組上限。
- **輸出：** run 目錄、事件串流、交付物與執行結果。
- **大概改哪裡：** `harness2/benchmarks/jb_opencode_runner.py`、`tests/test_jb_opencode_runner.py`；若採候選 stream 方案，另需核准 `harness2/core/run_outcome.py`。
- **難度：** 待 JEV 提出、老闆核定。

**審核標準**

| 編號 | 類別 | 輸入 | 應有輸出與斷言 | 怎麼驗 |
|---|---|---|---|---|
| 2-1 | 正常 | 有效任務、harness、假程式成功 | 目錄符合格式；stream 與 stdout 位元組一致；交付物正確；確實呼叫沙箱與 `run_bounded` | `test_rollout_success` |
| 2-2 | 異常 | 假程式非零 | 結果記錄非零及失敗，不視為成功 | `test_rollout_nonzero` |
| 2-3 | 異常 | 假程式超過 timeout | 結果狀態為 timeout；已收集輸出依規則保存 | `test_rollout_timeout` |
| 2-4 | 攻擊 | 嘗試寫 run 目錄外 | 實際經 macOS 沙箱執行；外部目標不存在 | `test_rollout_sandbox_blocks_external_write` |
| 2-5 | 異常 | 沙箱不可用 | 不啟動 solver，不以無沙箱方式重試 | `test_rollout_refuses_without_sandbox` |
| 2-6 | 正常 | 記錄 argv 與環境 | argv 含指定 model、JSON 格式及提示詞，不含 `--auto`；非允許的秘密未傳入，`TMPDIR` 位於 run 目錄 | `test_rollout_argv_and_scrubbed_env` |

**驗收命令**

```bash
"$PY313" -m pytest -q tests/test_jb_opencode_runner.py -k rollout
```

**停止條件：** stream／marker 方案未核定；沙箱不可用或外部寫入成功；無法確保環境清理；輸入或輸出路徑安全政策未定；現有介面衝突；需要真實模型或網路。

### 任務 3：marker 規則（T3）

- **做什麼：** 確保 marker 由 `run_bounded` 發布，且只在 `stream.jsonl` 與其他受收集輸出完整保存後出現。
- **輸入：** 完整、截斷、寫入失敗、非零及逾時的假執行結果。
- **輸出：** 與輸出完整性一致的 `result.json` 和 marker。
- **大概改哪裡：** `harness2/benchmarks/jb_opencode_runner.py`、`tests/test_jb_opencode_runner.py`；候選方案另涉及 `harness2/core/run_outcome.py` 與其測試，均待核准。
- **難度：** 待 JEV 提出、老闆核定。

**審核標準**

| 編號 | 類別 | 輸入 | 應有輸出與斷言 | 怎麼驗 |
|---|---|---|---|---|
| 3-1 | 正常 | 完整輸出 | marker 存在；發布時 `stream.jsonl` 已完整關閉且內容正確 | `test_marker_complete_output` |
| 3-2 | 異常 | 超過 `max_bytes` | 結果標記不完整；無 marker | `test_marker_absent_on_truncation` |
| 3-3 | 異常 | 模擬 stream 寫入失敗 | 記錄可取得的失敗原因；無 marker | `test_marker_absent_on_write_failure` |
| 3-4 | 異常 | solver 非零但輸出完整 | 可有 marker；結果仍為失敗，不得視為成功 | `test_marker_does_not_mean_solver_success` |
| 3-5 | 異常 | 輸出完整的逾時案例 | marker 依 `run_bounded` 規則決定；狀態仍為 timeout | `test_marker_timeout_complete_output` |
| 3-6 | 正常 | 既有 `run_bounded` 呼叫不指定新參數 | 原有 `stdout.txt` 行為與測試不變 | `test_run_bounded_default_stdout_compatibility` |

**驗收命令**

```bash
"$PY313" -m pytest -q tests/test_jb_opencode_runner.py -k marker
```

```bash
"$PY313" -m pytest -q tests/test_run_outcome.py
```

第二個檔名須先與現有測試對應確認；不存在時停止，不以略過當通過。

**停止條件：** marker 可能早於 stream 完成；故障注入無法驗證寫入失敗；舊呼叫行為改變；結果檔或 marker 發布失敗無法如實回報。

### 任務 4：入口與退出碼（T4）

- **做什麼：** 實作模組入口、參數驗證、任務查找與已決定的退出碼。
- **輸入：** `task_id`、model、`run_dir` 及 rollout 結果。
- **輸出：** 退出碼及可保存的診斷。
- **大概改哪裡：** `harness2/benchmarks/jb_opencode_runner.py`、`tests/test_jb_runner_cli.py`。
- **難度：** 待 JEV 提出、老闆核定。

**審核標準**

| 編號 | 類別 | 輸入 | 應有輸出與斷言 | 怎麼驗 |
|---|---|---|---|---|
| 4-1 | 正常 | 成功、輸出完整、marker 存在 | 退出碼 0 | `test_runner_cli_marker_exit_zero` |
| 4-2 | 異常 | stream 不完整或 marker 未發布 | 退出碼 6 | `test_runner_cli_no_marker_exit_nonzero` |
| 4-3 | 攻擊 | `task_id` 含 `..` 路徑片段 | 退出碼 2；不啟動 solver | `test_runner_cli_rejects_traversal_task_id` |
| 4-4 | 異常 | 無效參數或不存在的 task | 退出碼 2；不啟動 solver | `test_runner_cli_invalid_input_exit_two` |
| 4-5 | 異常 | 已核定為啟動前內部錯誤的案例 | 退出碼 3；診斷不冒稱成功 | `test_runner_cli_internal_error_exit_three` |
| 4-6 | 異常 | 逾時且輸出完整 | 退出碼 4；結果狀態為 timeout | `test_runner_cli_timeout_exit_four` |
| 4-7 | 異常 | 非零且輸出完整 | 退出碼 5；即使有 marker 也非成功 | `test_runner_cli_nonzero_exit_five` |
| 4-8 | 異常 | 逾時或非零，同時輸出不完整 | 退出碼 6；保留可記錄的多項原因 | `test_runner_cli_incomplete_takes_priority` |
| 4-9 | 異常 | 可可靠辨識的權限提示 | 不回傳 0、不自動核准；依實際逾時或非零結果回傳 4／5，若輸出不完整則 6 優先 | `test_runner_cli_permission_prompt_not_success` |

**驗收命令**

```bash
"$PY313" -m pytest -q tests/test_jb_runner_cli.py
```

**停止條件：** 無法可靠辨識權限提示；3 與 6 邊界未核定；無法確定 CLI 的 timeout、drain grace、`max_bytes` 預設來源；參數查找會越界或啟動真實 solver。

### 任務 5：launcher 與 adapter（T5）

- **做什麼：** 將 launcher 接上 rollout，實作 harness 驗證及交付物讀取介面；保留 `compute_score`。
- **輸入：** `RunRequest`、`Install`、model、run 目錄。
- **輸出：** run 目錄清單、harness 路徑、驗證結果、trajectory 與交付物文字。
- **大概改哪裡：** `harness2/benchmarks/jobbench.py`、`tests/test_jobbench_runner_adapter.py`。
- **難度：** 待 JEV 提出、老闆核定。

**審核標準**

| 編號 | 類別 | 輸入 | 應有輸出與斷言 | 怎麼驗 |
|---|---|---|---|---|
| 5-1 | 正常 | 多個 run ID、假程式完成 | 每個 ID 一次 rollout；順序對應；使用指定 model 與 install；讀回 trajectory 及交付物 | `test_jobbench_launcher_fake_end_to_end` |
| 5-2 | 異常 | tree 缺 `systemprompt.md` | `validate_tree` 丟 `ValueError` | `test_jobbench_validate_tree_missing_systemprompt` |
| 5-3 | 攻擊 | `task_id` 含 `..` 路徑片段 | 拒絕且不啟動 rollout | `test_jobbench_rejects_traversal_task_id` |
| 5-4 | 正常 | 有效 tree | `validate_tree` 回傳 `None`；`base_harness` 指向含 `systemprompt.md` 的目錄 | `test_jobbench_base_harness_and_valid_tree` |
| 5-5 | 異常 | 無交付物或 stream | 依核定的讀取契約回傳或報錯；不得捏造內容 | `test_jobbench_missing_artifacts` |
| 5-6 | 攻擊 | 不安全 run ID 或交付物連結 | 不讀寫核定根目錄外的檔案 | `test_jobbench_rejects_unsafe_paths` |
| 5-7 | 正常 | `success`、`timeout`、其他狀態 | `compute_score` 行為維持分別為 1.0、0.5、0.0 | `test_jobbench_compute_score_unchanged` |

**驗收命令**

```bash
"$PY313" -m pytest -q tests/test_jobbench_runner_adapter.py
```

**停止條件：** run 根目錄、重複 ID、部分失敗或交付物讀取契約未核定；install 無法正確送入 rollout；需改 `compute_score`；路徑可越界；既有 adapter／substrate 介面衝突。

### 任務 6：package-data（T6）

- **做什麼：** 設定 package-data，使 `harness2/third_party/**` 包含所需授權、來源及 baseline 檔案；離線建 wheel 檢查。
- **輸入：** 本機已有的 setuptools、wheel、來源樹。
- **輸出：** wheel 及其內容檢查結果。
- **大概改哪裡：** `pyproject.toml`、`tests/test_jb_package_data.py`；測試產物放核定的暫存位置。
- **難度：** 待 JEV 提出、老闆核定。

**審核標準**

| 編號 | 類別 | 輸入 | 應有輸出與斷言 | 怎麼驗 |
|---|---|---|---|---|
| 6-1 | 正常 | 離線建出的 wheel | 清單包含正確位置的 `LICENSE`、`PROVENANCE.md`、`systemprompt.md` 及核定的 third-party 資料 | `test_wheel_contains_jb_runner_package_data` |
| 6-2 | 異常 | 缺任一必要檔案的模擬清單 | 檢查失敗並指出缺少的路徑 | `test_wheel_check_rejects_missing_package_data` |
| 6-3 | 正常 | wheel 安裝後的隔離測試環境 | `base_harness()` 可定位已打包的 baseline，不依賴原始碼工作樹 | `test_installed_wheel_base_harness` |

**驗收命令草案**

```bash
"$PY313" -m pytest -q tests/test_jb_package_data.py
```

wheel 建置、清單檢查與隔離安裝的確切離線命令、暫存位置及完整預期清單待確認；不得下載或安裝缺少的依賴，也不得把只檢查三個檔名當成完整 third-party 清單驗收。

**停止條件：** 建置工具不足；建置要求連網；授權或來源檔缺漏；wheel 內路徑與執行時資源定位不一致；需要新增未經授權與資安評估的第三方內容。

## 共同驗收

每個任務完成後，審查端執行該任務命令及適用的共同檢查。執行前須確認測試不會呼叫真實 OpenCode、模型或網路。

- Python 3.13 環境下，全套測試通過（目前 repo 沒有 `live` 標記，不得以排除標記的方式省略測試）：

```bash
"$PY313" -m pytest -q -p no:cacheprovider
```

- 假執行檔與測試資料均為本機內容；不下載資料、不安裝依賴。
- 建置、wheel 清單、案例數不得減少、突變測試及卡片格式檢查的**適用方式與確切離線命令待確認**。未確認或未通過前，不得宣稱共同驗收通過。
- 記錄各命令、退出碼、測試數、失敗及完整 wheel 清單檢查輸出；不得以「未執行」或 skipped 當作通過。
- 不修改上游唯讀副本。移植檔保留 Apache-2.0 版權宣告。

## 審查

- **作者：** 待填；由 JEV 依定級提出，老闆確認。
- **計畫審查：** 人選待填；與作者不同、等級高一級，最高級時同級。審查邊界完整性、是否拆單或縮小範圍。
- **最終獨立審查：** 人選及等級待填；由 JEV 依定級提出，老闆確認，不得由作者自審。
- 機器驗收依審核標準進行；有問題且無法修完時，再依規則找根因。

### 重做與停止

第一次驗收失敗由同一作者修正。第二次依總表的定級、升級與拆單規則處理；拆單只能提議，不得自行決定。第三次失敗停止，依總表交老闆裁定。退件與驗收失敗分開計數；特准、拆單及累計上限依總表辦理。

## 風險與未涵蓋

| 風險 | 影響及處理 |
|---|---|
| 權限提示 | 不用 `--auto` 可能卡住；可靠辨識尚未核定，不能把不明情況判為成功。 |
| 網路與 RUBRICS | 本案不實作網路封鎖；solver 可能取得公開 RUBRICS。真實基準須另在隔離且封網環境執行。 |
| marker 誤讀 | marker 只證明輸出完整，不證明 solver 成功、交付物正確或評分通過。 |
| stream 發布時序 | 現有 `stdout.txt` 與目標 `stream.jsonl` 不一致；須先核定安全銜接方案。 |
| 輸出與程序限制 | stdout、stderr 共用 `max_bytes`；截斷或 drain 失敗可導致 6。現有收集器不能保證終止脫離程序群組的後代程序。 |
| 路徑與連結 | task、run ID、複製來源及交付物可能越界；規則未核定前不得實作假設。 |
| 判分 | 沿用 `compute_score` 的狀態給分，不等同 rubric 判分；兩者關係留待判分任務。 |
| 打包 | 原始碼目錄存在不等於 wheel 已包含或安裝後可定位；須以離線 wheel 證據驗證。 |
| 真實相容性 | 假程式測試不能證明真實 OpenCode 版本、權限提示格式或模型行為。 |
| 完整移植 | 本案不涵蓋完整 benchmark、評審及其他 runner；不得宣稱 JobBench 全功能完成。 |

## 完成定義與交件

T1～T6 的審核標準、共同驗收及獨立審查均通過，並附測試證據、wheel 檢查命令與輸出，才可稱本次子計畫驗收完成。

專案完工另須合併 develop；**本次不授權提交或合併**，未合併前不得宣稱專案完工。不得推送，不碰 main。

交件以卡片格式回報：修改檔案、各項測試及命令、退出碼、wheel 檢查完整輸出、未涵蓋風險與阻塞事項。
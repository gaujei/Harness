# Solver runner 設計草稿（2026-12-08）

狀態：**設計草稿，未實作、未跑模型、未經老闆同意。** 目的是讓老闆與各窗口審閱，之後才決定是否實作。依 2026-12-07 規則，實際跑模型需要老闆同意。

## 0. 現況（已驗證）

- 三個 benchmark（jobbench、lab、workbuddy）的 launcher 現在會拋出 `RuntimeError`（commit `e5c680e`），不會假成功。
- 三個 benchmark 的 adapter **只實作了部分介面**。`demo.py` 的 `DemoAdapter` 實作了 `tasks`、`domain_of`、`task_prompt`、`base_harness`、`execute`、`delivered`、`trajectory`、`deliverable_text`；三個 benchmark adapter 沒有 `delivered`、`trajectory`、`deliverable_text`、`task_prompt`、`base_harness`。也就是說，即使 launcher 能跑，排程仍會在讀回結果時失敗。
- runner 模組 `jb_opencode_runner.py`、`lab.py`、`workbuddy.py` 沒有入口（`__main__`），直接執行會 exit 0 且什麼都不做。
- `jb_opencode_runner.py` 呼叫的 `run_task.py` 不在 repo。
- `sandbox.wrap_solver` 已提供寫入邊界（commit `1844896`），runner 實作時必須經過它。

## 1. 目標

讓一個 solver run 做到：在隔離的工作目錄中，以指定的模型 id（經 LM Studio 依請求載入）執行 OpenCode（或 codex），寫出可供 `delivered`、`trajectory`、`deliverable_text` 讀回的 run 目錄。

## 2. 入口與介面（建議）

- 每個 bench 一個 runner 模組，提供 `main(argv)`，並可用 `python -m <module>` 執行。
- 呼叫端（launcher）傳入：`task_id`、`run_dir`（已建立，寫入範圍）、`model`（由 adapter 建立 launcher 時傳入的 `config.SOLVER_MODEL_OC` 或 `SOLVER_MODEL_CX`）、`timeout`。
- `RunRequest`（`substrate/base.py`）只有 `task_ref`、`run_ids`、`timeout`，不含 model；model 由 launcher 持有，不放進 `RunRequest`。
- launcher 對每個 `run_id` 呼叫一次 runner，把結果以 `list[Path]`（run 目錄）回傳。

## 3. 執行與隔離（建議）

- 啟動 runner 時一律經 `sandbox.wrap_solver(argv, workdir)`，寫入限制在 workdir，TMPDIR 指向 workdir。
- 子行程環境用 `_scrub_env` 白名單；只保留該模型提供者需要的金鑰。
- 不允許 runner 呼叫 `lms load`、`lms unload` 或伺服器的載入 API。模型由請求 id 觸發載入。
- context 大小由每模型預設與全域設定決定，runner 不得覆寫。

## 4. 結果寫回（建議，待定）

- run 目錄至少含：`stream`（OpenCode 或 codex 的事件串流，供 `read_trajectory` 讀取）、`deliverable`（最終交付物）、`marker`（完成標記，見第 6 節）。
- 具體檔名與格式需要與 adapter 的 `delivered`、`trajectory`、`deliverable_text` 一併定義，目前沒有既有規格，需要設計決定。

## 5. 失敗語意（建議）

- runner 結束碼非零、逾時、沒有寫出 stream：拋出例外，讓排程把該 run 記為失敗（`_dead`），不得寫入 marker。
- 部分輸出不完整：不寫 marker，視為未完成。
- 模型不在線、context 超限：不重試，記入錯誤（連線類錯誤可重試一次，依 solver 草稿第 4 節）。

## 6. 完成標記（與 `mark_complete` 的接線相關）

- 完成後寫入 marker（`runmark.mark_complete`）。目前排程沒有呼叫端，且 `is_complete`、`read_mark` 也沒有讀取端（只有測試）。
- 要讓 marker 有意義，需要 harness 指紋（`harness_dir`）。目前 `schedule._one` 拿不到 harness 目錄，因為 materialise 在 adapter 內部。需要 adapter 回傳 install 或指紋，這是介面變更。
- 在這之前，接線只會寫檔、不影響行為。

## 7. 已決定（2026-12-08，使用者確認採建議）

1. runner 位置：沿用 `jb_opencode_runner.py` 的結構，每個 bench 一個 runner 模組，改為有 `__main__` 入口。
2. run 目錄格式：`stream`（事件串流）與 `deliverable`（最終交付物），格式依 OpenCode 原生輸出。
3. marker 的 harness 指紋：由 adapter 回傳 install，排程據此計算指紋。這是介面變更，尚未實作。
4. 順序：先追補 adapter 介面（`delivered`、`trajectory`、`deliverable_text` 等），再接 runner。

**阻擋**：repo 內沒有 `dataset/` 目錄（`macOS/dataset/main` 不存在），JobBench、lab、workbuddy 的任務格式無法對照。追補 adapter 前需要先確認資料集位置。

## 8. 不在本草稿範圍

- 模型判分（`HARNESS2_JUDGE_MODEL`）。
- Windows 上的 solver（Windows 不跑模型步驟）。
- 外部 task pack 的 runner（另見 `docs/外部任務入口-規劃`）。

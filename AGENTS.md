# AGENTS.md — AI 接手規則（Harness 專案）

## 進入專案第一件事
1. 讀老闆規定總表：`D:\workspace\AgentContinuity\git\docs\worker\老闆規定總表.md`。不讀不得動手。
2. `git fetch origin` 然後 `git pull --ff-only`（在 develop）。
3. 讀 `README.md`、`docs/06-結論與下一步.md`、自己平台的計畫書。
4. 回報老闆一句：「已讀總表，從哪件接」。

## 本專案特有規定
- **上游唯讀**：`D:\workspace\Haniess2\harness2C++` 是 Google 上游副本，只能讀、比對，不能改、不能在裡面建檔。
- **平台目錄平行**：`macOS/` 與 `win/`（都是 Python，win 由 macOS 衍生）各自獨立，結構對齊；共用的只有 `docs/`。`Windows/`（C++ 案）已暫停，不要在裡面開工。
- **不接外部判斷系統**：見 `docs/task-1.4-controlled-access-interface-plan-final.md`「外部系統隔離邊界」。外部系統不能變更本專案參數。
- **受控執行要老闆同意**：SP-4（實際跑基準測試）需隔離環境＋網路封鎖＋老闆明確同意；不得在主環境下載基準資料或裝依賴。
- **授權**：移植檔保留 Apache-2.0 版權宣告；新引入的第三方東西先過授權與資安評估。

## 工作方式（照總表）
- 同專案同時一件事、一位工人；審查員不是作者、等級不低於作者。
- 開案要計畫書；沒計畫書、格式不合不派工。計畫書格式照總表附錄，內容寫法參考 `macOS/docs/開發計畫書.md`。
- 任務 ID 格式：`<模組>-<序號>`（例 `CORE-SPEC-01`），macOS 與 win 同一套。
- 完工＝測試證據＋獨立審查＋合併 develop。沒驗證不說完成。
- 子計畫完成且審過，自動提交本機 Git；推送要老闆本次授權；main 一律問老闆。
- 多工作樹禁用 `git stash`。
- 報告與問題用卡片格式（範本 `docs/worker/範本-老闆卡片報告.md`，在 AgentContinuity 倉庫）。

## 分支
- `develop` 開發、`main` 發布。功能分支從 develop 切，合回 develop。

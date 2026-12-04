一般

# 派工稿：Windows 版 任務 2 WIN-BUILD-02 案例數守門

狀態：**v1.0（JEV-20261205-009 重新定級 D3；作者升 gpt-5.6-sol 60/120，審查全新 gpt-6-astra 40/80；換執行方式；等老闆重簽開工令）。前版 v0.3（JEV-20261205-003：D2，作者 terra 30/60，審查全新 sol 20/40，任務 2 完成就審；補基底提交）。前版：草案 v0.2（第 1 輪計畫審查 FAIL，補兩點：自測前清除 HARNESS2_CMAKE、路徑含 ! 的延遲展開陷阱；待重審、JEV 定等級、老闆簽開工令。）**
日期：2026-12-05
依據：`Windows/docs/計畫書-Windows版.md` v0.2.1（審查第 2 輪 PASS）任務 2；`Windows/docs/交接-2026-12-02-任務1完成.md`。
基底提交：`feat/win-build-01` 的 `6e24350`（任務 1 程式在 `a6c8ee7`；`6e24350` 只多一份交接文件）。工人與審查員要確認任務 1 的檔案（`CMakeLists.txt`、`tests/CMakeLists.txt`、`test_smoke.cpp`、`.gitignore`）除了本單指定檔外沒有被改動：`git diff 6e24350 HEAD --stat` 只能出現 `Windows/build.cmd`、`Windows/tests/case_count.txt`。
分支：從 `feat/win-build-01` 切 `feat/win-build-02`（任務 2 要改任務 1 的 `build.cmd`，而任務 1 還沒進 develop）。

## 一句話
`build.cmd` 跑完 CTest 後，印出案例數 `CASE_COUNT=<n>`，並和 `tests/case_count.txt` 比對：少了就失敗，多了只提示。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² Windows 版 第一階段 |
| 任務 | 任務 2：WIN-BUILD-02 案例數守門 |
| 難易 | D3（JEV-20261205-009：根因是批次檔＋VS 環境，作者沙箱跑不了，已兩次失敗） |
| 作者（工人） | gpt-5.6-sol（升級；前任 terra 兩次失敗） |
| 審查 | 全新 gpt-6-astra（非作者、非前任） |
| 分支 | `feat/win-build-02`（從 `feat/win-build-01` 切）；不推送、不碰 main |
| 時限 | 作者 60/120 分；審查 40/80 分；startedAt 用真機 date |
| 能否拆單 | 可拆（2a CASE_COUNT 取值與比對、2b 三個 --selftest），但只是選項，由老闆決定；JEV 建議先換執行方式再試一次，不拆 |

## 給工人的話（說人話）
1. 先讀 `Windows/docs/計畫書-Windows版.md` 任務 2、`Windows/build.cmd`（現有版本）。
2. 只准改：`Windows/build.cmd`、新增 `Windows/tests/case_count.txt`。
3. 案例數怎麼取：建置後在建置目錄跑 `ctest -N`，讀 `Total Tests: <n>` 那一行的數字。取不到就失敗，訊息說明。
4. 比對檔：`Windows/tests/case_count.txt`，內容是一個正整數（目前案例數是 1，所以寫 `1`）。環境變數 `HARNESS2_CASE_FILE` 若有設，就改用它指定的檔（給自測用）。
5. 行為：
   - 案例數 = 檔案值：印 `CASE_COUNT=<n>`，再印 `CASE_COUNT marker check passed`。
   - 案例數 < 檔案值：失敗，印「案例數減少」（含兩個數字），非 0 退出。
   - 案例數 > 檔案值：通過，印「請更新 case_count.txt 為 <n>」，**不改寫檔案**。
   - 檔案不存在或內容不是正整數：失敗，訊息指出是哪個檔、什麼問題。
6. 自測：在 `build.cmd --selftest` 加入三個自測（用暫存檔、`HARNESS2_CASE_FILE`，不動版控檔），名稱照下表，各印 `<名稱> PASS` 或 `FAIL`：`test_case_count_guard`、`test_case_count_bad_file`、`test_case_count_more_prints_hint`。既有 `test_build_rejects_old_cmake` 要保留且仍通過。
7. 自測每一項開始前，都要先清掉上一項留下的環境變數（尤其 `HARNESS2_CMAKE`、`HARNESS2_CASE_FILE`），避免互相污染。`build.cmd` 全域開了延遲展開（`!`），讀檔案內容與路徑時，要避免路徑或檔案內容含 `!` 時壞掉（例如讀數字前先用 `setlocal DisableDelayedExpansion` 的區段，或檢查內容只含數字）；案例數檔內容含 `!` 一律當非法。不用第三方庫、不下載。批次檔必須是 CRLF；中文訊息保持 UTF-8（沿用現有 chcp 65001 做法）。
8. 不做任務 3 以後的事；不碰 `macOS/`、`win/`、上游 `harness2C++`。

## 執行方式（v1.0 新增，關鍵）
- 作者**只改檔**（`Windows/build.cmd`、`Windows/tests/case_count.txt`），**不得宣稱通過**，因為作者的沙箱沒有 VS 工具，跑不了批次檔。
- 建置與 `--selftest` 由主持人在沙箱外實跑，每次加硬逾時 300 秒，把**完整輸出**貼回給作者，作者再修。流程可重複，直到主持人實跑全過。
- 起點：工作樹目前有上一位作者（terra）未提交的 `build.cmd`（+203/−32，含 `:run_build` 子程序結構）。可沿用或重寫，作者自行判斷，但要寫明理由。

## 已查出的根因（主持人實查）
1. **`find: ... Permission denied` 與 `--selftest` 卡死同一原因：** `build.cmd` 第 122 行用 `find /v /c ""` 讀案例檔行數。從 Git Bash 呼叫時，PATH 裡 Git 的 Unix `find` 排在 Windows 的 `find.exe` 前面，Unix `find` 會去掃整個 C: 磁碟（所以印一堆 Permission denied、跑很久像卡死）。**修法：** 一律用完整路徑 `%SystemRoot%\System32\find.exe` 與 `%SystemRoot%\System32\findstr.exe`，或乾脆不用 find（改用 `for /f` 計行）。
2. **`^Total Tests: …$` 對不上：** `findstr` 的 `$` 遇 CRLF 行尾失敗。已改成只比對 `Total Tests:` 再取第 3 欄並驗證是正整數（上一位作者已改，方向正確）。
3. 自測有 `goto`／`exit /b` 控制流問題（上一位作者自己承認未排除）：自測子呼叫必須都能結束、不可等待輸入；每個子呼叫以 `call :run_build` 結構並在失敗路徑 `exit /b`／`goto :eof`。

## 前兩次失敗逐項紀錄（JEV-20261205-009 ⑥）
| 次 | 項目 | 狀態 | 說明 |
|---|---|---|---|
| 1 | CASE_COUNT 取不到（`$` 與 CRLF） | 已修 | 改為比對 `Total Tests:` 後取第 3 欄＋正整數檢查 |
| 1 | asan 模式同錯 | 已修（待實跑） | 同一段程式，實跑要驗 |
| 1 | `--selftest` 卡 >9 分 | 未修 | 根因為 `find`（見上 1），上一位作者尚未改 |
| 2 | 一般模式輸出 `find: Permission denied`、沒印 CASE_COUNT | 未修 | 同上，第 122 行 |
| 2 | 自測只有第 1 項 PASS，後續 `goto`／`exit /b` 問題 | 未修 | 見上 3；需實跑逐項確認 |
| 2 | 作者沙箱無 VS，無法實測 | 不同意作為理由 | 本單改由主持人實跑，作者不得盲寫宣稱通過 |

## 審核標準（照計畫書任務 2）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | 案例數與檔案相同 | 印 `CASE_COUNT marker check passed` | 命令 `Windows\build.cmd` |
| 2-2 | 異常 | 檔案值比實際案例數大 1 | 建置失敗，訊息「案例數減少」 | `build.cmd --selftest` 的 `test_case_count_guard` |
| 2-3 | 異常 | 檔案不存在或內容非數字 | 建置失敗，訊息指出檔案問題 | `test_case_count_bad_file` |
| 2-4 | 正常 | 案例數比檔案多 | 建置通過，印「請更新 case_count.txt 為 n」，檔案不被改寫 | `test_case_count_more_prints_hint`（驗證檔案內容與修改前相同） |
| 2-5 | 不退步 | 任務 1 的三條 | `ASAN=off`、`ASAN=on`、舊 CMake 被拒仍成立 | `Windows\build.cmd`、`set RL_CHECK=asan && Windows\build.cmd`、`build.cmd --selftest` |

## 共同驗收
- 一般與 asan 兩模式都通過；`--selftest` 四個自測都 PASS。
- diff 只動 `Windows/build.cmd`、`Windows/tests/case_count.txt` 兩個檔（派工稿本身除外）。
- 我在沙箱外自己重跑上述命令，逐字貼輸出，不採信工人的自述。
- 交件用卡片格式（`範本-老闆卡片報告.md`）；失敗流程 8 項自檢要附。

## 重做規則
照最新「失敗流程」（INT-20261204-022）：第 1 次失敗交回同一位作者；第 2 次能升級就升級、否則由 AI 提議拆單；第 3 次停下問老闆。

## 完成定義
審核表 2-1 到 2-5 全過、附命令輸出；提交到 `feat/win-build-02`，**不推送**。計畫書規定 9 個任務全完成才整體審查，所以本單先機器驗收，審查 sol 是否此時就派，由 JEV 定。

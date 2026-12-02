一般

# Harness² Windows 版本開發計畫書（C++ 改寫）

**版本**: v0.2.1（獨立審查第 2 輪 PASS）
**日期**: 2026-12-02
**狀態**: **暫停（老闆 2026-12-03：「A 保留 win/」）。** Windows 版正式採 `win/`（Python）。本計畫書與任務 1 成果（分支 `feat/win-build-01`）只留作紀錄，不再派工。原狀態：獨立審查第 2 輪 PASS（2026-12-02）。計畫通過不代表程式已實作或功能已放行。
**授權**: Apache-2.0（與上游 Harness² 一致，移植檔保留原始版權宣告）
**上游原始碼**: `D:\workspace\Haniess2\harness2C++`（Google LLC，commit 6868817，**唯讀**）
**姊妹專案**: `../macOS/`（Python 版，已移植 core／substrate／cli）

---

## 老闆原話
「建立專案」
「補既有專案」
「已經有MacOS的專案」
「所以WIN專案要相對建目錄」
「`harness2C++`（先要定位：上游唯讀，自己的 C++ 改寫案）」
「計畫書內容可參考Mac寫法」
「準備開案」
「可以，送獨立審查」

## 目的
在 `Harness-gitlab/Windows/` 建立與 `macOS/` 平行的 Windows 版，用 C++ 重寫 Harness² 核心，不新增 Python 執行依賴。第一階段先讓平台偵測、本地模型管理、CLI 骨架與測試在 Windows 上能建置與跑過。

## 範圍外
- 不碰 `macOS/` 與上游 `harness2C++`。
- 不實際跑基準測試（JobBench／WorkBuddy／Lab），屬 SP-4 受控執行，另開單。
- 不接任何外部判斷系統（依 task-1.4「外部系統隔離邊界」）。
- 不推 main、不改全域規則。
- 第一階段不做 core／substrate／benchmarks（附錄只列模組與難度，拆單時再補審核標準）。

---

## 一、專案概述

### 1.1 目標

| 項目 | 說明 | 本階段 |
|------|------|--------|
| 平台偵測 | Windows 版本、Python／Git／VS Build Tools／winget 偵測 | ✅ 要做 |
| 本地模型管理 | LM Studio（`lms.exe`）／Ollama 切換、卸載、狀態 | ✅ 要做 |
| CLI | `harness2 status / switch / unload / check-env` | ✅ 要做 |
| 測試套件 | CTest，單元測試 | ✅ 要做 |
| core | 提案者、評審者、遞迴排程（~5800 行 Python → C++） | ⏳ 下階段 |
| substrate | OpenCode／Codex 適配器（~1000 行） | ⏳ 下階段 |
| benchmarks | JobBench／WorkBuddy／Lab（6 檔 ~4300 行） | ⏳ 更後 |

### 1.2 技術依賴

| 依賴 | 最低版本 | 說明 |
|------|----------|------|
| MSVC（VS 2022 Build Tools） | 17.x，C++20 | 主要編譯器 |
| CMake | 3.25+ | 建置與 CTest |
| Git | 2.30+ | — |
| LM Studio | 最新 | `%USERPROFILE%\.lmstudio\bin\lms.exe` |
| Ollama | 最新 | `ollama.exe`，用 PATH 找 |
| 第三方 C++ 函式庫 | 無（第一階段） | 只用標準庫＋Win32 API；之後要加 JSON 等函式庫須先過授權評估 |

### 1.3 與 macOS 版對照

| 面向 | macOS | Windows |
|------|-------|---------|
| 語言 | Python 3.12 | C++20 |
| 套件／建置 | pyproject＋setuptools | CMake |
| 測試 | pytest（待建） | CTest |
| 模型工具路徑 | `~/.lmstudio/bin/lms` | `%USERPROFILE%\.lmstudio\bin\lms.exe` |
| 子程序 | `subprocess` list 形式 | `CreateProcessW`，不經 `cmd.exe` |

---

## 二、現有功能盤點

### 2.1 已有
- `Windows/README.md`、本計畫書。
- 無程式。

### 2.2 可參考的 macOS 實作（讀，不複製邏輯以外的東西）
- `macOS/harness2/platform/__init__.py`：`is_macos()`、`get_macos_version()`、`check_development_environment()`。
- `macOS/harness2/platform/model_manager.py`：`get_status()`、`unload_all()`、`load_model()`、`switch_model()`、別名表 moe／35b／27b／o64。
- `macOS/harness2/cli/__init__.py`：四個命令與用法輸出。

### 2.3 模組分組（第一階段）

| 模組 | 預估行數 | 任務 | 優先級 |
|------|----------|------|--------|
| 建置骨架（CMake／CTest） | ~150 | 任務 1～2 | P0 |
| `platform/` | ~400 | 任務 3～6 | P0 |
| `cli/` | ~300 | 任務 7～9 | P1 |
| `tests/` | ~500 | 隨各任務 | P0 |

依賴順序：任務 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9。

---

## 原子任務

### 任務 1：WIN-BUILD-01 CMake 專案與 CTest
- 做什麼：建 `CMakeLists.txt` 與 `build.cmd`（一般／asan 兩模式），一個空測試能跑過；最低 CMake 版本寫死並檢查。
- 大概改哪裡：Windows/CMakeLists.txt、Windows/build.cmd、Windows/tests/CMakeLists.txt
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | `build.cmd` | 建置成功，CTest 0 失敗，輸出 `ASAN=off` | 命令 `Windows\build.cmd` |
| 1-2 | 正常 | `set RL_CHECK=asan` 後 `build.cmd` | 編譯旗標含 `/fsanitize=address`，輸出 `ASAN=on`，CTest 0 失敗 | 命令 `set RL_CHECK=asan && Windows\build.cmd` |
| 1-3 | 異常 | CMake 版本低於 3.25（夾具：假 cmake 回舊版號） | 建置停止，印「需要 CMake 3.25+」 | 測試 test_build_rejects_old_cmake（build.cmd 自測段） |

### 任務 2：WIN-BUILD-02 案例數守門
- 做什麼：`build.cmd` 結尾印 `CASE_COUNT=<n>`，與 `tests/case_count.txt` 比對，少了就失敗；多了只印提示，由工人手動更新檔案（不改寫受版控檔）。
- 大概改哪裡：Windows/build.cmd、Windows/tests/case_count.txt
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | 案例數與檔案相同 | 印 `CASE_COUNT marker check passed` | 命令 `Windows\build.cmd` |
| 2-2 | 異常 | 把 `case_count.txt` 改大 1 | 建置失敗，訊息「案例數減少」 | 測試 test_case_count_guard（build.cmd 自測段） |
| 2-3 | 異常 | `case_count.txt` 不存在或內容非數字 | 建置失敗，訊息指出檔案問題 | 測試 test_case_count_bad_file |
| 2-4 | 正常 | 案例數比檔案多 | 建置通過，印「請更新 case_count.txt 為 n」，檔案不被改寫 | 測試 test_case_count_more_prints_hint |

### 任務 3：WIN-PLAT-01 平台偵測
- 做什麼：`is_windows()`、`windows_version()`（用 RtlGetVersion）、`check_development_environment()`（Python／Git／VS Build Tools／winget，各項標「有／缺」與來源）。
- 大概改哪裡：Windows/include/harness2/platform/platform.hpp、Windows/src/platform/platform.cpp、Windows/tests/platform/test_platform.cpp
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | 在 Windows 11 執行 | `is_windows()` true；版本 major ≥ 10 | 測試 test_platform_detects_windows |
| 3-2 | 異常 | 版本 API 被夾具替換成失敗 | 回 (0,0,0)，不丟例外 | 測試 test_platform_version_api_failure |
| 3-3 | 異常 | PATH 清空 | 環境報告每項標「缺」，不丟例外 | 測試 test_check_env_missing_tools |

### 任務 4：WIN-PLAT-02 工具搜尋
- 做什麼：`find_tool(name)`：依序查 PATH、已知安裝路徑（`%USERPROFILE%\.lmstudio\bin`、`%LOCALAPPDATA%\Programs\Ollama`），只回報位置與來源，不執行。
- 大概改哪裡：Windows/include/harness2/platform/tools.hpp、Windows/src/platform/tools.cpp、Windows/tests/platform/test_tools.cpp
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | PATH 有 `git.exe` | 回完整路徑，來源「PATH」 | 測試 test_find_tool_in_path |
| 4-2 | 異常 | 找不到 | 回空，不丟例外 | 測試 test_find_tool_not_found |
| 4-3 | 攻擊 | PATH 前面放假 `git.exe` 目錄 | 只回路徑，不執行；來源標「PATH」 | 測試 test_find_tool_reports_only |
| 4-4 | 攻擊 | `%USERPROFILE%` 被改成含空白、不存在或超長路徑 | 只回報「缺」，不當機、不丟例外 | 測試 test_find_tool_hostile_userprofile |

### 任務 5：WIN-PLAT-03 子程序封裝
- 做什麼：`run_tool(exe, args, timeout)`：用 `CreateProcessW`，參數照 MSVCRT 規則加引號，不經 shell；收 stdout／stderr／exit code；逾時終止。
- 大概改哪裡：Windows/include/harness2/platform/process.hpp、Windows/src/platform/process.cpp、Windows/tests/platform/test_process.cpp、Windows/tests/platform/echo_argv.cpp（測試輔助程式）
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 5-1 | 正常 | `run_tool(echo_argv, {"hi"})` | stdout `hi`，exit 0 | 測試 test_run_tool_basic |
| 5-2 | 異常 | 子程序逾時 | 被終止，回逾時錯誤 | 測試 test_run_tool_timeout |
| 5-3 | 異常 | exe 不存在 | 回啟動失敗錯誤，不丟例外 | 測試 test_run_tool_missing_exe |
| 5-4 | 攻擊 | 參數含 `" & del *`、空白、反斜線結尾 | 子程序收到的 argv 與傳入完全相同，無 shell 展開 | 測試 test_run_tool_quoting_roundtrip（用 echo_argv） |
| 5-5 | 攻擊 | 子程序輸出 100 MB 亂碼 | 輸出被截在上限（1 MB）並標「已截斷」，不當機 | 測試 test_run_tool_output_cap |

### 任務 6：WIN-PLAT-04 模型管理
- 做什麼：`model_status()`、`unload_all()`、`load_model(alias)`、`switch_model(alias)`；別名表 moe／35b／27b／o64 與 macOS 相同；透過任務 4、5 找工具與執行。
- 大概改哪裡：Windows/include/harness2/platform/model_manager.hpp、Windows/src/platform/model_manager.cpp、Windows/tests/platform/test_model_manager.cpp、Windows/tests/platform/fake_tools/（假 lms.exe／ollama.exe）
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 6-1 | 正常 | 假 `lms.exe`／`ollama.exe` 夾具 | `model_status()` 回兩邊狀態 | 測試 test_model_status_with_fake_tools |
| 6-2 | 異常 | 兩工具都不在 | 回「未安裝」，不丟例外 | 測試 test_model_status_tools_missing |
| 6-3 | 異常 | `switch_model("xxx")` | 回錯並列可用別名 | 測試 test_switch_unknown_alias |
| 6-4 | 攻擊 | 假 `lms.exe` 回亂碼或超大輸出 | `model_status()` 標「無法解析」，不當機 | 測試 test_model_status_garbage_output |

### 任務 7：WIN-CLI-01 命令分派與用法
- 做什麼：`harness2.exe <cmd>` 分派到四個命令；無參數或未知命令印用法，退出碼 2。
- 大概改哪裡：Windows/src/cli/main.cpp、Windows/src/cli/dispatch.cpp、Windows/tests/cli/test_dispatch.cpp
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 7-1 | 正常 | `harness2 status` | 進到 status 處理函式（夾具記錄） | 測試 test_cli_dispatch_status |
| 7-2 | 異常 | `harness2 nope`、`harness2`（無參數） | 用法，exit 2 | 測試 test_cli_unknown_command |
| 7-3 | 攻擊 | 參數超長（64 KB）或含控制字元 | 不當機，exit 2 | 測試 test_cli_hostile_args |

### 任務 8：WIN-CLI-02 status／check-env
- 做什麼：兩個命令印表格；正常退出碼 0；工具不在時表格標「未安裝」仍 exit 0。
- 大概改哪裡：Windows/src/cli/cmd_status.cpp、Windows/src/cli/cmd_check_env.cpp、Windows/tests/cli/test_status.cpp
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 8-1 | 正常 | `harness2 check-env` | 環境表，exit 0 | 測試 test_cli_check_env |
| 8-2 | 正常 | `harness2 status`（假工具夾具） | 模型狀態表，exit 0 | 測試 test_cli_status_with_fake_tools |
| 8-3 | 異常 | 工具都不在 | 表格每列「未安裝」，exit 0 | 測試 test_cli_status_tools_missing |

### 任務 9：WIN-CLI-03 switch／unload
- 做什麼：呼叫模型管理；成功 exit 0；失敗 exit 1 並印原因與可用別名。
- 大概改哪裡：Windows/src/cli/cmd_switch.cpp、Windows/src/cli/cmd_unload.cpp、Windows/tests/cli/test_switch.cpp
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 9-1 | 正常 | `harness2 switch moe`（假工具夾具） | 先卸載再載入，exit 0 | 測試 test_cli_switch_ok |
| 9-2 | 正常 | `harness2 unload`（假工具夾具） | 兩邊都卸載，exit 0 | 測試 test_cli_unload_ok |
| 9-3 | 異常 | `harness2 switch xxx` | 錯誤＋別名清單，exit 1 | 測試 test_cli_switch_unknown |
| 9-4 | 異常 | 假工具回非 0 | 印工具錯誤，exit 1 | 測試 test_cli_switch_tool_fails |

---

## 共同驗收（每個任務都跑）
- 建置：`Windows\build.cmd`，一般／asan 兩模式（先 `set RL_CHECK=asan`，輸出須有 `ASAN=on`）
- 測試：CTest 0 失敗
- 案例數不得減少：build 輸出 `CASE_COUNT marker check passed`
- 突變測試：第一階段不做。理由：平台層多是 Win32 呼叫與夾具測試，突變價值低；core 階段再加（工具待評估授權）。
- 靜態檢查：MSVC `/W4 /WX`
- 卡片格式：aw_report_card

## 四、開發時程（以工作階段計）
1. 任務 1～2 建置骨架。
2. 任務 3～6 platform。
3. 任務 7～9 cli。
4. 回報老闆，拆 core 單。

## 五、風險與依賴

| 風險 | 影響 | 緩解 |
|------|------|------|
| Python → C++ 重寫量大（上游約 12000 行） | 時程長 | 分階段；第一階段只做平台層 |
| JSON／HTTP 等需第三方庫 | 授權與資安評估 | 第一階段不引入；之後逐一評估 |
| MSVC asan 對某些 CRT 函式支援不全 | asan 模式偶發誤報 | 記錄已知誤報清單，不關 asan |
| LM Studio／Ollama CLI 介面變動 | 模型管理失效 | 抽介面層，夾具測試 |

## 六、專案結構（開工後建）

```
Windows/
├── README.md
├── CMakeLists.txt                 [任務 1]
├── build.cmd                      [任務 1～2]
├── docs/計畫書-Windows版.md        # 本文件
├── include/harness2/platform/     [任務 3～6]
├── src/
│   ├── platform/                  [任務 3～6]
│   ├── cli/                       [任務 7～9]
│   ├── core/                      # 下階段
│   └── substrate/                 # 下階段
└── tests/
    ├── CMakeLists.txt
    ├── case_count.txt
    ├── platform/                  （含 echo_argv、fake_tools）
    └── cli/
```

## 審查
- 作者：待派（接案單預設 luna；任務 5 為 D3，建議 terra 起手）
- 審計畫書：不同 AI，等級不低於作者（依總表 2026-11-30 放寬條）
- 審計畫書只看：邊界是否完整、是否要拆單或縮小範圍。

## 交件
- 結果用卡片格式（範本-老闆卡片報告.md）。

## 七、授權與聲明
本專案基於 Google LLC 的 Harness² 原始碼進行 Windows 平台 C++ 改寫。上游授權 Apache-2.0；移植或參考的檔案保留原始版權宣告；貢獻者署名「Harness² Windows Adaptation Contributors」。本計畫書僅供內部開發參考。

---

## 附錄 A：下階段模組（core／substrate／benchmarks，拆單時補審核標準）

| 模組 | 上游檔 | 上游行數 | 預估難度 | 備註 |
|------|--------|----------|----------|------|
| core/spec | spec.py | 277 | D2 | 基礎資料結構 |
| core/tree | tree.py | 427 | D3 | 樹讀寫、diff、c1..c8 驗證 |
| core/ledger | ledger.py | 132 | D2 | — |
| core/runmark | runmark.py | 177 | D2 | — |
| core/prompts | prompts.py | 1163 | D2 | 大量字串，考慮放資源檔 |
| core/context | context.py | 546 | D3 | 檔案式證據環境 |
| core/library | library.py | 222 | D2 | — |
| core/proposer | proposer.py | 527 | D3 | 呼叫模型 |
| core/judge | judge.py | 171 | D3 | 評審；V4 風險 |
| core/selection | selection.py | 505 | D3 | — |
| core/schedule | schedule.py | 918 | D4 | 要拆 |
| core/recursion | recursion.py | 589 | D4 | 要拆 |
| core/report | report.py | 165 | D2 | — |
| substrate/base | base.py | 83 | D2 | — |
| substrate/opencode | opencode.py | 397 | D3 | — |
| substrate/codex | codex.py | 480 | D3 | — |
| benchmarks/* | 6 檔（含 jb_opencode_runner.py） | ~4300 | D4 | SP-4 相關，最後 |

## 附錄 B：審查紀錄
- 第 1 輪（2026-12-02，獨立實例）：FAIL。必改 3 項：任務改「### 任務 N」一任務一段；每任務補正常／異常列；標題改「## 原子任務」。建議：補突變測試一行、補兩個攻擊列、benchmarks 檔數改 6。→ v0.2.0 全部已改。
- 第 2 輪（2026-12-02，同一獨立實例）：PASS，無必改項。建議（已順手改）：任務 2 不自動改寫 case_count.txt（加 2-4）；5-1 改用 echo_argv 不依賴 cmd.exe。待記：第一階段完成時的審查員等級由 JEV 記決策（總表「高階」定義待老闆確認）。

## 附錄 C：發現的既有問題（不在本案範圖）
- `docs/06-結論與下一步.md` SP-3 表仍寫 core／substrate「待開發、空目錄」，實際已有約 7000 行，文件過時。

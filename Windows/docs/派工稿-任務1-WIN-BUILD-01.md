一般

# 派工稿：Windows 版 任務 1 WIN-BUILD-01 CMake 專案與 CTest

狀態：**暫停（老闆 2026-12-03 決定保留 win/）。任務 1 已做完並機器驗收通過，成果在分支 `feat/win-build-01`，不合回 develop。** 原狀態：定案。 老闆 2026-12-02 確認：「可以，照建議」（作者 luna、分支 feat/win-build-01）。等老闆開工令才開工。
依據：`Windows/docs/計畫書-Windows版.md` v0.2.1（獨立審查第 2 輪 PASS，commit aa1b4f7）。

## 一句話
在 `Harness-gitlab/Windows/` 建 CMake 專案與 `build.cmd`，一般／asan 兩模式都能建置並跑過一個空測試。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² Windows 版 第一階段 |
| 任務 | 任務 1：WIN-BUILD-01 CMake 專案與 CTest |
| 難易 | D1 |
| 作者（工人） | luna（接案單預設最低階；不夠再升） |
| 審查 | 第一階段 9 任務全部完成後才派審查員；審查員不是作者、等級不低於作者，由 JEV 決定並記決策 |
| 分支 | 從 `develop` 切 `feat/win-build-01`，合回 `develop`；不碰 `main` |
| 預估 | 1 個工作階段 |

## 給工人的話（說人話）
1. 先讀 `AGENTS.md`、計畫書「任務 1」那一段。
2. 只建這幾個檔：`Windows/CMakeLists.txt`、`Windows/build.cmd`、`Windows/tests/CMakeLists.txt`、一個空測試 `Windows/tests/test_smoke.cpp`。
3. `build.cmd` 行為：
   - 沒設 `RL_CHECK`：一般模式，結尾印 `ASAN=off`。
   - `set RL_CHECK=asan`：加 `/fsanitize=address`，結尾印 `ASAN=on`。
   - 先查 CMake 版本，低於 3.25 就停，印「需要 CMake 3.25+」。
   - 建置後跑 CTest；任何失敗就非 0 退出。
4. 編譯旗標 `/W4 /WX /std:c++20`。
5. 不裝任何第三方庫、不下載任何東西。
6. 不要做任務 2 的 `CASE_COUNT` 比對，那是下一單。

## 審核標準（照計畫書任務 1，機器驗收比對這張表）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | `build.cmd` | 建置成功，CTest 0 失敗，輸出 `ASAN=off` | 命令 `Windows\build.cmd` |
| 1-2 | 正常 | `set RL_CHECK=asan` 後 `build.cmd` | 編譯旗標含 `/fsanitize=address`，輸出 `ASAN=on`，CTest 0 失敗 | 命令 `set RL_CHECK=asan && Windows\build.cmd` |
| 1-3 | 異常 | CMake 版本低於 3.25（夾具：假 cmake 回舊版號） | 建置停止，印「需要 CMake 3.25+」 | 測試 test_build_rejects_old_cmake（build.cmd 自測段） |

## 共同驗收
- `Windows\build.cmd` 一般與 asan 兩模式都通過。
- 本單不做 CASE_COUNT、不做突變測試（計畫書共同驗收已註明）。
- 交件用卡片格式（`範本-老闆卡片報告.md`）。

## 完成定義
- 三列審核標準全過，附命令輸出當證據。
- 改到的檔案只在上面清單內；多改的要在卡片列出。
- 提交到 `feat/win-build-01`，**不推送**（推送要老闆本次授權）。

## 重做規則（照總表）
- 第 1 次沒過：同一位工人修。
- 第 2 次沒過：換高一級（sol）。
- 第 3 次沒過：停，找根因，交老闆。

## 不做
- 不碰 `macOS/`、不碰上游 `harness2C++`。
- 不寫 platform／cli 程式。
- 不推送、不碰 main。

## 派工後檢查（整合窗做）
- 派工後 25 秒內看紀錄，確認工人真的在跑（模型名稱錯會靜默失敗）。
- JEV 記一筆：任務 1 派 luna，D1，日期。

## 老闆確認紀錄
- [x] 作者等級 luna（老闆 2026-12-02 確認）
- [x] 分支名 `feat/win-build-01`（老闆 2026-12-02 確認）

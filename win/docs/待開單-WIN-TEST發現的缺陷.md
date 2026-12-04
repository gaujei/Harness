一般

# 待開單：WIN-TEST 發現的缺陷與決定

老闆 2026-12-03 決定：selection 備援成功後 `ok` 仍為 False 的現況**保留**（與上游一致），另開單處理。

| 編號 | 缺陷 | 現況 | 處理 |
|---|---|---|---|
| D-1 | selection 備援成功仍 ok=False，judge 略過 | 特徵測試釘住 | 已結（2026-12-05 老闆決定：設計如此，不改；與 macOS 一致） |
| D-2 | ProposerError 造成備援時 error 寫「no delivered base artifact」，誤導 | 現有測試已釘住 | 結案：非缺陷（老闆 2026-12-03 同意；訊息只在池中無 base 時出現，且附真正原因） |
| D-3 | runmark 非 dict marker 會 AttributeError | xfail strict | 已修（fix/win-d3，sol 審查 PASS） |
| D-4 | report.render 在 k=1 非 agg/seq 時 KeyError | xfail strict | 已修（fix/win-d4，sol 審查 PASS） |
| D-5 | Library entry_dir 反斜線逸出（Windows） | xfail strict | 已修（fix/win-d5，sol 審查 PASS） |
| D-6 | context.build 丟錯前已複製 marker、未清 dest | xfail strict | 已修（fix/win-d6，sol 審查 PASS） |
| D-7 | conftest 的 4 個 fixture 壞掉 | 測試不使用 | 已修（fix/win-conftest-fixtures，sol 審查 PASS） |
| D-8 | recursion._roll 的 label 含 ../ 或反斜線會寫到 work_dir 外層（加固；label 目前為內部產生，風險低） | 已修（fix/win-d8，2026-12-04，339 passed） | 已結 |
| D-9 | 評分者 marker 進入 stage 錯誤訊息後污染後續 composition（agg1 報 could not build evidence） | xfail strict | 已修（WIN-FIX-D9D10，審查 PASS） |
| D-10 | run_sequential 同 D-9：grader marker 進 decisions 污染後續 c1、c2（與 D-9 同根因，一起修） | xfail strict | 已修（WIN-FIX-D9D10，審查 PASS） |
| D-11 | `shutil.which("claude")` 先找到桌面版啟動殼 claude.cmd（rc 9009）；需可指定 claude 路徑 | 煙霧測試發現 | 已修（WIN-FIX-D11，審查 PASS；真 claude 重跑待老闆） |
| D-12 | context.build 開頭 rmtree(dest)：dest 為 symlink／磁碟根目錄／空字串時的既有風險（非 D-6 新增；JEV-20261204-008 判不算 D-6 缺口，記待辦） | 已修（fix/win-d12，2026-12-04，344 passed） | 已結 |

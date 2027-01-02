# 狀態檔：Haniess2(win)

**本檔即本專案的接手計畫（專案內唯一一份）**：每次變更當下更新，並通知整合窗；整合窗更新跨機的那份，本窗不直接改它。

**檔頭更新紀錄**
- 2027-01-02：老闆在 Mac 看到系統對話框「PosterBoard 未預期的結束」（可選「報告…」或「忽略」），要求整合窗查是哪個窗或程序造成。本窗送訊給整合窗失敗（`bridge:session_01Se2ew2Ytwb6m54TYgmULDp` 找不到，本窗清單也無整合窗）。本窗未按「報告」，未動其他東西。待整合窗巡查時判斷；PosterBoard 為 macOS 系統程式，通常非本專案程式。
- 2027-01-02：老闆裁定 R04 **結案**（選 (b)）。查無 R04 正式定義原文（倉庫內只有名稱），故未寫規格、未派工、未派 Codex。未 commit、未 push。另：WIN-SYNC-12 在 Codex 通道仍為 FAIL（見 `win/docs/詳細說明.md` §11）；`win/docs/詳細說明.md` §12 已記錄 AppContainer 探測，已推 develop `1a5543f`。
- 2026-12-24：老闆簽署修正：`env_guard.py` 移除無效的 `OPENCODE_DISABLE_DEFAULT_PLUGINS=1`（pin 23fb5e05 原始碼不讀取），測試 8 項通過。未改上游、未啟動 OpenCode、未 commit、未 push。背景安裝 `@opencode-ai/plugin`（config.ts:538）仍無法由環境變數關閉，需另案簽署才能改上游原始碼。
- 2026-12-24：老闆回覆「先簽監看設計」，第三張派工單（OpenCode 網路實測）簽署範圍限縮為監看設計與可行性確認。監看設計文件 `docs/worker/OpenCode網路監看設計-2026-12-18.md` 已完成，本次未做新實測、未啟動 OpenCode、未改程式、未 commit、未 push。實測另案再簽。
- 2026-12-16：建立本檔。依老闆指示（經 Mac 轉達）。未 commit、未推送。
- 2026-12-16：加入第 1 步唯讀盤點（分支、未提交檔、敏感內容檢查、建議分組、審查狀態）。
- 2026-12-16：加入目錄與搬移成本、工作區外殘留、搬移擬議與執行結果（43 項進 temp/，.gitignore 加 temp/）、規範對照。
- 2026-12-16：依規範第 6 節，變更後立刻更新並通知整合窗（附事實與雜湊）。
- 2026-12-17：派工規則（整合窗轉、老闆本窗確認）記入：每張新工單開工前 JEV 只問一次（`jev_shadow_ask.py`，只記錄）；做完用 `jev_report.py` 回報結果與實際層級；派工不照 JEV 建議做，層級依原規則，block 不停工。目前本窗沒有新工單，尚未執行。
- 2026-12-17：老闆本窗回覆「簽署派工單」，工單 OPENCODE-BRIDGE-01（採建議：只做三條件確認與規格，不寫模組、不啟動 OpenCode）。JEV 詢問一次（回覆 senior，只記錄）。產出規格 `docs/worker/OpenCode對接接口規格-2026-12-17.md`：三條件未全部通過（條件 1、2 未確認：OpenCode 原始碼 `dependencies/opencode` 本機不存在；條件 3 部分確認）。未推送、未動上游。JEV 結果回報待有審查來源後再送。
- 2026-12-17：老闆同意下載 OpenCode 原始碼。已 clone `https://github.com/anomalyco/opencode.git` 至 `harness2C++/dependencies/opencode`（已被 .gitignore 忽略），checkout `23fb5e05…`，HEAD 核對一致。源碼查核結果：條件 1 未通過（啟動會抓 models.dev、版本檢查連 opencode.ai，上游 substrate 未關閉）；條件 2 大致通過（OTel 需設 endpoint 才啟用，分享預設關，需明確補設定）；規格已更新 `docs/worker/OpenCode對接接口規格-2026-12-17.md`（SHA-256 `67853f52…a615`）。未改上游其他檔案。
- 2026-12-17：草擬第二張派工單 `docs/worker/派工單-OpenCode對接模組-第二張-草稿-2026-12-17.md`（未簽署）：環境設定模組與單元測試；網路實測另案簽署（會啟動 OpenCode）。等老闆決定是否簽署。
- 2026-12-17：老闆簽署第二張派工單（採建議）。工單 OPENCODE-BRIDGE-02：JEV 詢問一次（senior，只記錄）。新增 `software/opencode_bridge/env_guard.py`（強制 MODELS_FETCH、AUTOUPDATE=1；移除 OTEL 與 AUTO_SHARE；scrub 後保留所需金鑰；opencode.json 分享設為 disabled）與 `test_env_guard.py`（8 項測試，`py -3.12 -m pytest` 全數通過）。未啟動 OpenCode，未做網路實測，未 commit、未 push。SHA-256：env_guard.py `e4902ded…4528`，test_env_guard.py `5aad6fae…8156`。JEV 回報已送（accepted，automated_test），但實際層級誤填為 human，須更正。
- 2026-12-17：老闆指示推送 origin develop。本機 develop（9667b34）落後 origin 而非可直接推，故以 `origin/develop` 為父建立等內容提交 `eeb83c5`（只含兩個 opencode_bridge 檔，diff 120 行新增），推到 origin develop，ls-remote 核對為 `eeb83c5`。老闆指示後已推 GitHub develop，ls-remote 核對 origin 與 github 皆為 `eeb83c5`，兩邊同步。本機 develop 已對齊 origin（`git reset --keep origin/develop`，未動未提交檔：`.gitignore`、`task-1.4` 計畫檔仍為修改狀態）。舊的 `9667b34` 留在 reflog。
- 2026-12-17：老闆同意 commit。`software/opencode_bridge/` 兩檔已提交到本機 develop：`9667b34`（未 push）。`software/README.md` 未納入本次提交。
- 2026-12-18：老闆同意下載 ripgrep 14.1.1（GitHub 官方 zip，2,058,893 位元組，SHA-256 與官方發布相符）。放在 `temp/rg-bin/`，只在實測程序的 PATH 前加入。run3 結果：FAIL，GitHub 連線已消失；剩 `104.16.1.34`、`104.16.9.34`（Cloudflare，未定位；需封包擷取看 SNI，pktmon 需提權，待老闆同意）。`live_check.py` 已加 RG_DIR。紀錄 `docs/worker/OpenCode網路實測紀錄-2026-12-18.md`。未 commit、未 push。
- 2026-12-18：老闆簽署下一張派工單（工單 OPENCODE-BRIDGE-05）。JEV 詢問三次皆 ssh 失敗，照原方式。`env_guard.py` 加 `OPENCODE_DISABLE_DEFAULT_PLUGINS=1`，測試 8 項通過（env_guard SHA-256 `3ec28274…66bef`）。重跑 run2：仍 FAIL，剩 3 個非本機 443：185.199.108.133（GitHub，ripgrep 下載）、20.27.177.113（推測 GitHub）、104.16.1.34（Cloudflare，未定位）。本機沒有 rg，未下載（需老闆同意來源與檔案）。紀錄已補在 `docs/worker/OpenCode網路實測紀錄-2026-12-18.md`。未 commit、未 push。
- 2026-12-18：老闆簽署網路實測派工單（工單 OPENCODE-BRIDGE-04）。JEV 詢問三次皆 ssh 失敗，沒有建議，照原方式。寫 `software/opencode_bridge/live_check.py`，實測 2 次：run1（env_guard 設定）與 diag（加 `OPENCODE_DISABLE_DEFAULT_PLUGINS=1`）。兩次皆 FAIL：有 TCP 443 外連。已定位：ripgrep 從 GitHub 下載（`file/ripgrep.ts`，系統 PATH 無 rg 時觸發）；預設外掛連 npm registry（其中兩個 Cloudflare IP）；另有兩個 Cloudflare IP 未定位。條件 1 未通過。紀錄：`docs/worker/OpenCode網路實測紀錄-2026-12-18.md`。JEV 回報未送（實際層級待確認）。
- 2026-12-18：老闆同意安裝 bun 與 OpenCode 依賴。已用 `npm install --prefix dependencies/tools bun@1.3.11` 裝 bun（版本 1.3.11，`dependencies/tools/node_modules/.bin/bun`）。OpenCode 依賴：先套 `third_party/patches/opencode-compat.diff`（與 install.py 相同），再 `bun install --frozen-lockfile`。原生套件 `tree-sitter-powershell` 的安裝腳本在本機失敗（缺 node-gyp），改用 `--ignore-scripts` 完成，installed 353 packages。未啟動 OpenCode，未做網路實測。上游與 Harness-gitlab 無改動；`dependencies/` 被 .gitignore 忽略。
- 2026-12-18：老闆回覆「只做監看設計」（採建議）。工單 OPENCODE-BRIDGE-03：JEV 詢問三次皆 ssh 失敗（代碼 2），JEV 沒有建議，派工照原方式。產出 `docs/worker/OpenCode網路監看設計-2026-12-18.md`：監看方式 A（快照，不需提權，建議基線）、B（pktmon，需提權）、C（防火牆，改系統設定，不建議）。本機檢查：netstat、Get-NetTCPConnection、pktmon、node 有；bun 沒有；非管理員。實測前需老闆另同意安裝 bun 與 OpenCode 依賴。未啟動 OpenCode，未安裝任何工具。
- 2026-12-18：run5 重跑 live_check，log 可讀，結果 FAIL（2 個非本機 443）。run6：老闆同意方案 1，在 `harness2C++/dependencies/opencode` 副本的 `config.ts:539` 前加一行 DBGNPM log，跑完已還原（SHA-256 `7ab7fb6c…`，與備份相同，檔內無 DBGNPM）。結果：DBGNPM 出現 2 次（`opencode-config`、`xdg-config\opencode`），同一秒有 4 個 Cloudflare 443 SYN_SENT（`104.16.10.34`、`104.16.3.34`、`104.16.11.34`、`104.16.8.34`）。結論：非本機連線由 `config.ts:539` 的背景 `@opencode-ai/plugin` npm 安裝發出；`OPENCODE_DISABLE_DEFAULT_PLUGINS` 在此 pin 無效（flag 未被正式程式讀取）。待辦：解出上述 IP 的 SNI（需 pktmon 提權）；條件 1 未通過；env_guard 的 DEFAULT_PLUGINS 行應更正或移除；未 commit、未 push。紀錄：`docs/worker/OpenCode網路實測紀錄-2026-12-18.md` 第五、六輪。
- 2026-12-19：老闆指示 Haniess2(win) 接手 Mac 刪除防護移植（老闆在本窗確認）。計畫 `docs/worker/移植計畫-win-刪除防護-2026-12-19.md`。已改 `win/harness2/core/context.py`（`_check_dest`：`..` 結尾、cwd 與祖先以 samefile 比對、cwd 取不到拒絕、Windows 祖先 junction/symlink 拒絕；老闆確認保留祖先 junction 檢查）與 `win/tests/test_core_context.py`（新增 8 個測試；舊程式 5 失敗、控制組 3 通過）。測試：test_core_context.py 22 通過；win/tests 全套 388 通過。子代理審查無阻擋項，已修 samefile 註解。已回報 Harness2(mac)（對方未確認讀到）。未 commit、未 push。待辦：subst 別名測試（可選）；老闆決定 commit。
- 2026-12-18：老闆同意提權（UAC，第二次才成功）。pktmon 整網卡擷取 run4：15,228 封包（`temp/pktmon/run4-v2.pcapng`）。解碼 802.11 LLC/SNAP 後，`104.16.10.34` 與 `104.16.6.34` 的 TLS SNI 皆為 `registry.npmjs.org`（npm）。結果 **FAIL**，條件 1 未通過；npm 外連即使有 `OPENCODE_DISABLE_DEFAULT_PLUGINS=1` 仍出現，原因未查。擷取為整網卡，其他 SNI（anthropic、chatgpt、github 等）不計入 OpenCode。證據 `evidence-live-2026-12-18-run4.json` SHA-256 `8febcae8…4b64`。紀錄已補 `docs/worker/OpenCode網路實測紀錄-2026-12-18.md` 第四輪。待辦：停止仍在跑的 PktMon（PID 61244，需提權）；`pcap_names.py` 尚未支援無線格式；未 commit、未 push。
- 2026-12-18：老闆說「繼續下一步實作」。查得 `docs/worker/` 沒有已簽署的下一張工單。下一步是網路實測（會啟動 OpenCode），需另簽。已草擬第三張派工單 `docs/worker/派工單-OpenCode對接模組-第三張-草稿-2026-12-18.md`（未簽署）。未啟動任何程序，未做實測。
- 2026-12-17：老闆說「繼續下一步實作」。查得 `docs/worker/` 無已簽署工單，故未寫程式。已草擬 OpenCode 對接派工單草稿 `docs/worker/派工單-OpenCode對接模組-草稿-2026-12-17.md`（未簽署），等老闆決定是否簽署。
- 2026-12-17：OpenCode 對接準備（唯讀，未改程式）：老闆選 A（在 Harness-gitlab 新增模組對接上游 OpenCode 接口），尚待簽署派工單才開工。
  - 上游現有接口：`harness2C++/substrate/opencode.py`（397 行）。`OpencodeSubstrate` 以 `bun run` 啟動 OpenCode（`packages/opencode/src/index.ts`，`--dir`、`--model`、`--format json`）；透過環境變數 `OPENCODE_PERMISSION`、`OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX` 傳設定；`render_events` 解析輸出。
  - 規範 §9 三條件現況：
    1. 只接本機：未驗證。啟動方式是本機 `bun`，但沒有確認 OpenCode 會不會連外。
    2. 關遙測：未找到明確的遙測關閉設定（搜尋結果沒有 `OPENCODE_DISABLE*` 之類的環境變數）。需要再查 OpenCode 原始碼。
    3. 依賴與密碼記錄問題先處理：pin 為 `23fb5e05…`，`opencode-compat.diff` 已套用；密碼記錄問題未處理。
  - 結論：三條件目前只有第 3 項部分到位，第 1、2 項未確認。派工單應把這三項寫成開工前條件。
- 2026-12-17：補充：JEV 詢問指令加 `--timeout 120`（Mac 模型冷載入約 39 秒，預設 30 秒會斷線；只改等待時間，仍只記錄，問不到照原流程）。
- 2026-12-17：建立專案說明書 MD 底稿 `docs/說明書-Haniess2.md`（大綱：內容、歷史、計畫、現況、驗證缺口、規則）。同日由 MD 產生 Word 版 `docs/說明書-Haniess2.docx`（python-docx 1.2.0，已有，未安裝新套件；轉換腳本 `temp/md2docx.py`）。Word 版是 MD 的同步產物，MD 改了要重產。未提交。
- 2026-12-16：骨架選 A（老闆確認）：在專案根目錄補空目錄 `software/`、`Backup/`、`test/`、`worktrees/`；`software/README.md` 已建（登錄表，目前無項目）。未搬倉庫；`docs/record/` 未建（待確認）。空目錄 git 不追蹤。

**負責項目**
- Haniess2 專案（Windows 協調與工人）。倉庫：`D:\workspace\Haniess2\Harness-gitlab`（GitLab `gitlab.com/gaujei/Harness`，分支 `develop`）。
- 上游副本（唯讀）：`D:\workspace\Haniess2\harness2C++`，不屬本倉庫。

**各項現況**
- SP-1（harness2 核心模組靜態閱讀）：完成。結果見 `docs/SP1-SP2-靜態核實紀錄-2026-12-15.md`。
- SP-2（靜態核實 V1–V6）：V1、V2、V5、V6 完成；V4 部分完成（評分標準在各基準 grader，不在本倉庫）；V3 未做（需 SP-4 實際執行與老闆同意）。
- CRLF 修正（上游副本）：`.gitattributes` 與 47 個 `third_party/` 檔轉 LF，`check_provenance.py` 在 Windows PASS。只在工作區，未 commit、未推送上游。紀錄：`docs/上游副本-CRLF修正紀錄-2026-12-15.md`。
- U-37～U-43 文件審查：暫停，等 JEV 決定。
- R04 審查：已完成（唯讀），等老闆決定 (a) 寫規格 + 無成本驗證派工，或 (b) 結案。
- 138 派修、WIN-PLAT-02：卡在 JEV／老闆決定。
- 跨機 AI 橋接：只有計畫（`D:\workspace\cross-device-ai-bridge\docs\技術與考量.md`），沒有實作派工。

**下一步**
- 等老闆對 R04 的決定。
- 若老闆同意 SP-4，需先定隔離環境與網路封鎖，再執行 V3。
- 上游副本的 `.gitattributes` 與 LF 檔是否要 commit，等老闆決定；如要，需先處理 git 擁有者問題（dubious ownership）。

**卡點**
- git 無法讀取上游副本（擁有者為另一帳號），無法確認 `.gitattributes` 在 git 層面生效。
- SP-4 未獲同意，V3 無法做。

**待老闆決定**
1. R04：(a) 寫規格 + 無成本驗證派工，或 (b) 結案。
2. 上游副本 CRLF 修正：是否 commit（需先加 `safe.directory`，屬改 git 設定）。
3. workbuddy-bench 授權的地區限制（不供歐盟境內使用）如何處理。
4. 是否同意執行 SP-4（V3）。

**相關分支與提交**
- `Harness-gitlab` `develop`：
  - `009ee38` 靜態核實紀錄（已推 origin）
  - `e3ed934` 上游 CRLF 修正紀錄（已推 origin）
- 未推送到 GitHub 的 `develop`（GitHub `develop` = `a005e96`，已對齊）。
- 工作樹：`D:/w/lt-138`、`D:/w/lt-138b`（LoRATuna 138 派修，保留未動）。
- 未提交的無關修改（不屬本次工作，未動）：`docs/task-1.4-controlled-access-interface-plan-final.md`、`docs/worker/` 草稿。

**唯讀盤點（2026-12-16，第 1 步，老闆指示）**
- 工具：Codex CLI 0.169.0（ChatGPT 訂閱登入），唯讀沙箱 `-s read-only`，未開子代理；執行時清除 `OPENAI_API_KEY`，未用付費金鑰。未修改任何檔案。
- 分支與工作樹：
  - 工作樹：`Harness-gitlab` 的 `develop`（領先 origin 0）；`D:/w/lt-138`、`D:/w/lt-138b` 各有未提交修改 `tools/signing/tests/Test-SignReviewUnit.ps1`（非本專案，保留未動）。
  - 本地分支 `feat/win-build-01`、`feat/win-build-02`、`feat/win-chcp`、`feat/win-chcp2`、`feat/win-gitattr`、`feat/win-plat-01`、`feat/win-test-posix`、`fix/win-d12`：相對 develop 皆為 0 個獨有提交（已併入），皆未推送到 origin。
  - `main`：本地落後 origin/main 6 個提交，相對 develop 0 個獨有提交。
  - 遠端另有分支未在本機追蹤：`cleanup/crlf-normalize`、`cleanup/stale-porting-notes`、`docs/handover-refresh`、`docs/subprocess-interface`、`feat/subprocess-interface`、`jb-opencode-runner`、`solver-contract-mac-draft`、`solver-runner-timeout`、`t4-test-patch`（本次未審查）。
- 未提交檔：
  - `docs/task-1.4-controlled-access-interface-plan-final.md`（修改：226 行新增、1,533 行刪除）
  - `docs/STATUS-haniess2-win.md`（本檔）
  - `docs/worker/` 4 份草稿（接手計畫、D-11、WIN-PLAT-01、WIN-PLAT-02）
  - `handover-2026-12-03.md`
- 未推送提交：`develop` 與 `origin/develop` 同步，無未推送提交。
- 相對 develop 差異：本地 `develop` 與 `origin/develop` 內容相同（無差異）。
- 敏感內容檢查（唯讀）：
  - 未發現金鑰、密碼或私鑰的實際值。
  - 只提到變數名稱：本檔與 `docs/worker/接手計畫` 第 38 行提到 `GH_TOKEN` 與 `OPENAI_API_KEY`，無值。`handover-2026-12-03.md` 第 19 行提到 `GH_TOKEN`，無值。
  - 個資：`handover-2026-12-03.md` 第 33 行有 `noreply.anthropic.com` 信箱格式，非個人信箱，已遮罩。未發現其他個資。
  - 作者不明：計畫修改檔與 `handover-2026-12-03.md` 的作者與來源無法從內容確認；草稿標示為待老闆批准。
- 建議提交分組（需老闆決定，本次未提交）：
  1. `docs: worker drafts`：`docs/worker/` 4 份草稿。
  2. `docs: Windows status`：本狀態檔。
  3. `keep uncommitted`：計畫修改檔（1,533 行刪除，須老闆確認是否為預期改寫）與 `handover-2026-12-03.md`。
- 審查狀態：
  - 已審查通過：`develop` 上已推送的兩份紀錄（`009ee38`、`e3ed934`）。
  - 未驗收：上述 4 份草稿（待批准）、計畫修改檔（作者不明、大幅改寫，未驗收）、`handover-2026-12-03.md`、U-37～U-43、R04、138 派修、WIN-PLAT-02。

**目錄結構與搬移成本（2026-12-16，唯讀，未搬動）**
- 現況（倉庫根目錄）：
  - `win/`：131 個檔（含 `harness2/`、`tests/`、`docs/`，Python 專案）。
  - `macOS/`：137 個檔（含 `harness2/`、`scripts/`、`tests/`、`docs/`，Python 專案）。
  - `Windows/`：108 個檔（C++ 專案，依 AGENTS.md 已暫停，不動）。
  - `docs/`：21 個檔。
  - 根目錄另有 `AGENTS.md`、`README.md`、`handover-2026-12-03.md`、`.gitignore`、`.gitattributes`。
  - 沒有 `shared/` 或 `linux/` 目錄。
- 重複程度：`win/harness2` 與 `macOS/harness2` 有 51 個檔案的差異清單，其中 38 個是內容不同的檔案，屬平行複製，不是共用。
- 搬移成本（估計）：
  - 抽出 `shared/`：需要先判斷 38 個差異檔哪些是真正共用；若要共用，需改兩邊的 import 與測試路徑。成本中高。
  - 改名或搬 `win/`、`macOS/`：約 45 個文件含路徑字串（文件、派工稿、測試），需逐一更新；另有 `pyproject.toml` 與 CI 設定需同步。成本中。
  - 新增 `linux/`：目前沒有 Linux 內容，建立空目錄成本低；實際 Ubuntu 支援需另行驗證（見上方平台回報）。
- 注意：我沒有讀到 Mac 整合窗接手計畫第 16 節（不在本倉庫），以上是依現有目錄做的盤點，未套用該節的通則。需要時請提供該節內容，我再對照。
- 本次未搬動任何檔案。

**老闆新通則（經整合窗轉達，2026-12-16）與本機狀態**
- develop 是開發主分支；main 是正式版／里程碑，不日常合併；併 main 是高風險動作，未經老闆授權不做。
- GitHub 與 GitLab 必須一致：每次推送兩邊，並驗證同一提交。
- 目錄通則：建議、尚未裁定，勿搬動（見上方目錄段）。
- PSM-ADC 的 develop 整併方案老闆尚未裁定，本次未執行。
- 本機同步：
  - 讀取 origin 時發現 `origin/develop` 已前進 10 個提交（`e3ed934..0e25f5f`），是他人推送，內容為 mesh／docs 等，不是本窗推送。
  - 已用 `--ff-only` 把本機 `develop` 快進到 `0e25f5f`（無推送、無 commit）。
  - 目前 GitHub `develop`、GitLab `develop`、本機 `develop` 皆為 `0e25f5f`，三者一致。
  - 本窗沒有未推送的提交。

**工作區外的暫存與殘留（2026-12-16，唯讀盤點；未刪除、未整理，整理前需先回報 Mac）**
- 本窗自己的工作樹（在 `D:/w/`）：
  - `D:/w/lt-138`：分支 `fix/signing-tests-19-138`，未提交修改 `tools/signing/tests/Test-SignReviewUnit.ps1`（屬 138 派修，未驗收）。
  - `D:/w/lt-138b`：分支 `fix/signing-tests-19-138b`，同一檔的未提交修改。
  - 這兩個工作樹不在 `Harness-gitlab` 的 `git worktree list` 內（它們屬於另一個倉庫），因此不屬於本專案。
- `D:/w/` 共 265 個項目（目錄與記錄檔），約 5.5 GB；多數名稱像其他專案或窗口的暫存與紀錄；我未逐一核對歸屬，不建議由本窗清理。
- `D:/workspace/scratchpad_tmp/` 整體約 106 GB（含所有窗口），本窗只佔其中一部分（見上方 58 MB）。
- 本窗的暫存：`D:/workspace/scratchpad_tmp/claude/17922b31ddf62a7d/…/scratchpad/`，約 58 MB。內含我產生的 Codex 盤點輸出（`codex-inventory.md`）、pytest 臨時副本（`harness2-copy`）、各種 log。這是系統暫存區，不在專案內。
- 本窗沒有在工作區外建立分支（所有分支都在 `Harness-gitlab` 內）。
- 本次未刪除任何檔案，未回收任何工作樹。

**搬移擬議清單（2026-12-16，待 Mac 確認後才搬；尚未搬動，刪除需老闆同意）**
- 規則：暫存放各專案自己的 `temp/`（相對專案根），並列入 `.gitignore`。
- 現況：`Harness-gitlab` 沒有 `temp/`，`.gitignore` 也還沒有 `temp/` 這一項。
- 擬議（需確認）：
  1. 本窗 Codex 盤點與審查輸出（scratchpad 內 `codex-inventory.md`、`*.prompt`、`*.err`、`codex_*_log.txt` 等 43 項）→ `Harness-gitlab/temp/`。
  2. 本窗 pytest 臨時副本 `harness2-copy`（由 `harness2C++` 複製而來）→ `Harness-gitlab/temp/`。上游 `harness2C++` 本身唯讀，不放那裡。
  3. `.gitignore` 加入 `temp/`：需要改 `Harness-gitlab/.gitignore`，這是本窗專案內的檔案，待 Mac 確認後才改。
  4. `D:/w/lt-138`、`D:/w/lt-138b` 的 `Test-SignReviewUnit.ps1` 修改：這是別專案的 worktree 修改，應搬回「產生它的專案」的 `temp/`。我不知道該專案的路徑，請 Mac 告知。刪除工作樹需老闆同意，本窗不動。
  5. `D:/w/` 其餘 265 項：歸屬未核對，不在本清單內，待各窗自行認領。
- 執行結果（Mac 同意後）：
  - 1、2 已搬：43 項（`harness2-copy` 與 `codex*`）→ `Harness-gitlab/temp/`。
  - 3 已做：`.gitignore` 加入 `temp/`（工作檔，未提交）。
  - 4 未動：`lt-138`、`lt-138b` 歸屬不明，等 JEV(win) 與 LoRATuna(win) 認領，認領前不動。
  - 5 未動：`D:/w/` 其餘 265 項由各窗自認，整合窗不清。

**專案規範通則對照（2026-12-16，讀自 `D:\workspace\專案規範通則.md` 第 1 版）**
- 已符合：
  - `temp/` 存在並列入 `.gitignore`（§4）。
  - 推送前兩邊同步、用 ls-remote 驗證（§5）。
  - 本窗沒有在工作區外建立分支（§4 worktrees）。
  - Codex 工人用訂閱登入，執行時移除 `OPENAI_API_KEY`（§9）。
- 與規範不一致、待老闆決定（未動）：
  1. 專案骨架：本倉庫是根目錄直接放倉庫（沒有 `git/` 子目錄）；沒有 `software/`、`Backup/`、`test/`、`worktrees/`。依規範「缺的在老闆確認後再補」，不自行建立。
  2. `docs/record/`：現有的歷史紀錄（`SP1-SP2-…`、`上游副本-CRLF…`）還放在 `docs/` 根目錄，檔名也沒有時間前綴（規範建議 `YYYYMMDD-HHMM-描述`，仍待確認）。
  3. Word 說明書：本專案沒有，規範要求大綱含「專案內容、歷史、計畫、現況」。
  4. 驗證標示：目前的驗證結果多數只在 Windows；規範要求標明系統，三系統尚未驗證。
  5. `OPENAI_API_KEY` 環境變數仍存在於本機 shell；規範禁止付費金鑰，系統層清除需老闆決定。
- 本檔是本專案唯一的狀態檔；其餘文件為紀錄，不另建狀態檔。

**已知風險**
- Windows 平台：harness2C++ pytest 84 失敗（缺 `fcntl`、`.sh` 執行失敗、opencode 二進位 WinError 193）。
- `schedule.py` `_write_summary` 使用 `fcntl`，Windows 不可用。
- Ubuntu 與 macOS 都未驗證（見回報）。
- 本機 `OPENAI_API_KEY` 環境變數存在；未清除（系統層級需老闆同意）。
- Codex 呼叫需每次確認：付費 API 呼叫要老闆在 JEV 聊天中逐次同意。

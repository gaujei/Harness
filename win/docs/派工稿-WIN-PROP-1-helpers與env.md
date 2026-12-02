一般

# 派工稿：WIN-PROP 任務 1 快取、稽核、收割 helpers 與 env()

狀態：**定案並開工。** 老闆 2026-12-03：「開工」（作者 luna、分支 feat/win-prop 四任務共用）。
依據：`win/docs/計畫書-WIN-PROP-Proposer.call補實作.md` v0.2.0（獨立審查第 2 輪 PASS，commit 6e764f8）任務 1。

## 一句話
確認／補齊 `proposer.py` 的快取、稽核、收割 helpers，並把 `env()` 改成「複製 os.environ、刪祕密、不強制 Vertex」，讓後面的 `claude.cmd` 起得來。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-PROP |
| 任務 | 任務 1：helpers 與 env() |
| 難易 | D2 |
| 作者（工人） | luna（接案單預設；第 1 輪沒過升 sol） |
| 審查 | 任務 1～4 全完成後派審查員（不是作者、等級不低於作者，JEV 記決策） |
| 分支 | 從 `develop` 切 `feat/win-prop`，任務 1～4 共用此分支，每任務一個 commit；合回 `develop`；不碰 `main` |
| 預估 | 1 個工作階段 |

## 做什麼（照計畫書任務 1 原文）
- helpers：`_paths`、`_cached`、`_write_audit`、`_harvest`、`_drop_workspace` 行為同上游（`D:\workspace\Haniess2\harness2C++\core\proposer.py`，唯讀）。win 版多半已移植，先比對再補差異。
- 設定：`HARNESS2_BUN_PATH`、`HARNESS2_OPENCODE_DIR`、`HARNESS2_PROPOSER_CONCURRENCY` 環境變數，有預設值。
- `env()`：以 `os.environ` 複製起手；刪祕密黑名單＝明確清單（`ANTHROPIC_API_KEY`、`ANTHROPIC_AUTH_TOKEN`、`OPENAI_API_KEY`、`GOOGLE_API_KEY`、`GEMINI_API_KEY`、`OPENROUTER_API_KEY`）＋ pattern `*_API_KEY`、`*_SECRET*`；**不要**用 `*_TOKEN` 泛 pattern（`GITHUB_TOKEN` 要保留）。`claude_cli` 刪全部 provider key；其他 kind 只保留該 model 的 provider key。PATH／SystemRoot／COMSPEC／TEMP／TMP／USERPROFILE／APPDATA／LOCALAPPDATA 一律保留。Vertex 四變數只在 `HARNESS2_VERTEX_PROJECT` 有設時才加。
- 大概改哪裡：win/harness2/core/proposer.py、win/tests/test_core_proposer.py

## 審核標準（計畫書任務 1，11 列，測試名一字不差）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | audit_dir 有 `<label>.<key>.response.md` 非空 | `_cached` 回 Reply，`cached=True`、`cost_usd=0` | 測試 test_cached_hit_returns_reply |
| 1-2 | 異常 | response 檔存在但空白 | 回 None | 測試 test_cached_blank_is_miss |
| 1-3 | 異常 | `require_workspace=True` 且無 workspace 目錄 | 回 None | 測試 test_cached_requires_workspace |
| 1-4 | 正常 | `_write_audit` 一個 ok 的 Reply | 四檔齊，meta 含 model、attempts、cost | 測試 test_write_audit_files |
| 1-5 | 攻擊 | label 含 `../`、空白、中文、`:` | 檔名只剩 `[A-Za-z0-9_.-]`，檔案在 audit_dir 裡 | 測試 test_label_sanitized_no_escape |
| 1-6 | 正常 | `_harvest` 目錄存在 | 複製到 `<audit_dir>/<safe>.workspace` | 測試 test_harvest_copies_tree |
| 1-7 | 異常 | `_harvest` 子路徑不存在 | 回 None，不丟例外 | 測試 test_harvest_missing_returns_none |
| 1-8 | 正常 | kind=`claude_cli`，環境有 `ANTHROPIC_API_KEY` | `env()` 不含該 key | 測試 test_env_claude_cli_strips_keys |
| 1-9 | 正常 | 任何 kind | `env()` 含 PATH、SystemRoot、USERPROFILE、TEMP | 測試 test_env_keeps_base_windows_vars |
| 1-10 | 正常 | 未設 `HARNESS2_VERTEX_PROJECT` | 不含 `CLAUDE_CODE_USE_VERTEX`、`ANTHROPIC_VERTEX_PROJECT_ID` | 測試 test_env_no_vertex_by_default |
| 1-11 | 攻擊 | 塞 `FOO_API_KEY`、`BAR_SECRET`、`ANTHROPIC_AUTH_TOKEN` | 三個被刪，`GITHUB_TOKEN` 保留 | 測試 test_env_scrubs_token_and_api_key_patterns |

## 共同驗收
- `cd win && python -m pytest tests -q`：全過，案例數 ≥ 165 + 11。
- 既有測試 `test_env_differs_by_channel` 若因 env() 改法而失敗，改寫它但保留意圖（兩 kind 的 env 不同）。
- 不呼叫真 CLI、不裝套件、不碰 macOS／上游／main、不推送、不 stash。
- 交件卡片格式。

## 完成定義
- 11 列全過，附 pytest 輸出。
- 改檔只在清單內；多改的列出。
- 提交到 `feat/win-prop`，訊息開頭 `WIN-PROP-1:`，署名 Claude Haiku 5.5。**不推送。**

## 輪次紀錄
- 第 1 輪（luna，commit 3f014e1）：11 列全過，176 測試（整合窗重跑）。helpers 與上游 AST 一致。整合窗決定：併發預設採上游值 2。→ 完成，待任務 1～4 合審。
- 程式審查退回（Sonnet）：scrub 清單少六名。第 2 輪（luna，6091110）已補，204 測試，複審 PASS。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

## 老闆確認紀錄
- [x] 作者 luna、分支 `feat/win-prop` 共用、開工令（老闆 2026-12-03「開工」）

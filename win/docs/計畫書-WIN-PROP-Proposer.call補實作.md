一般

### 計畫書：win 版 `Proposer.call()` 補實作（WIN-PROP）

**版本**: v0.2.0（開案稿，第 2 輪）
**日期**: 2026-12-03
**狀態**: 任務 1～4 完工（2026-12-03）。計畫書審查第 2 輪 PASS；程式審查（獨立實例 Sonnet）第 1 輪 FAIL（scrub 清單少六名）→ 任務 1 第 2 輪修正 → 第 2 輪 PASS；合回 develop。任務 5 實機冒煙已通過（2026-12-03，見文末紀錄）。老闆決定 skip_permissions **預設關**。計畫通過不代表程式已實作或功能已放行。
**依據**: `win/docs/開發計畫書.md` §1.3「`Proposer.call()` 仍是 stub…端到端流程目前無法執行」；上游 `harness2C++/core/proposer.py`（唯讀，commit 6868817）。

## 老闆原話
「繼續未實作的工作任務」
「開 Proposer.call()」

## 目的
把 `win/harness2/core/proposer.py` 的三個 stub（`call`、`_claude_cli`、`_opencode`）照上游補齊，讓 `selection`、`schedule`、`recursion` 不再卡在 `NotImplementedError`。測試全部用假後端，不呼叫真模型、不花錢。真模型只在最後一個「交老闆」步驗一次。

## 範圍外
- 不碰 `macOS/`、不碰上游。
- 不裝 bun、不 clone OpenCode；`_opencode` 只做到「有環境就能跑、沒環境就講清楚缺什麼」。
- 不改 `selection／schedule／recursion` 的呼叫方式。
- 不做 benchmarks、不做 cli 的 run／judge。
- 不在測試裡呼叫真的 `claude` 或 `opencode`。
- 不推 main。

## 老闆已決定（2026-12-03：「預設關」）
上游 `_claude_cli` 固定帶 `--dangerously-skip-permissions`（讓 Claude CLI 在暫存目錄裡不問權限直接動手）。研究報告第 3 章已把「沙箱停用」列為高風險。
- **已採用**：win 版預設**不帶**這個旗標；要帶要在 `ChannelSpec` 明確設 `skip_permissions=True`，並在稽核 meta 記下來。
- 替代：照上游預設帶。副作用：任何 mission 文字都能讓 CLI 在本機動手，只靠暫存目錄隔離。

---

## 一、現況對照

| 項目 | 上游 | win 現況 | 本案 |
|------|------|----------|------|
| `Proposer.call()` | 快取→重試→後端→收割→稽核 | `raise NotImplementedError` | 任務 2 |
| `_claude_cli` | `claude -p --output-format json` | stub | 任務 3 |
| `_opencode` | `bun run … src/index.ts run` | stub | 任務 4 |
| `_cached／_write_audit／_harvest／_paths／_drop_workspace` | 有 | 要確認是否已移植 | 任務 1 |
| `config.BUN／OPENCODE_DIR／scrub_env／provider_keys` | `config.py` | win 用常數取代 | 任務 1 改環境變數 |
| 既有測試 | — | 13 個，含 `test_proposer_call_raises_not_implemented` | 任務 2 移除該測試 |

Windows 特別點：`claude` 在 PATH 是 `claude.cmd`，`shutil.which("claude")` 會回 `.cmd`；`subprocess.run(list)` 可直接啟動 `.cmd`，不需 shell。暫存目錄路徑含反斜線，寫進 `OPENCODE_PERMISSION` JSON 時要 `as_posix()` 或正確跳脫。

## 二、模組分組

| 分組 | 任務 | 難度 | 依賴 |
|------|------|------|------|
| 快取／稽核／收割 helpers | 任務 1 | D2 | — |
| `call()` 主迴圈 | 任務 2 | D3 | 任務 1 |
| `_claude_cli` 後端 | 任務 3 | D3 | 任務 2 |
| `_opencode` 後端 | 任務 4 | D3 | 任務 2 |
| 實機冒煙（交老闆） | 任務 5 | D1 | 任務 3 |

---

## 原子任務

### 任務 1：快取、稽核、收割 helpers 與設定來源
- 做什麼：確認／補齊 `_paths`、`_cached`、`_write_audit`、`_harvest`、`_drop_workspace`，行為同上游（label 清洗成 `[A-Za-z0-9_.-]`、cache_key 接在後面、`require_workspace` 時沒 workspace 目錄就不算快取命中）。把上游 `config.BUN`、`config.OPENCODE_DIR`、`config.PROPOSER_CONCURRENCY` 改成 win 的環境變數 `HARNESS2_BUN_PATH`（沿用 substrate/opencode.py 既有名稱）、`HARNESS2_OPENCODE_DIR`、`HARNESS2_PROPOSER_CONCURRENCY`，有預設值。`env()` 改照上游 `scrub_env` 邏輯：**以 `os.environ` 複製起手，只刪祕密**（`ANTHROPIC_API_KEY／OPENAI_API_KEY／GOOGLE_API_KEY／*_TOKEN` 等黑名單；`claude_cli` 刪全部 provider key，其他 kind 只保留該 model 的 provider key）；基本變數 PATH／SystemRoot／COMSPEC／TEMP／USERPROFILE／APPDATA 一律保留，否則 `claude.cmd` 起不來。Vertex 四個變數（`CLAUDE_CODE_USE_VERTEX` 等）**只在 `HARNESS2_VERTEX_PROJECT` 有設時才加**，預設不加（這台沒 Vertex）。
- 大概改哪裡：win/harness2/core/proposer.py、win/tests/test_core_proposer.py
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | audit_dir 有 `<label>.<key>.response.md` 非空 | `_cached` 回 Reply，`cached=True`、`cost_usd=0` | 測試 test_cached_hit_returns_reply |
| 1-2 | 異常 | response 檔存在但空白 | `_cached` 回 None | 測試 test_cached_blank_is_miss |
| 1-3 | 異常 | `require_workspace=True` 且無 workspace 目錄 | 回 None | 測試 test_cached_requires_workspace |
| 1-4 | 正常 | `_write_audit` 一個 ok 的 Reply | 寫出 mission／system／response／meta 四檔，meta 含 model、attempts、cost | 測試 test_write_audit_files |
| 1-5 | 攻擊 | label 含 `../`、空白、中文、`:` | 檔名只剩 `[A-Za-z0-9_.-]` 與 `_`，檔案在 audit_dir 裡面 | 測試 test_label_sanitized_no_escape |
| 1-6 | 正常 | `_harvest(tmp, "context/harness", label)` 目錄存在 | 複製到 `<audit_dir>/<safe>.workspace`，回該路徑 | 測試 test_harvest_copies_tree |
| 1-7 | 異常 | `_harvest` 的子路徑不存在 | 回 None，不丟例外 | 測試 test_harvest_missing_returns_none |
| 1-8 | 正常 | kind=`claude_cli`，環境有 `ANTHROPIC_API_KEY` | `env()` 不含該 key | 測試 test_env_claude_cli_strips_keys |
| 1-9 | 正常 | 任何 kind | `env()` 含 PATH、SystemRoot、USERPROFILE、TEMP（值同 os.environ） | 測試 test_env_keeps_base_windows_vars |
| 1-10 | 正常 | 未設 `HARNESS2_VERTEX_PROJECT` | `env()` 不含 `CLAUDE_CODE_USE_VERTEX`、`ANTHROPIC_VERTEX_PROJECT_ID` | 測試 test_env_no_vertex_by_default |
| 1-11 | 攻擊 | os.environ 塞 `FOO_API_KEY`、`BAR_SECRET`、`ANTHROPIC_AUTH_TOKEN` | 三個都被刪；`GITHUB_TOKEN` 這類已知非 provider 變數保留 | 測試 test_env_scrubs_token_and_api_key_patterns（黑名單＝明確清單＋`*_API_KEY`＋`*_SECRET*`；`*_TOKEN` 只列已知 provider） |

### 任務 2：`call()` 主迴圈（後端可注入）
- 做什麼：照上游實作：先查快取；`tries=max(1, attempts)`；每次建 `tempfile.mkdtemp(prefix="harness2-prop-")`，有 `context_dir` 就 copytree 到 `tmp/context`；依 `spec.kind` 呼叫 `_claude_cli` 或 `_opencode`；空回覆記 `last` 繼續；成功建 Reply、可 `harvest`、寫稽核、append `_calls`；`TimeoutExpired` 與其他例外都記進 `last`；用完全部次數 raise `ProposerError(attempts, cost_usd)` 並寫失敗稽核；`finally` 一律 rmtree。重試間隔 `sleep(10*(attempt-1))` 改成可注入的 `self._sleep`（預設 `time.sleep`），測試注入不等。`_SEM` 併發鎖維持。移除舊測試 `test_proposer_call_raises_not_implemented`。
- 大概改哪裡：win/harness2/core/proposer.py、win/tests/test_core_proposer.py
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | 假後端第一次回 ("hi", 0.01, "") | Reply.ok、text=hi、attempts=1、cost 0.01、`_calls` 長度 1 | 測試 test_call_success_first_try |
| 2-2 | 正常 | 快取有命中 | 不呼叫後端，回 cached Reply | 測試 test_call_uses_cache |
| 2-3 | 異常 | 假後端前兩次回空、第三次成功，attempts=3 | 成功，attempts=3，`_sleep` 被叫 2 次，參數 10、20 | 測試 test_call_retries_then_succeeds |
| 2-4 | 異常 | 假後端每次丟 `TimeoutExpired`，attempts=2 | raise ProposerError，訊息含 `timeout after`，attempts=2；失敗稽核 meta `ok=false` | 測試 test_call_timeout_raises |
| 2-5 | 異常 | 假後端丟 ValueError | ProposerError 訊息含 `ValueError` | 測試 test_call_generic_exception_recorded |
| 2-6 | 正常 | `harvest="context/harness"`，假後端在 tmp 寫出該目錄 | Reply.workspace 指向 audit_dir 下的 `.workspace`，內容相同 | 測試 test_call_harvest |
| 2-7 | 異常 | `harvest` 指定但後端沒寫出目錄 | Reply.ok 但 workspace None；舊的 `.workspace` 被刪 | 測試 test_call_harvest_missing_drops_stale |
| 2-8 | 正常 | 任何結果（成功或失敗） | `harness2-prop-*` 暫存目錄都不存在 | 測試 test_call_cleans_tmpdir |
| 2-9 | 正常 | 給 `context_dir` | 後端收到的 cwd 下有 `context/` 且檔案一致 | 測試 test_call_copies_context |
| 2-10 | 攻擊 | `context_dir` 指向不存在路徑或是檔案不是目錄 | 不複製、不丟例外，後端照常被叫 | 測試 test_call_bad_context_dir_ignored |

### 任務 3：`_claude_cli` 後端（Windows）
- 做什麼：照上游組命令：`[cli, "-p", "--output-format", "json", "--effort", effort]`；`cli = shutil.which("claude") or "claude"`（Windows 會是 `claude.cmd`）。`--dangerously-skip-permissions` 只在 `spec.skip_permissions` 為 True 時加（新欄位，預設 False，見「待老闆決定」）。**Windows 上（`cli` 以 `.cmd`／`.bat` 結尾）system 一律併進 stdin**（等同 SYSTEM_ARG_MAX=0），argv 只剩固定字串，因為 `.cmd` 是經 cmd.exe 啟動，argv 內的 `&`、`%VAR%`、`"` 會被 cmd.exe 解讀；非 Windows 照上游：system 超過 `SYSTEM_ARG_MAX` 才併進 stdin。`_write_audit` 的 meta 加 `skip_permissions` 欄位。`subprocess.run(list, input=stdin, cwd, env=self.env(), text=True, timeout=wall)`，不經 shell。解析 JSON：`result`／`text`；`is_error` 或 `subtype` 非 success → text 清空、err 帶 subtype；rc≠0 且無 text → err 帶 stderr 尾段；回 `(text, total_cost_usd, err)`。測試用一個假 `claude.cmd`／`claude.py`（寫在 tmp，monkeypatch `shutil.which`）印 JSON，絕不跑真的。
- 大概改哪裡：win/harness2/core/proposer.py、win/harness2/core/spec.py（ChannelSpec 加 `skip_permissions: bool = False`）、win/tests/test_core_proposer.py、win/tests/fixtures/fake_claude.py（含一個假 `claude.cmd` 包裝）
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | 假 claude 印 `{"result":"ok","total_cost_usd":0.02,"subtype":"success"}` | 回 ("ok", 0.02, "") | 測試 test_claude_cli_success |
| 3-2 | 正常 | 預設 spec | 命令列**不含** `--dangerously-skip-permissions`；含 `-p`、`--output-format json`、`--effort` | 測試 test_claude_cli_no_skip_permissions_by_default |
| 3-3 | 正常 | `skip_permissions=True` | 命令列含該旗標；稽核 meta 記 `skip_permissions: true` | 測試 test_claude_cli_skip_permissions_opt_in |
| 3-4 | 異常 | 假 claude 印 `{"is_error":true,"subtype":"error_max_turns","result":"x"}` | text 空，err 含 `error_max_turns` | 測試 test_claude_cli_error_payload |
| 3-5 | 異常 | 假 claude 印非 JSON 並 rc=1 | text 空，err 含 `rc=1` 與 stderr 尾段 | 測試 test_claude_cli_bad_json_rc1 |
| 3-6 | 正常 | system 長度 > SYSTEM_ARG_MAX，且 cli **不是** `.cmd`（用 `python fake_claude.py` 當 cli，才測得到上游分支） | stdin 以 `# SYSTEM INSTRUCTIONS` 開頭，命令列的 append-system-prompt 是短句 | 測試 test_claude_cli_long_system_goes_to_stdin |
| 3-7 | 攻擊 | mission 含 `" & del *`、反引號、`%PATH%` | 只出現在 stdin，不在命令列；假 claude 原樣收到 | 測試 test_claude_cli_mission_not_in_argv |
| 3-8 | 異常 | 假 claude 睡超過 wall | `subprocess.TimeoutExpired` 往上丟（由 call() 接） | 測試 test_claude_cli_timeout_propagates |
| 3-9 | 正常 | Windows 上 `shutil.which` 回 `claude.cmd` | 命令列第 0 項以 `.cmd` 結尾且能啟動（用假 .cmd） | 測試 test_claude_cli_resolves_cmd_shim |
| 3-10 | 攻擊 | cli 是 `.cmd`，system 含 `" & echo pwned > marker.txt`、`%PATH%`、換行 | argv 除固定字串外沒有 system 內容；假 claude 從 stdin 原樣收到；cwd 沒出現 marker.txt | 測試 test_claude_cli_system_not_in_argv_on_cmd_shim |

### 任務 4：`_opencode` 後端（Windows）
- 做什麼：照上游：寫 `MISSION.md`、`output/`、`opencode.json`（steps）；`OPENCODE_PERMISSION` JSON 的路徑用 `Path.as_posix()`；`XDG_DATA_HOME／XDG_STATE_HOME` 指到 tmp；命令 `[BUN, "run", "--cwd", <oc>/packages/opencode, "--conditions=browser", "src/index.ts", "run", prompt, "--dir", cwd, "--model", model, "--format", "json"]`，effort 有就加 `--variant`。`BUN` 與 `OPENCODE_DIR` 來自任務 1 的環境變數（`HARNESS2_BUN_PATH`、`HARNESS2_OPENCODE_DIR`）；checkout 不存在 → `FileNotFoundError`，訊息含路徑與環境變數名。回覆優先讀 `output/answer.md`，其次 stdout 文字；錯誤回 err。測試用假 bun 腳本。
- 大概改哪裡：win/harness2/core/proposer.py、win/tests/test_core_proposer.py、win/tests/fixtures/fake_bun.py
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | 假 bun 在 `output/answer.md` 寫 "ans" | 回 ("ans", cost, "") | 測試 test_opencode_reads_answer_file |
| 4-2 | 正常 | 假 bun 只印 JSON 事件含文字 | 回 stdout 解析出的文字 | 測試 test_opencode_falls_back_to_stdout |
| 4-3 | 異常 | `HARNESS2_OPENCODE_DIR` 指到沒有 `src/index.ts` 的目錄 | `FileNotFoundError`，訊息含該路徑與 `HARNESS2_OPENCODE_DIR` | 測試 test_opencode_missing_checkout_message |
| 4-4 | 異常 | 假 bun rc=1 無輸出 | 回 ("", cost, err 含 `rc=1`) | 測試 test_opencode_failure_err |
| 4-5 | 正常 | 任一呼叫 | `MISSION.md` 內容 = system + `---` + mission；`opencode.json` 的 steps = spec.steps | 測試 test_opencode_writes_mission_and_config |
| 4-6 | 攻擊 | cwd 路徑含空白與反斜線 | `OPENCODE_PERMISSION` 是合法 JSON，allow 只含 cwd 與 `cwd/**`，`*` 為 deny | 測試 test_opencode_permission_json_windows_path |
| 4-7 | 攻擊 | mission 含 shell 特殊字元 | 只進 `MISSION.md`，不進命令列 | 測試 test_opencode_mission_not_in_argv |

### 任務 5：實機冒煙（交老闆）
- 做什麼：老闆同意後，在這台用真的 `claude.cmd` 跑一次 `Proposer.call(mission="Reply with exactly: PONG", label="smoke")`，`skip_permissions=False`，timeout 120。記錄回覆、花費、稽核檔。
- 大概改哪裡：不改程式；win/.gitignore（加 `.harness2-audit/`）；輸出貼卡片，稽核檔放 `win/.harness2-audit/`
- 難度：D1
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 5-1 | 正常 | 真 claude，mission 要它回 PONG | Reply.ok，text 含 PONG，cost_usd > 0 或 0（訂閱制），meta 檔存在 | 交老闆（會呼叫真模型、可能計費；命令 `cd win && python -c "..."` 由整合窗在老闆同意後跑，輸出貼卡片） |
| 5-2 | 異常 | timeout=1 | ProposerError 含 `timeout after 1s` | 交老闆（同上，同一次授權內跑） |

---

## 共同驗收（每個任務都跑）
- `cd win && python -m pytest tests -q`：全過，案例數不得少於 165。
- 測試不呼叫真 `claude`／`opencode`／`bun`：測試模組有一個 autouse 夾具把 `shutil.which` 對 `claude`／`bun`／`opencode` 的查詢改成回假路徑，查不到就 fail（測試 test_guard_no_real_cli）。
- 突變測試：不做。理由：無既有工具，裝新套件要先過授權評估；本案以 44 列審核標準補強。
- lint：`ruff check win/` 若有工具；沒有則標交老闆（同 WIN-MM-01）。
- 卡片格式：aw_report_card。

## 四、開發順序
任務 1 → 2 → 3 → 4（3、4 互不依賴但同一工人一次一件）→ 審查 → 任務 5（老闆同意後）。

## 五、風險

| 風險 | 影響 | 緩解 |
|------|------|------|
| `--dangerously-skip-permissions` | CLI 可在本機動手 | 預設關，opt-in，稽核記錄；老闆決定 |
| 真 CLI 計費 | 花錢 | 測試全用假後端；真跑只在任務 5 且交老闆 |
| `.cmd` shim 在 subprocess 行為 | 啟動失敗 | 3-9 用假 .cmd 驗 |
| Windows 路徑進 JSON | OpenCode 權限失效 | 4-6 驗 as_posix 與合法 JSON |
| 暫存目錄殘留 | 磁碟累積、洩漏 context | 2-8 驗 finally 清除 |

## 審查
- 作者：待派（接案單預設 luna；D3 任務若第 1 輪沒過升 sol）
- 審計畫書：不同 AI，等級不低於作者
- 審計畫書只看：邊界是否完整、是否要拆單或縮小範圍。
- 審程式：任務 1～4 全完成後派，不是作者、等級不低於作者。

## 交件
- 結果用卡片格式（範本-老闆卡片報告.md）。

## 附錄：審查紀錄
- 第 1 輪（2026-12-03，獨立實例）：FAIL。必改：env() 改複製 os.environ 刪祕密、不強制 Vertex（補 1-9、1-10）；Windows `.cmd` 下 system 走 stdin（補 3-10）；任務 5 補 .gitignore。建議：BUN 環境變數沿用 `HARNESS2_BUN_PATH`、meta 加 skip_permissions、守門測試取代 grep。→ v0.2.0 全部已改，另加 1-11。
- 第 2 輪（2026-12-03，同一獨立實例）：PASS，無必改。建議已納入：1-11 黑名單改明確清單＋pattern 限縮；3-6 註明用非 .cmd 假 cli。

## 附錄：程式審查與完工紀錄
- 任務 1（luna，3f014e1）、任務 2（6ab7e28）、任務 3（3480fdf）、任務 4（6cac0aa）：整合窗機器驗收各自通過（測試 176→185→195→203）。
- 程式審查第 1 輪（獨立實例 Sonnet，2026-12-03）：FAIL，必改 1 項：任務 1 的 `_SCRUB_NAMES` 少上游六名（SLACK_BOT_TOKEN、SLACK_WEBHOOK_URL、JIRA_API_TOKEN、HARNESS2_BRIDGE_KEY、ANTHROPIC_BEDROCK_BASE_URL、CLAUDE_CODE_USE_BEDROCK）。
- 任務 1 第 2 輪（luna，6091110）：補六名、補 2 測試、清過時說明與兩個未用常數；204 測試。程式審查第 2 輪：PASS，無必改。
- 已知且不擋（交老闆知情）：`GH_TOKEN` 上游會刪、win 版目前與 `GITHUB_TOKEN` 同樣保留，待老闆決定；非內建 provider 的 `*_API_KEY`（OpenRouter 等）會被刪；守門夾具只擋 PATH 查詢；skip 預設關，`claude -p` 不能自行寫檔，需要的呼叫方自行設 `skip_permissions=True`；lint 無工具。
- 未做：任務 5 實機冒煙（會呼叫真 claude、可能計費，等老闆同意）。


---

## 任務 5 實機冒煙紀錄（2026-12-03，老闆授權「B 煙霧測試」）
- 環境：PowerShell、`~\.local\bin\claude.exe` 放 PATH 最前、模型 `claude-haiku-4-5`、`skip_permissions=False`、timeout 120。
- 5-1 **通過**：`Reply.ok=True`，text=`PONG`，1 次嘗試，8.0 秒，cost_usd 0.072328（API 估算，訂閱制不一定實扣）；稽核檔 mission／response／meta 三個都在 `win/.harness2-audit/`，meta 記 `skip_permissions: false`。
- 5-2 **通過**：`timeout=1` → `ProposerError: … timeout after 1s`。
- 環境注意：Git Bash 看不到老闆的 claude 登入（`loggedIn: false`），PowerShell 看得到；跑真 claude 請用 PowerShell。
- 待開單 D-11：`shutil.which("claude")` 在這台先找到 `AppData\Roaming\npm\claude.cmd`（桌面版啟動殼，報 rc 9009 找不到 CLI）。建議加環境變數指定 claude 路徑（例如 `HARNESS2_CLAUDE_PATH`）。

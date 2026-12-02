一般

# 派工稿：WIN-PROP 任務 3 `_claude_cli` 後端（Windows）

狀態：**定案並開工。** 老闆 2026-12-03：「照建議開工」（作者 luna、同分支 feat/win-prop）。
依據：`win/docs/計畫書-WIN-PROP-Proposer.call補實作.md` v0.2.0 任務 3；前置任務 1、2 完成（commit 3f014e1、6ab7e28）。老闆決定：**`--dangerously-skip-permissions` 預設關**，只有 `ChannelSpec.skip_permissions=True` 才加。

## 一句話
把 `_claude_cli` 從 `NotImplementedError` 改成真的呼叫 `claude -p --output-format json`，在 Windows 上安全地處理 `claude.cmd`（system 一律走 stdin），測試全用假 claude。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-PROP |
| 任務 | 任務 3：`_claude_cli` 後端 |
| 難易 | D3 |
| 作者（工人） | luna（第 1 輪沒過升 sol） |
| 審查 | 任務 1～4 全完成後派 |
| 分支 | `feat/win-prop`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼（照計畫書任務 3 原文）
照上游 `_claude_cli`（`D:\workspace\Haniess2\harness2C++\core\proposer.py` 第 201 行起，唯讀）：
- `cli = shutil.which("claude") or "claude"`（Windows 會是 `claude.cmd`）。命令 `[cli, "-p", "--output-format", "json", "--effort", spec.effort]`。
- **`--dangerously-skip-permissions` 只在 `spec.skip_permissions` 為 True 時加**；`ChannelSpec` 新增欄位 `skip_permissions: bool = False`（`win/harness2/core/spec.py`）。
- **Windows 上（cli 以 `.cmd`／`.bat` 結尾，不分大小寫）system 一律併進 stdin**（`# SYSTEM INSTRUCTIONS\n\n{system}\n\n# END\n\n{mission}`），argv 只加固定字串 `--append-system-prompt "Follow the SYSTEM INSTRUCTIONS block at the top of the message."`；非 `.cmd`：system 長度 ≤ `SYSTEM_ARG_MAX` 放 argv，超過才走 stdin（同上游）。原因：`.cmd` 經 cmd.exe 啟動，argv 內的 `&`、`%VAR%`、`"` 會被解讀。
- `subprocess.run(cmd, input=stdin, cwd=cwd, env=self.env(), text=True, encoding="utf-8", stdout=PIPE, stderr=PIPE, timeout=wall)`，**不經 shell**（不要 `shell=True`）。
- 解析：`_parse_json(stdout)` 取 `result`／`text`；`is_error` 或 `subtype` 非 success（且非 None）→ text 清空、err=`CLI error: {subtype} {text[:200]}`；rc≠0 且無 text → err=`rc={rc}: {stderr[-300:]}`；回 `(text, float(total_cost_usd or 0), err)`。
- `_write_audit` 的 meta 加 `skip_permissions` 欄位（值取 `self.spec.skip_permissions`）。
- 測試夾具：`win/tests/fixtures/fake_claude.py`（印假 JSON、可由環境變數控制輸出／rc／睡眠／把 stdin 與 argv 存檔）與一個假 `claude.cmd` 包裝（內容 `@python "%~dp0fake_claude.py" %*`）。測試把 `shutil.which("claude")` monkeypatch 成假路徑；**絕不跑真的 claude**。
- 大概改哪裡：win/harness2/core/proposer.py、win/harness2/core/spec.py、win/tests/test_core_proposer.py、win/tests/fixtures/fake_claude.py（含 fake_claude.cmd）

## 審核標準（計畫書任務 3，10 列，測試名一字不差）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | 假 claude 印 `{"result":"ok","total_cost_usd":0.02,"subtype":"success"}` | 回 ("ok", 0.02, "") | 測試 test_claude_cli_success |
| 3-2 | 正常 | 預設 spec | 命令列**不含** `--dangerously-skip-permissions`；含 `-p`、`--output-format json`、`--effort` | 測試 test_claude_cli_no_skip_permissions_by_default |
| 3-3 | 正常 | `skip_permissions=True` | 命令列含該旗標；稽核 meta 記 `skip_permissions: true` | 測試 test_claude_cli_skip_permissions_opt_in |
| 3-4 | 異常 | 假 claude 印 `{"is_error":true,"subtype":"error_max_turns","result":"x"}` | text 空，err 含 `error_max_turns` | 測試 test_claude_cli_error_payload |
| 3-5 | 異常 | 假 claude 印非 JSON 並 rc=1 | text 空，err 含 `rc=1` 與 stderr 尾段 | 測試 test_claude_cli_bad_json_rc1 |
| 3-6 | 正常 | system 長度 > SYSTEM_ARG_MAX，且 cli **不是** `.cmd`（用 `python fake_claude.py` 當 cli，才測得到上游分支） | stdin 以 `# SYSTEM INSTRUCTIONS` 開頭，命令列的 append-system-prompt 是短句 | 測試 test_claude_cli_long_system_goes_to_stdin |
| 3-7 | 攻擊 | mission 含 `" & del *`、反引號、`%PATH%` | 只出現在 stdin，不在命令列；假 claude 原樣收到 | 測試 test_claude_cli_mission_not_in_argv |
| 3-8 | 異常 | 假 claude 睡超過 wall | `subprocess.TimeoutExpired` 往上丟 | 測試 test_claude_cli_timeout_propagates |
| 3-9 | 正常 | `shutil.which` 回 `claude.cmd` | 命令列第 0 項以 `.cmd` 結尾且真的能啟動（用假 .cmd） | 測試 test_claude_cli_resolves_cmd_shim |
| 3-10 | 攻擊 | cli 是 `.cmd`，system 含 `" & echo pwned > marker.txt`、`%PATH%`、換行 | argv 除固定字串外沒有 system 內容；假 claude 從 stdin 原樣收到；cwd 沒出現 marker.txt | 測試 test_claude_cli_system_not_in_argv_on_cmd_shim |

## 共同驗收
- `cd win && python -m pytest tests -q`：全過，案例數 ≥ 185 + 10 = 195。
- 既有 `test_guard_no_real_cli` 夾具要維持有效；新測試用自己的假 cli 路徑覆蓋它。
- 不呼叫真 claude／opencode／bun、不裝套件、不碰 macOS／上游／main、不推送、不 stash。

## 完成定義
- 10 列全過，附 pytest 輸出。改檔只在清單內，多改的列出。
- 提交到 `feat/win-prop`，訊息開頭 `WIN-PROP-3:`，署名 Claude Haiku 5.5。**不推送。**

## 輪次紀錄
- 第 1 輪（luna，commit 3480fdf）：10 列全過，195 測試（整合窗重跑）。skip 旗標預設 False、無 shell=True。與上游差異 2 點留審查員看：UTF-8 加 errors=replace；rc≠0 且非 JSON 時 text 清空。→ 完成，待任務 1～4 合審。

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

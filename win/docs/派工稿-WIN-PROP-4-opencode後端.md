一般

# 派工稿：WIN-PROP 任務 4 `_opencode` 後端（Windows）

狀態：**定案並開工。** 老闆 2026-12-03：「照建議開工」（作者 luna、同分支 feat/win-prop）。
依據：`win/docs/計畫書-WIN-PROP-Proposer.call補實作.md` v0.2.0 任務 4；前置任務 1～3 完成（commit 3f014e1、6ab7e28、3480fdf）。

## 一句話
把 `_opencode` 從 `NotImplementedError` 改成真的用 bun 跑 OpenCode，路徑與權限 JSON 在 Windows 上要正確；這台沒有 bun 和 OpenCode checkout，所以缺環境時要清楚說缺什麼，測試全用假 bun。

## 七欄接案單

| 欄 | 內容 |
|---|---|
| 案名 | Harness² win 版 WIN-PROP |
| 任務 | 任務 4：`_opencode` 後端 |
| 難易 | D3 |
| 作者（工人） | luna（第 1 輪沒過升 sol） |
| 審查 | 本任務完成後，任務 1～4 一起派審查員 |
| 分支 | `feat/win-prop`（共用），一個 commit |
| 預估 | 1 個工作階段 |

## 做什麼（照計畫書任務 4 原文）
照上游 `_opencode`（`D:\workspace\Haniess2\harness2C++\core\proposer.py` 第 244 行起，唯讀）：
- 在 `cwd` 寫 `MISSION.md`（`{system}\n\n---\n\n{mission}`，無 system 就只有 mission）、建 `output/`、寫 `opencode.json`（`{"agent":{"build":{"steps": spec.steps}}}`）。
- prompt 固定句：「Read MISSION.md first. Do what it asks. Reply with the requested output as your final message AND save it verbatim to output/answer.md.」
- 環境：`env = self.env()`；`OPENCODE_PERMISSION` = JSON `{"external_directory": {"*": "deny", <cwd>: "allow", <cwd>/**: "allow"}}`，**路徑一律 `Path.as_posix()`**（Windows 反斜線進 JSON 會壞）；`XDG_DATA_HOME`、`XDG_STATE_HOME` 指到 `cwd/.ocdata`、`cwd/.ocstate`。
- 命令：`[BUN, "run", "--cwd", <oc>/packages/opencode, "--conditions=browser", "src/index.ts", "run", prompt, "--dir", cwd, "--model", spec.model, "--format", "json"]`；`spec.effort` 有值就加 `--variant effort`。`BUN` 取自 `HARNESS2_BUN_PATH`（任務 1 已建，沿用 substrate/opencode.py 的名稱），`<oc>` 取自 `HARNESS2_OPENCODE_DIR`。
- `_opencode_dir()`：checkout 缺 `packages/opencode/src/index.ts` → `FileNotFoundError`，訊息含完整路徑與 `HARNESS2_OPENCODE_DIR` 這個名稱。bun 不存在（路徑檔案不存在且 `shutil.which` 也找不到）→ `FileNotFoundError`，訊息含 `HARNESS2_BUN_PATH`。
- `subprocess.run`：list、不經 shell、`encoding="utf-8", errors="replace"`、有 timeout。
- 回覆優先序：stdout 有解析錯誤 → 回 `("", cost, err)`；`output/answer.md` 有內容 → 回它；否則 stdout 文字；都沒有 → `("", cost, f"rc={rc}: ...")`。（照上游，helpers `_opencode_stdout`、`_opencode_cost`、`_strip_oc_banner` win 已有。）
- 測試夾具：`win/tests/fixtures/fake_bun.py`（從環境變數決定行為：寫 `output/answer.md`、印 JSON 事件、rc、並把收到的 argv 與環境變數 `OPENCODE_PERMISSION` 存檔）。測試把 `HARNESS2_BUN_PATH` 指到一個能啟動假 bun 的檔（可建 `fake_bun.cmd`：`@python "%~dp0fake_bun.py" %*`），`HARNESS2_OPENCODE_DIR` 指到 tmp 內假建的 `packages/opencode/src/index.ts`。**絕不跑真 bun／opencode**。
- 大概改哪裡：win/harness2/core/proposer.py、win/tests/test_core_proposer.py、win/tests/fixtures/fake_bun.py（含 fake_bun.cmd）

## 審核標準（計畫書任務 4，7 列，測試名一字不差）

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | 假 bun 在 `output/answer.md` 寫 "ans" | 回 ("ans", cost, "") | 測試 test_opencode_reads_answer_file |
| 4-2 | 正常 | 假 bun 只印 JSON 事件含文字 | 回 stdout 解析出的文字 | 測試 test_opencode_falls_back_to_stdout |
| 4-3 | 異常 | `HARNESS2_OPENCODE_DIR` 指到沒有 `src/index.ts` 的目錄 | `FileNotFoundError`，訊息含該路徑與 `HARNESS2_OPENCODE_DIR` | 測試 test_opencode_missing_checkout_message |
| 4-4 | 異常 | 假 bun rc=1 無輸出 | 回 ("", cost, err 含 `rc=1`) | 測試 test_opencode_failure_err |
| 4-5 | 正常 | 任一呼叫 | `MISSION.md` 內容 = system + `---` + mission；`opencode.json` 的 steps = spec.steps | 測試 test_opencode_writes_mission_and_config |
| 4-6 | 攻擊 | cwd 路徑含空白與反斜線（用 tmp 內帶空白的子目錄） | `OPENCODE_PERMISSION` 是合法 JSON，allow 只含 cwd 與 `cwd/**`（as_posix），`*` 為 deny | 測試 test_opencode_permission_json_windows_path |
| 4-7 | 攻擊 | mission 含 `" & del *`、`%PATH%`、反引號 | 只進 `MISSION.md`，不進命令列 | 測試 test_opencode_mission_not_in_argv |

**整合窗追加（派工稿補強，審查員可擋）：** 另加 1 個異常測試 `test_opencode_missing_bun_message`：`HARNESS2_BUN_PATH` 指到不存在的檔且 PATH 找不到 → `FileNotFoundError`，訊息含 `HARNESS2_BUN_PATH`。原因：這台沒裝 bun，這是最可能遇到的真實狀況。總測試數 ≥ 195 + 8 = 203。

## 共同驗收
- `cd win && python -m pytest tests -q`：全過，案例數 ≥ 203。
- 守門夾具 `test_guard_no_real_cli` 維持有效。
- 不呼叫真 claude／opencode／bun、不裝套件、不下載、不碰 macOS／上游／main、不推送、不 stash。
- 完成後 `grep -n "NotImplementedError(" win/harness2/core/proposer.py` 應該沒有結果。

## 完成定義
- 8 列全過，附 pytest 輸出。改檔只在清單內，多改的列出。
- 提交到 `feat/win-prop`，訊息開頭 `WIN-PROP-4:`，署名 Claude Haiku 5.5。**不推送。**

## 重做規則（照總表）
第 1 次沒過同人修；第 2 次換 sol；第 3 次停、找根因、交老闆。

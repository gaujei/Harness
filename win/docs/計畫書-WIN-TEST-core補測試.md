一般

### 計畫書：win 版 core 八個無測試模組補測試（WIN-TEST）

**版本**: v0.2.1（獨立審查第 2 輪 PASS）
**日期**: 2026-12-03
**狀態**: 獨立審查第 2 輪 PASS（2026-12-03）。待老闆核可後派工。
**依據**: `win/docs/開發計畫書.md` 與 `macOS/docs/開發計畫書.md` §1.3、§2.1 都寫「`ledger`、`runmark`、`context`、`library`、`judge`、`selection`、`recursion`、`report` 無測試」。`win/tests/conftest.py` 已有 `sample_runmark`、`sample_ledger_entry`、`sample_judged_row`、`sample_summary`、`sample_selection_record`、`mock_substrate`、`make_bench_spec`、`tmp_library` 等夾具，但目前沒有任何測試用它們。

## 老闆原話
「繼續未實作的工作任務」
「補 core 測試」

## 目的
替八個沒有測試的 core 模組補上測試，讓日後改動（含兩個平台抽共用）有安全網，並用測試找出現有行為的缺陷。

## 範圍外
- **不改任何正式程式**（`win/harness2/` 下的非測試檔一律不動）。測試踩到真缺陷時：寫成 `@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，在卡片「還有其他」列出，修缺陷另開單。
- 不碰 `macOS/`、上游 `harness2C++`、`main`。
- 不呼叫真 `claude`／`opencode`／`bun`、不連網、不花錢；`Proposer`、adapter、substrate 一律用假物件。
- 不測 `benchmarks/`（匯入就失敗，另單）。
- 不做突變測試（無工具、需授權評估）。

## 共同規則（每個任務都適用）
- 測試檔放 `win/tests/`，一個任務一個檔；暫存一律用 `tmp_path`，不寫倉庫與家目錄。
- 優先使用 `conftest.py` 既有夾具；缺的假物件（假 adapter、假 Proposer）寫在該測試檔或 `win/tests/fixtures/`，兩個以上檔要共用才放 `fixtures/`。
- 斷言要驗行為結果，不能只呼叫不斷言。
- 與上游（`D:\workspace\Haniess2\harness2C++\core\`，唯讀）行為不同時，以上游為準判斷是不是缺陷。
- 案例數計算：`passed + xfailed`；目前基準 204。
- **已知缺陷的寫法**：預期會踩到的真缺陷，寫成 `@pytest.mark.xfail(strict=True, reason="DEFECT: …")`，斷言的是「應有的正確行為」；缺陷被修好時會 XPASS 變紅提醒移除標記。依賴 Windows 行為的（反斜線路徑）再加 `@pytest.mark.skipif(sys.platform != "win32", reason=...)`，否則在非 Windows 機器上會 XPASS 誤報。
- **特徵測試**（characterization）：行為雖怪但屬現況、不一定是缺陷的，寫成一般測試釘住現況，並在卡片「還有其他」標註讓老闆判斷。
- 寫路徑逃逸或例外行為的測試前，先用一行 Python 實測確認現況再寫斷言。

---

## 原子任務

### 任務 1：ledger 與 runmark 測試
- 做什麼：新增 `tests/test_core_ledger_runmark.py`，覆蓋 `core/ledger.py`（預算恆等式）與 `core/runmark.py`（完成標記與指紋）。
- 大概改哪裡：win/tests/test_core_ledger_runmark.py
- 難度：D2
- 列數說明（14 列，超過 12）：兩個都是純函式模組，單檔，沒有假物件，不拆。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | k=2，8 個不同 label 的 rollout、6 個不同 label 的 session | `assert_identity()` 不丟例外；`R==8`、`P==6`；`expected_rollouts(3)==12`、`expected_sessions(3)==9` | 測試 test_ledger_identity_holds |
| 1-2 | 異常 | k=2，只記 7 個 rollout | 丟 `BudgetError`，訊息含 `R=7 (want 8)` | 測試 test_ledger_identity_short_rollouts |
| 1-3 | 異常 | k=2，8 個 rollout 但兩個 label 相同 | 丟 `BudgetError`，訊息含 `DUPLICATE labels`（重複先於計數檢查） | 測試 test_ledger_identity_duplicate_label |
| 1-4 | 正常 | rollout 0.1 與 0.2、session 0.05 | `usd==0.35`、`rollout_usd==0.3`、`session_usd==0.05`（四捨五入到 6 位，無浮點尾巴） | 測試 test_ledger_usd_split_rounding |
| 1-5 | 正常 | 兩個 session 的 attempts 分別 1、3，一個 cached | `to_dict()` 的 `session_attempts==4`、`expected_R==4k`、`expected_P==3k`、`rollouts`／`sessions` 標籤清單正確 | 測試 test_ledger_to_dict_fields |
| 1-6 | 邊界 | k=0 的空 ledger | `assert_identity()` 通過 | 測試 test_ledger_k_zero_empty |
| 1-7 | 正常 | `fingerprint(None)`、不存在的目錄、同內容兩目錄 | 分別回 `"base"`、`"absent"`、相同的 16 字元值 | 測試 test_fingerprint_base_absent_stable |
| 1-8 | 正常 | 目錄含 `__pycache__/x.pyc`、`.DS_Store`、`.adapt_complete` | 這些不影響指紋；改任一正式檔內容或檔名則指紋改變 | 測試 test_fingerprint_ignores_byproducts_detects_change |
| 1-9 | 正常 | `mark_complete` 後 `read_mark` | `version==1`、`run_id`、`harness`＝該目錄指紋，`extra` 欄位併入；目錄裡沒有殘留 `.tmp` 檔 | 測試 test_mark_roundtrip_atomic |
| 1-10 | 正常 | 同 harness 的 `is_complete`；改 harness 後；`match_harness=False` | 依序 True、False、True | 測試 test_is_complete_harness_match |
| 1-11 | 正常 | 標記帶 inputs；`inputs` 相同、不同、`None`；舊標記（無 inputs 欄位）搭配任意 inputs | 依序 True、False、True；舊標記 True | 測試 test_is_complete_inputs_rules |
| 1-12 | 異常 | 沒有標記、標記不是合法 JSON、`version` 不是 1 | `read_mark` 回 None 或 `is_complete` 為 False，不丟例外；`why_not` 文字分別含 `.adapt_complete`、`marker version`、`reusable`（相符時） | 測試 test_is_complete_missing_corrupt_version |
| 1-13 | 攻擊 | 標記檔內容是合法 JSON 但非物件：`[1]`、`"x"`、`123`（`[]` 另測，回 False） | **現況實測：`is_complete` 與 `why_not` 都丟 `AttributeError`**。測試斷言應有行為「回 False、不丟例外」，標 xfail strict（DEFECT）；`[]` 一例為一般測試 | 測試 test_is_complete_non_dict_marker（DEFECT）與 test_is_complete_empty_array_marker |
| 1-14 | 正常 | `inputs_fingerprint`：同 prompt 同檔案；改 prompt；改檔案內容；`files_dir=None` | 依序相同、不同、不同、穩定不丟例外 | 測試 test_inputs_fingerprint_sensitivity |

### 任務 2：judge 與 report 測試
- 做什麼：新增 `tests/test_core_judge_report.py`，覆蓋 `core/judge.py`（評分與寫檔）與 `core/report.py`（彙整與渲染警告）。
- 大概改哪裡：win/tests/test_core_judge_report.py
- 難度：D2
- 列數說明（14 列，超過 12）：同上，兩個純邏輯模組、單檔、假 adapter 只需一個 `score` 方法，不拆。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | `has_grade` 四組：(0,5)、(None,5)、(3,0)、(3,None) | 依序 True、False、False、False；`Scored.frac` 3/4 為 0.75，未評分為 None | 測試 test_has_grade_and_frac |
| 2-2 | 正常 | 假 adapter.score 回 `{"n_passed":4,"n_criteria":4}` 與 `{"n_passed":3,"n_criteria":4}`，另一個明示 `all_pass` | `judge_one` 的 `all_pass` 依序 True、False、尊重明示值；`raw` 存原始回傳 | 測試 test_judge_one_scores |
| 2-3 | 異常 | adapter.score 丟 `RuntimeError("boom")`；回傳空 dict | `error` 依序為 `RuntimeError: boom`、`judge returned nothing`；皆未評分，不丟例外 | 測試 test_judge_one_failure_and_empty |
| 2-4 | 正常 | `judge_selections` 三筆 ok 的 selection，`parallel=2` | 回 3 筆 `Scored`，label／run_id 對應正確（比對集合，不依賴順序） | 測試 test_judge_selections_parallel |
| 2-5 | 異常 | selection `ok=False`、缺 `chosen_run_dir`、缺 `chosen_label` | 各產生一筆 `error=="selection did not complete successfully"`，不呼叫 adapter | 測試 test_judge_selections_incomplete_skipped |
| 2-6 | 正常 | 舊格式 selection 用 `arm` 欄位、無 `mode` | `Scored.mode` 取自 `arm` | 測試 test_judge_selections_legacy_arm_key |
| 2-7 | 邊界 | 空的 selections | 回 `[]` | 測試 test_judge_selections_empty |
| 2-8 | 正常 | `write` 寫到不存在的父目錄；`raw` 內含 `Path` 物件 | 建出父目錄；JSON 可讀回，含 `frac`、`graded`；`Path` 以字串輸出 | 測試 test_write_creates_dirs_and_serialises |
| 2-9 | 正常 | `summarise` 兩個 mode 的 rows，其中一筆未評分 | 每個 (mode,k) 一個 Summary；`n_ungraded` 正確；`score==round(100*mean(frac),2)`、`all_pass` 百分比正確；`fell_back`、`usd` 由參數注入 | 測試 test_summarise_groups_and_scores |
| 2-10 | 正常 | agg 的 `agg1`、`c1`、`base0`；seq（k=2）的 `c1`、`c3` | 分類依序為 final、candidate、base；seq 的 `c1` 為 final、`c3` 為 candidate | 測試 test_summary_kind_classification |
| 2-11 | 正常 | `Summary.line`：`n=0`、`bench="lab"`、含 ungraded 與 fell_back | 依序含 `no graded task`、`partial`＋`pass`、`ungraded N`＋`fell back N` | 測試 test_summary_line_variants |
| 2-12 | 正常 | `render`：k=1 同時有 agg 與 seq；某 mode `chose_final` ≤ 25% n；`kept_base` ≥ 80% n；`fell_back>0`；兩種 `metric` | 輸出依序含 `NOISE FLOOR`、`WARNING` 的 final 警告、reference output 警告、`fell back to the inherited harness`、`MIXED scoring units`；列依 (k,mode) 排序；有 title 時有 `=` 底線 | 測試 test_render_notes_and_warnings |
| 2-13 | 攻擊 | `render` 的 k=1 summaries 為 `agg` 加 `foo`（非 `seq`）；另測 `Scored.raw` 為非 dict | **現況實測：`render` 丟 `KeyError: 'seq'`**。斷言應有行為「不丟例外」，xfail strict（DEFECT）；`raw` 非 dict 時 `metrics` 為空（一般測試） | 測試 test_render_unknown_mode_at_k1（DEFECT）與 test_summarise_non_dict_raw |
| 2-14 | 邊界 | `summarise([])`、`render([])` | 依序回 `[]`、空字串 | 測試 test_summarise_render_empty |

### 任務 3：library 測試
- 做什麼：新增 `tests/test_core_library.py`，覆蓋 `core/library.py`（經驗庫）。
- 大概改哪裡：win/tests/test_core_library.py
- 難度：D2
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | `slug("a/b")`、`domain_dir("Foo / Bar")`、`domain_dir` 含反斜線的 `a\b`、`domain_dir("")`、`root_for` 有無 `tag`／`variant` | `a__b`、`Foo__Bar`、`a__b`、`unknown`；`tag` 時路徑 `<base>/<bench>/<tag>`，否則 `k<k>[-variant]` | 測試 test_library_name_helpers |
| 3-2 | 正常 | `has_experience`：三欄皆非空字串；缺一欄；某欄空白；非 dict | True、False、False、False | 測試 test_has_experience |
| 3-3 | 正常 | `Library.add` 一個含 skill 的 tree 與完整 experience；再加第二個 task | 寫出 `harnesses/<slug>/harness/` 與 `EXPERIENCE.md`（含 task 標題、`adopted`、`Transferable lesson`、cue）；`INDEX.md` 列出兩個 entry；`entries()` 排序；`context_dir()` 回目錄；`tree_of` 讀回相同 tree | 測試 test_library_add_and_index |
| 3-4 | 異常 | `add` 的 experience 缺欄位或為 None | 回 None，磁碟上什麼都沒寫（`exists()` 為 False） | 測試 test_library_add_without_experience_noop |
| 3-5 | 攻擊 | `add` 的 tree 內容含 `deterministic_eval_summary`；或 experience／why 文字含 `"pass_rate"` | 丟 `ValueError`，且 `entry_dir` 沒有被建立 | 測試 test_library_add_rejects_grader_verdicts |
| 3-6 | 攻擊 | `add` 的 task_id 為含反斜線的 `..\evil`；僅 Windows 執行 | **現況實測：`entry_dir` 解析到 `<domain>/evil`，逃出 `harnesses/`**。斷言應有行為「仍在 `harnesses/` 之內（`resolve()` 判斷）」，xfail strict（DEFECT）＋ skipif 非 win32 | 測試 test_library_entry_dir_backslash_cannot_escape（DEFECT） |
| 3-7 | 攻擊 | `add` 的 task_id 為 `../evil`（斜線） | `slug` 轉成 `..__evil`，`entry_dir` 在 `harnesses/` 之內（現況安全，一般測試） | 測試 test_library_entry_dir_slash_stays_inside |
| 3-8 | 正常 | `forget` 含未知 task；`retain` 只留指定的 | 未知被忽略；被刪的 entry 消失且 INDEX 重建；`retain` 後只剩指定者 | 測試 test_library_forget_and_retain |
| 3-9 | 邊界 | 空 domain 的 `rebuild_index`、`context_dir()` | INDEX 含 `_(empty`；`context_dir()` 為 None | 測試 test_library_empty_domain |

### 任務 4：context 測試
- 做什麼：新增 `tests/test_core_context.py`，覆蓋 `core/context.py`（證據樹與洩漏檢查）。假 adapter 建在 `win/tests/fixtures/fake_adapter.py`（可重用 `make_bench_spec`、`mock_substrate`），之後任務 5、6、7、8 重用。
- 大概改哪裡：win/tests/test_core_context.py、win/tests/fixtures/fake_adapter.py
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | `assert_no_leak_paths`：樹內有 `answers/key.json`，pattern `answers/*`；巢狀同名；無 pattern；根目錄不存在 | 前兩者丟 `ValueError` 且訊息列出命中路徑（最多 8 個）；後兩者靜默通過 | 測試 test_assert_no_leak_paths |
| 4-2 | 攻擊 | `assert_no_grader_verdicts`：檔名含 marker；`.md` 內文含 marker；`.bin` 內含 marker；markers 為空 | 前兩者丟 `ValueError`（內文版訊息含偏移量）；`.bin` 不掃描、空 markers 都通過 | 測試 test_assert_no_grader_verdicts_name_and_body |
| 4-3 | 攻擊 | `assert_tree_has_no_grader_verdicts`：dict 的 key 含 marker；value 含 marker；副檔名不在掃描清單 | 前兩者丟 `ValueError`；第三者通過 | 測試 test_assert_tree_no_grader_verdicts |
| 4-4 | 正常 | `context.build` 用假 adapter（含 `task_files`），給 2 個 rollout、`harness_dir`、`library_dir` | 目標已存在時先清空；寫出 `task.md`、`source/`、`rollouts/`、`deliverables/`、`harness/`、`library/`；`ContextTree` 的 `rollouts`、`harness_files`、`library`、`source_files` 正確 | 測試 test_context_build_layout |
| 4-5 | 異常 | `build` 時所有 rollout 的軌跡都讀不出來 | 丟 `RuntimeError`，訊息含 `no trajectory could be rendered` | 測試 test_context_build_all_rollouts_fail |
| 4-6 | 攻擊 | `build` 的 `harness_dir` 內有符合 `leak_globs` 的檔 | 丟 `ValueError`，且 `dest/harness` 內沒有該檔（leak_globs 在複製前檢查，現況成立） | 測試 test_context_build_blocks_leak_globs_before_copy |
| 4-7 | 攻擊 | `build` 的 `harness_dir` 內某檔內文含 grader marker | 丟 `ValueError`（現況成立，一般測試釘住）。**現況（讀程式確認，須先實測）：該檔已被複製進 `dest/harness` 且 `dest` 未清理**；斷言應有行為「失敗後 `dest` 內沒有被擋的檔」，xfail strict（DEFECT） | 測試 test_context_build_marker_in_harness_raises 與 test_context_build_marker_leaves_no_copy（DEFECT） |
| 4-8 | 正常 | `ContextTree.layout` 與 `mission`：只有 task 時；有 8 個 rollout、`deliverables_mode="names"` | layout 只提到存在的部分；8 個 rollout 顯示前 6 個加 `(+2 more)`；names 模式含 `names only`；`mission` 含 job 與 `# YOUR EVIDENCE` | 測試 test_context_layout_and_mission |

### 任務 5：selection 測試
- 做什麼：新增 `tests/test_core_selection.py`，覆蓋 `core/selection.py`。`Proposer` 用假物件（`call()` 回傳預先設定的 `Reply` 或丟 `ProposerError`），adapter 用任務 4 的 `fixtures/fake_adapter.py`。
- 大概改哪裡：win/tests/test_core_selection.py
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 5-1 | 正常 | `_anon_id(0,25,26,27)`；`assign_ids` 同輸入跑兩次、換 mode | `A`、`Z`、`AA`、`AB`；同輸入結果完全相同；換 mode 後映射可不同；映射的值恰為輸入 label 集合 | 測試 test_anon_ids_and_assign_ids_stable |
| 5-2 | 正常 | `order_graded_first`；`selection_pool` 的 agg k=2、seq k=2、缺一個 label | 已評分者在前、相對順序不變、不丟棄；agg 回 `agg1,agg2`、seq 回 `c1,c2`，不含 base；缺的 label 略過 | 測試 test_order_and_pool_construction |
| 5-3 | 正常 | `run_selection`，假 prop 回含 choice 區塊選 `A` 與 `<why>reason</why>` 的文字 | `ok=True`、`chosen_label==id_map["A"]`、`chosen_run_id` 正確、`why=="reason"`、`usd` 累加；`work_dir/selection/<mode><k>/selection.json` 存在且含 `chosen_run_dir` | 測試 test_run_selection_happy_path |
| 5-4 | 異常 | 假 prop 回沒有 choice 區塊的文字；回不在 id_map 的 id；丟 `ProposerError`（帶 `cost_usd`） | 三種都不丟例外，`fallback=True`、`error` 有原因。選擇規則（`_fallback`）：池裡有 base 標籤就選字典序最小的 base（與 `pool_kind` 無關）；否則 `pool_kind="finals"` 選標籤字典序最小的（`agg1<agg10<agg2`；這一支的測試池內**不放 base 標籤**，才驗得到字典序分支）；ProposerError 的 `cost_usd` 併入 `usd` | 測試 test_run_selection_fallbacks |
| 5-5 | 特徵 | 同 5-4 的任一 fallback 成功案例，再交給 `judge_selections` | **現況：fallback 成功後 `ok` 仍為 False**（只有 try 內成功才設 True），因此 `judge_selections` 會把它當「selection did not complete successfully」略過、不評分。釘住 `ok is False` 與被略過；卡片標註是否為預期設計，請老闆判斷（與上游一致，不是 win 獨有） | 測試 test_run_selection_fallback_ok_false_and_not_judged |
| 5-6 | 異常 | `mixed` 模式但池中沒有 base 且選擇失敗 | 回 `ok=False`，`error` 含 `no delivered base artifact` | 測試 test_run_selection_no_base_no_fallback |
| 5-7 | 異常 | 所有候選都沒有產出 artifact（空池） | 回 `error=="no candidate produced an artifact"`，不呼叫 prop | 測試 test_run_selection_empty_pool |
| 5-8 | 攻擊 | 候選的 deliverable 內容含 grader marker | `run_selection` 在呼叫 prop 前就丟 `ValueError`，prop 一次都沒被呼叫 | 測試 test_run_selection_blocks_grader_verdicts |
| 5-9 | 攻擊 | 假 prop 回的 choice 文字逐一為（參數化）：前後有空白與換行的 `A`、單行 choice 區塊選 `A`、小寫 `a`、`../x`、`A` 後面再跟 `B` | 現況實測：前兩者**選中 A**（`ok=True`，正則會吃掉前後空白與換行）；小寫 `a` 因不在 id_map 走 fallback；`../x` 與 `A` 加 `B` 兩行正則不匹配、走 fallback；全部不丟例外 | 測試 test_run_selection_choice_text_variants |
| 5-10 | 正常 | `trivial_selection` 一個 final | `trivial=True`、`ok=True`、`chosen_id=="A"`、不呼叫 prop，`selection.json` 同 `run_selection` 的位置與欄位 | 測試 test_trivial_selection_single_final |
| 5-11 | 異常 | `trivial_selection` 給 2 個候選；給 0 個 | 依序丟 `ValueError`；`ok=False` 且 `error` 含 `no candidate` | 測試 test_trivial_selection_bad_counts |
| 5-12 | 正常 | `reflect_adoption`，假 prop 回含 `<experience>`、`<edits>` 的文字；另測 prop 丟 `ProposerError` 或回沒有 `<experience>` 的文字 | 前者回 dict 含 `cue`／`lesson`／`evidence`，可被 `Library.add` 接受（`has_experience` 為 True）；後兩者不丟例外，回的 dict 使 `has_experience` 為 False | 測試 test_reflect_adoption_parses_and_degrades |

### 任務 6：recursion 輔助函式與資料類別測試
- 做什麼：新增 `tests/test_core_recursion_helpers.py`，覆蓋 `core/recursion.py` 的 `Stage`、`ModeResult`、`_accept_tree`、`_roll`、`_roll_many`、`_record_sessions`、`run_mode` 分派。
- 大概改哪裡：win/tests/test_core_recursion_helpers.py
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 6-1 | 正常 | `ModeResult` 有 finals、無 errors、stage 都成功；再分別：無 finals、有 errors、某 stage `execution_failed` | `ok` 依序 True、False、False、False；`fell_back` 只列 `fell_back=True` 的 label；`to_dict()` 含 `finals`、`stages`、`ledger`（有 ledger 時）且 stage 的 `error` 截斷在 400 字元內 | 測試 test_mode_result_ok_and_to_dict |
| 6-2 | 正常 | `_accept_tree`：新 tree 與 fallback 相同；有新增檔 | 依序回 `(kept_base=True, "")`、`(False, "")` | 測試 test_accept_tree_kept_base_flag |
| 6-3 | 異常 | `_accept_tree`：新 tree 驗證失敗（例如保留名稱的 script）；adapter.validate_tree 丟 `ValueError`；tree 內含 grader marker | 回非空的錯誤字串，不丟例外 | 測試 test_accept_tree_rejections |
| 6-4 | 正常 | `_roll` 用假 adapter：`execute` 回存在的目錄、`delivered` 為 True | 回 `RunView(ok=True, delivered=True)`；`ledger` 多一筆 rollout；`tree` 有給時寫出 `work_dir/harnesses/<label>`；`tree=None` 時 `harness_dir` 為 None | 測試 test_roll_success_records_rollout |
| 6-5 | 異常 | `_roll`：`execute` 丟例外；回不存在的目錄 | 兩者都不丟例外：`ok=False`、`delivered=False`、`error` 含 `RuntimeError` 或 `missing run directory`；`record=True` 時 ledger 仍記一筆 | 測試 test_roll_failures_are_recorded_not_raised |
| 6-6 | 正常 | `_roll_many` 4 個 item，`width=4` 與 `width=1` | 兩種寬度的結果字典相同；ledger 的 rollout label 順序都等於輸入順序（併發也一樣） | 測試 test_roll_many_ledger_order_stable |
| 6-7 | 邊界 | `_roll_many` 空 items；`width=0` | 空 items 回 `{}`；`width=0` 視為 1，不丟例外 | 測試 test_roll_many_empty_and_zero_width |
| 6-8 | 正常 | `_record_sessions` 兩個 stage（一個 cached、attempts=2） | ledger 的 session label 順序同 stage 順序，`attempts`、`cached` 被帶入 | 測試 test_record_sessions_order |
| 6-9 | 異常 | `run_mode("agg"…)`、`run_mode("seq"…)`、`run_mode("zzz"…)` | 前兩者分派到 `run_parallel`／`run_sequential`（monkeypatch 記錄呼叫）；未知 mode 丟 `ValueError`（recursion.py 的 `run_mode` 現況，直接釘住） | 測試 test_run_mode_dispatch |
| 6-10 | 攻擊 | `_roll` 的 `label` 為含反斜線的 `..\x`（僅 Windows）與 `../x`，且 `tree` 非 None | 斷言應有行為「`work_dir/harnesses/` 之外沒有任何新檔」。注意：label 是內部產生（`inv1`、`agg1`），**不是外部輸入，屬「加固期望」而非回歸**，卡片要標註；反斜線版 xfail strict（DEFECT）＋ skipif 非 win32；斜線版 `../x` 在所有作業系統都會落到 `work_dir/x`（`work_dir/harnesses/../x`），直接 xfail strict（DEFECT），不需 skipif | 測試 test_roll_label_cannot_escape_workdir（DEFECT，加固） |

### 任務 7：run_parallel 端到端（假 adapter、假 Proposer）
- 做什麼：新增 `tests/test_core_recursion_parallel.py`，用假 adapter、假 `Proposer`、`mock_substrate`，跑 `run_parallel` 的完整流程（INV＋DOM 候選、k 個獨立 composition、rollouts、ledger）。
- 大概改哪裡：win/tests/test_core_recursion_parallel.py（重用 `fixtures/fake_adapter.py`）
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 7-1 | 正常 | k=1，所有假 session 都回有效 tree 編輯 | `ModeResult.ok`；`finals==["agg1"]`；`ledger.assert_identity()` 通過（R=4、P=3） | 測試 test_parallel_k1_budget_identity |
| 7-2 | 正常 | k=2，同上 | `finals==["agg1","agg2"]`；R=8、P=6；ledger 內無重複 label；每個 final 都有 `rollouts[label]` | 測試 test_parallel_k2_budget_identity |
| 7-3 | 異常 | 假 prop 對 INV 的某個 session 丟 `ProposerError` | 該 stage `fell_back=True`、tree 用 base；整體仍有 finals、ledger 恆等式仍成立；`ModeResult.fell_back` 列出該 label | 測試 test_parallel_stage_error_falls_back |
| 7-4 | 異常 | 假 adapter 的 `execute` 對某 final 的 rollout 丟例外 | 該 rollout `ok=False` 被記錄；`run_parallel` 不丟例外；ledger 仍記滿 R | 測試 test_parallel_rollout_failure_recorded |
| 7-5 | 異常 | 假 prop 回的 tree 驗證失敗（保留名稱 script） | 該 stage 退回 base，`error` 有原因，不把壞 tree 寫進結果 | 測試 test_parallel_invalid_tree_rejected |
| 7-6 | 攻擊 | 假 prop 的 INV 編輯含 grader marker（分別放在檔名與檔案內文各一次）（檔名那一次的路徑必須落在可編輯面內，例如 `skills/deterministic_eval_summary/SKILL.md`，以假 surface 的 skill_dir 為準；放在根目錄會先被 `read_tree` 當成「off the editable surface」拒絕，走另一條錯誤路徑，不是在測 grader-marker 檢查） | (a) 一般測試：該 stage 本身退回 base、`fell_back=True`、不把含 marker 的 tree 當結果。(b) **現況（讀程式確認，須先實測）：該 stage 的 `error` 用 `{m!r}` 原文夾帶 marker，經 `decisions={label: stage.notes or stage.error}` 寫進後續 composition 的證據目錄，被 `assert_no_grader_verdicts` 擋下，後續 composition 全部變成 `could not build evidence`**。斷言應有行為「壞提案只讓自己退回，後續 composition 不受影響」，xfail strict（DEFECT） | 測試 test_parallel_grader_marker_stage_falls_back 與 test_parallel_grader_marker_does_not_poison_followups（DEFECT） |
| 7-7 | 正常 | 呼叫兩次，第二次沿用快取（假 prop 回 `Reply(cached=True, cost_usd=0)`） | 第二次 `Stage.cached=True`、`Stage.usd` 等於假 Reply 的 cost（本列用 0；程式不會自行歸零）；ledger 仍符合恆等式 | 測試 test_parallel_cached_sessions_counted |
| 7-8 | 邊界 | `propose_workers=1`、`rollout_workers=1` 與預設 4 | 兩者的 finals 與 ledger label 順序相同 | 測試 test_parallel_width_independent_result |
| 7-9 | 特徵 | k=0 | **現況（須先實測）：`ThreadPoolExecutor(max_workers=0)` 丟 `ValueError`**。釘住現況（`pytest.raises(ValueError)`），卡片標註為「無效輸入的現況行為」，不算缺陷 | 測試 test_parallel_k_zero_current_behavior |

### 任務 8：run_sequential 端到端（假 adapter、假 Proposer）
- 做什麼：新增 `tests/test_core_recursion_sequential.py`，跑 `run_sequential`（c1..ck 逐步累積，每步用上一步的 harness），驗證 ledger 恆等式與逐步行為。
- 大概改哪裡：win/tests/test_core_recursion_sequential.py
- 難度：D3
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 8-1 | 正常 | k=1 | `finals==["c1"]`；R=4、P=3；INV、DOM、composition 各一次 | 測試 test_sequential_k1_budget_identity |
| 8-2 | 正常 | k=3 | `finals==["c1","c2","c3"]`；R=12、P=9；ledger 無重複 label | 測試 test_sequential_k3_budget_identity |
| 8-3 | 正常 | k=2，記錄每個 session 收到的 context | c2 的 session 看見 c1 的結果（decisions 或 pool 內有 c1），c1 的 session 看不到 c2 | 測試 test_sequential_each_step_sees_previous |
| 8-4 | 異常 | 第 2 步的 session 丟 `ProposerError`；測試要先讓 c1 的 tree 與 base 不同 | 該 stage 的 tree 等於 **c1 的 tree 且不等於 base**（退回上一步，不是 base）；後續步驟照常；`fell_back` 列出；ledger 恆等式成立 | 測試 test_sequential_stage_error_falls_back_to_previous |
| 8-5 | 異常 | 某步 rollout 的 adapter.execute 丟例外 | 記錄在該 rollout（`ok=False`），不丟例外；後續步驟仍執行；rollout 失敗不會設 `execution_failed`，所以 `ModeResult.ok` 仍為 True | 測試 test_sequential_rollout_failure_recorded |
| 8-6 | 攻擊 | 假 prop 的編輯含 grader marker（檔名與內文各一次）、或保留名稱 script（檔名那一次的路徑必須落在可編輯面內，例如 `skills/deterministic_eval_summary/SKILL.md`，以假 surface 的 skill_dir 為準；放在根目錄會先被 `read_tree` 當成「off the editable surface」拒絕，走另一條錯誤路徑，不是在測 grader-marker 檢查） | (a) 一般測試：該 stage 退回、含 marker 的 tree 不成為結果。(b) 與 7-6(b) 相同機制，須先實測；若同樣讓後續步驟的證據建不起來，則為同一缺陷，寫 xfail strict（DEFECT），卡片與 7-6 併列 | 測試 test_sequential_bad_edit_stage_falls_back 與 test_sequential_grader_marker_does_not_poison_followups（DEFECT） |
| 8-7 | 邊界 | k=0，`base=[]` | 不丟例外，`finals==[]`，`ok is False` | 測試 test_sequential_k_zero_empty_base |
| 8-8 | 異常 | k=0，但 `base` 非空 | 因 `assert_identity` 要求 R=0、P=0，丟 `BudgetError`（先實測；釘住現況） | 測試 test_sequential_k_zero_nonempty_base_budget_error |

---

## 共同驗收（每個任務都跑）
- `cd win && python -m pytest tests -q`：沒有失敗；`passed + xfailed` 不得少於上一任務完成後的數字（起點 204；各任務至少新增：1→14、2→14、3→9、4→8、5→12、6→10、7→9、8→8，共 84，全部完成後 ≥ 288；參數化案例會讓實際數字更大）。
- `grep -rn "shell=True" win/tests` 無結果；測試內不出現對真 `claude`／`bun`／`opencode` 的呼叫（守門夾具 `test_guard_no_real_cli` 保持有效）。
- 提交只含 `win/tests/`；`git diff --stat -- win/harness2` 必須為空。
- lint：`ruff check win/tests` 若有工具；沒有則標「交老闆」（同前案）。
- 突變測試：不做（見範圍外）。
- 卡片格式：aw_report_card。

## 風險

| 風險 | 影響 | 緩解 |
| --- | --- | --- |
| 假 adapter 與真 adapter 差太多，測試只驗到假物件 | 測試價值低 | 假 adapter 以 `spec.py` 的 `BenchmarkAdapter` 介面為準；與上游 `harness2C++` 的呼叫點逐一對照，審查員看 |
| 發現真缺陷但不能修 | 缺陷留在 develop | xfail strict 會在缺陷被修好時變紅提醒；卡片列出，另開單 |
| 任務 4 的假 adapter 量大 | 超過一個工作階段 | library 與 context 已拆成任務 3、4；假 adapter 放 `fixtures/` 共用，任務 7 與 8 已拆開 |
| 測試對時序敏感（併發） | 偶發失敗 | 只斷言順序無關的結果或 ledger 順序（`_roll_many` 本就保證順序）；不用 sleep |

## 開發順序
任務 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8（任務 4 建 `fixtures/fake_adapter.py`，5、6、7、8 重用）。每個任務做完整合窗機器驗收；8 個全完成後派程式審查（審查員審測試是否真的驗到、有無只呼叫不斷言）。

## 審查
- 作者：待派（接案單預設 luna；D3 任務第 1 輪沒過依規則升 sol）
- 審計畫書：不同 AI，等級不低於作者
- 審計畫書只看：邊界是否完整、是否要拆單或縮小範圍。
- 審測試：全部任務完成後派，不是作者、等級不低於作者。

## 交件
- 結果用卡片格式（範本-老闆卡片報告.md）。

## 附錄：審查紀錄
- 第 1 輪（2026-12-03，獨立實例）：FAIL。必改 4 項：6-6／7-6 的預期與實際行為不符（壞提案的 error 夾帶 marker，污染後續階段的證據，會讓後續 composition 全部 `could not build evidence`）；3-14 的 marker 半邊預期有誤（內文含 marker 時檔案已被複製、dest 未清理）；7-7（k=0）缺 base 前提；4-8 的選擇文字預期含糊。建議：任務 3 拆成 library 與 context；任務 1、2 補列數理由；5-10 標「加固期望」；6-7、7-4、7-5 文字修正；3-6 分開參數化並加 skipif。
- 整合窗已實測確認：`is_complete`／`why_not` 遇 `[1]`、`"x"`、`123` 都丟 `AttributeError`；`render` 在 k=1 的 `agg`＋`foo` 丟 `KeyError: 'seq'`；`add` 的 task_id 含反斜線 `..\evil` 逃出 `harnesses/`、`../evil` 安全；選擇文字正則吃掉前後空白、小寫 `a` 與 `../x` 走 fallback。
- v0.2.0：全部已改，任務 1～8，審核標準共 84 列。
- 第 2 輪（2026-12-03，同一獨立實例）：PASS，無必改。建議 4 項已納入 v0.2.1：6-10 斜線版直接 xfail；7-6、8-6 檔名 marker 須在可編輯面內；6-9 直接寫 ValueError；5-4 finals 分支池內不放 base。

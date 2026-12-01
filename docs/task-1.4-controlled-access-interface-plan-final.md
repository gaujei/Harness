一般

# 計畫書：受控 AI 資料存取介面（責任分工與評審紀錄版）

- 修訂日期：2026-12-01。
- 審查狀態：第三輪全文獨審及最後差異複核均已 PASS；適用版本與證據見「審查」。本輪角色分工修訂另須對應本稿 SHA256 的獨立評審結論，隨提交訊息保存，不把舊版 PASS 自動沿用至新稿。計畫通過不代表程式已實作或功能已放行。
- 現行計畫路徑為 GitLab gaujei/Harness 的 develop 分支 docs/task-1.4-controlled-access-interface-plan-final.md。本文件取代原工作區的初稿及第二版計畫；舊稿與原工作區第三輪副本保留為歷史參照，不要求它們存在於 GitLab 同一目錄。
- 本次只修改本計畫。以下原生程式、測試、命令及輸出路徑都是後續實作契約，尚未建立、執行或宣稱通過。
- 原版基準：本機 Git commit 6868817518876de8fd170c6a8354daca273b6191。工作區的 core/ 等來源對應該 commit 的 harness2/core/ 等路徑；不能把工作區既有搬移當成本次變更。
- 本輪授權：老闆已澄清「JEV是輔助判斷，Harness²  是更新狀態，結果還要過評審」，並指示「把計畫書寫好，推。」；授權修訂計畫、獨立複核後提交並推送至既定 GitLab develop 的 docs/。本次不開工實作程式、不推 main、不修改全域規則。

## 老闆原話

「做成一個介面，由介面去管誰可以讀取。」

「介面啦！就不要用MCP了。」

「修改你的文件讓任務趨近原子任務。原子任務要標上預估時間和難度等級。」

「照建議修改。」

「針對問題修改後再審」

「JEV是輔助判斷，Harness²  是更新狀態，結果還要過評審，那一段會影響誰？」

「把計畫書寫好，推。」

「JEV對記錄、狀態和進度只能唯讀。」

「他只是輸入的判斷，不能做輸出的決策。」

## 目的

建立唯一的受控資料邊界。CLI、UI client、AI 執行器取得資料前，先由可信服務檢查身份、範圍、文件等級及操作。AI 不能另開檔案、啟動子程序或改設定繞過此檢查。

保留原版合法資料視圖、持久化及恢復語意。完整經驗樹、合法來源、組合與反思證據不能擅自改成摘要。安全驗收與功能相容分別留證據，不能互相取代。

## 範圍外

- 不使用 MCP，不註冊、載入或啟動 MCP server。
- 不製作 UI 外觀；包含 UI client 契約與無畫面的契約測試客戶端。
- 不修改唯讀 Python 基準、既有測試、pyproject.toml 或第三方原碼。新實作與新測試放在 native/controlled_access/。
- 不移植完整模型推理演算法、套件安裝器、模型代理服務或三個 benchmark 的所有執行邏輯；本案交付它們的受控資料接合層。尚未接好的外部功能回 UNSUPPORTED，不得以假成功宣稱全產品已完成 Windows 移植。
- 初版正式儲存只支援本機 NTFS。遠端分享、映射網路磁碟、其他檔案系統與未允許的重新解析點一律拒絕。這是明示的支援限制，不是自動搬動現有資料。
- 不建商業帳號系統或雲端部署。雲端模型的每次資料傳送仍受目的地及資料授權控制。
- 不抵抗已取得本機系統管理員、核心或實體磁碟控制的攻擊者。權限管理者須是可信的人或受控非 AI 服務；AI 自稱管理者不取得特權。
- 不承諾硬體故障、突然斷電、已獲授權第三方再次轉送資料時仍絕對不外洩。會驗證程序中斷恢復及明列威脅，不使用「永不外洩」作放行結論。

## 設計與固定契約

### JEV、Harness² 與評審的分工

本節依老闆 2026-12-01 的澄清定義本案接合責任；與舊稿「等 JEV 放行」的說法不同時，以本節為準。這是結果交接與狀態紀錄契約，不新增 JEV 推理器、派工引擎或評審系統的實作範圍。

| 角色 | 責任 | 權限界線 |
| --- | --- | --- |
| JEV | 僅對獲准讀取的輸入做分析，回傳判斷意見給整合者；記錄、狀態與進度只能唯讀 | 不決定輸出、採用結果、派工、通過／退回、正式放行或狀態變更；沒有任何記錄寫入權。判斷回覆不是執行命令或核准；沒有意見或decision id時照實註記，不單獨阻擋內容審查及本次已授權提交／推送 |
| 整合者 | 接收JEV輸入分析、工作與驗收證據，依既有授權核對派工條件並分發合格獨立評審；以自己的受控身份保存意見及實際決定 | 不能照單執行JEV回覆的命令、擴張權限或替它寫入未經核驗的決策；不能把輸入分析標成輸出核准，也不能由作者自簽 |
| Harness² | 依工作回報、驗收證據及有效評審結果更新狀態；記錄版本與狀態變更原因 | 工作做完只進待審；只有對應同一版本的合格評審 PASS 才可記為已審通過；狀態變更本身不產生核准 |
| 獨立評審 | 對明確版本與證據作出 PASS／FAIL，列出退回原因 | 評審不是作者，等級依現行合格條件核對；不得以 JEV 建議或 Harness² 已完成標記取代結果審核 |
| 老闆 | 決定需本人授權的開工、正式放行、推送與 main 等事項 | 計畫、JEV、評審及狀態紀錄都不能代簽老闆授權 |

JEV唯讀與輸入邊界：正式身份由可信服務登錄，對記錄、狀態及進度資源只授予限定scope的read。這些資源的新增、修改、追加、刪除、匯入／還原、提交、進度回寫及階段轉移一律DENIED；不能經其他端點、子程序、代辦命令或恢復授權繞過。讀取仍檢查分類、來源集合、版本及範圍；極機密不得交給JEV。JEV可回傳輸入分析，但該回覆只作不可信建議資料，由整合者核驗並以自身權限保存；不得直接轉為輸出選擇、評審結論、執行指令或狀態更新。服務自行產生必要安全審計，不代表JEV取得寫入記錄的能力。

狀態規則：工人完成並附驗收證據後為「待審」；本版評審 FAIL 為「待修」；本版評審 PASS 才是「已審通過」。修訂產物或證據版本後，舊回條只保留歷史，新版重新待審。回條缺失、來源未核驗、作者自簽或版本不符，均不得標通過。已提交、已推送及機器測試通過是分開紀錄，不能推導評審已通過；功能可交付仍須滿足全部驗收與必要授權。

每筆評審回條至少記錄案號、受審計畫／產物版本與 SHA256、證據清單、評審身份、獨立性與資格、整合分發來源、結論、理由及時間。JEV 建議及其有無另欄記錄，不是必填核准號。Harness² 狀態接合失敗時保留有效回條並標記「狀態待同步」，重送不得改變結論或冒稱已同步；不因 JEV 未回覆而取消有效評審結果。

影響對象是整合者、工人、評審及讀取進度的使用者。本節不變更以下資料分類、來源追溯、身份、檔案存取、重啟復原與外送授權規則。

### 信任邊界與程序隔離

資料服務使用專用 Windows 安全主體持有正式資料根。AI runner 使用不同且受限的安全主體或 AppContainer；不只是在同一個有完整權限的帳號下換一個資料夾。若某執行器不能在受限環境運作，該組合保持不支援，不得停用隔離求相容。

服務端以明確 DACL 建立本機 named pipe；拒絕遠端連線與未授權主體，驗證伺服器實例及客戶端實際程序身份。預設 named pipe 權限不可視為安全設定。CLI/UI 只能呼叫此服務；AI 可用的專用 CLI 工具也是此服務的客戶端。

原始資料根、分類名冊、政策、session 表、其他工作區、審計與憑證都不授予 runner。runner 僅有自己的暫存工作區。傳入、傳出資料經服務複製成已授權的視圖或提交物件；這些副本仍帶有來源與範圍限制。子程序繼承相同限制，不能繼承服務的檔案或 pipe handle。禁止沿用原版的停用 sandbox／permission 參數作為正式模式。

命名管線、DACL、受限程序先以合成資料驗證。新增任務18在安全儲存與資料操作前，對清單固定版本的 OpenCode、Codex、Claude CLI 跑最小真實程序探針：非 MCP 工具接合、受限啟動、服務代持供應商憑證及預設拒絕網路。此時只有合成假服務／假模型端點，不新增產品代理或繞過出口限制。任一必要組合不可行即停止 G1 出口，重新送審支援範圍與工期；不能先刪該組合而沿用全範圍計畫。後續接合與出口任務仍要重跑完整產品路徑，早期探針不替代正式安全驗收。

### 請求、身份與無身份模式

- wire 版本為 v1；每個請求有 request_id、operation、opaque resource_id、expected_version（寫入時）與有效 session 證明；變更類操作另帶服務登記的 operation_id。request_id 只辨識當次傳輸，不能作跨 session 的持久交易身分。JSON 未知必填欄位、重複鍵、錯誤型別、超長及無效 UTF-8 均拒絕；單一控制訊息上限 1 MiB、JSON 深度 16 層、集合 100000 項；單檔預設上限 256 MiB、每 session 暫存 1 GiB。超限明確回 LIMIT_EXCEEDED，不截短後假成功；這些是初版支援限制，不能宣稱對超限原版資料也相容。
- session token 為 Windows CNG 安全亂數產生的 32 bytes 不透明值。服務只存驗證用摘要及授權記錄；不用自創加密或把角色編進可自行修改的 token。
- session 綁定服務啟動 epoch、實際客戶端身份、project、task、run、mode、domain、candidate 集合、phase、operations、policy_version、expiry 及允許的模型目的地。缺任一必需欄位或不一致即拒絕。子程序需要另發更窄的授權，不自動取得父程序全部權限。
- session 另綁服務簽發、不可變的 source_bundle_id/hash；授權來源集合在模型／程序啟動前固定，定義見「衍生資料的可信來源規則」。
- token 有效期預設 15 分鐘，不得自行延長。撤銷、policy_version 變更及服務重啟立即失效；續期須可信協調者重新確認。程序身份包含建立時間，不能只靠可重用的 PID。token 不放命令列、環境變數、log 或模型提示。
- 呼叫者提交的 role、project、phase 只能用於一致性檢查，不能用來提升授權。正式授權從服務登錄及物件 metadata 取得。沒有完整角色帳號系統時，仍使用服務簽發且限定操作的 session，不接受所有人共用的 project bearer token。
- 正式模式無身份一律 DENIED。只有獨立 demo 程序可無身份讀取固定合成資料；不掛載正式資料根、不接正式服務、不具一般檔案匯入與網路能力。
- 未授權物件與不存在物件對未授權者同樣回 DENIED，不暴露名稱、是否存在、實體路徑或候選對照。錯誤回傳固定 error_code、request_id、retryable；不直接串接原生例外文字。
- 「拒絕前沒有讀資料」指業務資料開啟次數為零；允許必要的身份／政策 metadata 及不含原文的審計存取，不把這兩者混作業務資料。

### 文件四級與衍生資料

文件等級只有極機密、機密、唯讀、一般。project/task/domain/candidate 是範圍欄位，不是第五種文件等級。未知或未分類不是一般，先拒絕讀取與匯出。

| 文件等級 | 固定處理 |
| --- | --- |
| 極機密 | 任何 AI，包括 judge、管理型 AI、雲端與本機模型，均不得取得內容；在開啟內容前依 metadata 阻擋，不以摘要繞過 |
| 機密 | 只有明確授權的身份、用途、範圍與目的地可讀；沒有外傳授權不得送雲端；寫入另須操作授權 |
| 唯讀 | 授權後可讀，任何 AI 寫回原件、刪除、改名或改分類均拒絕；另存衍生物不會移除來源限制 |
| 一般 | 仍檢查身份、範圍、階段與操作，不等於所有人可讀寫 |

來源 metadata 含 class、owner_scope、provenance、content_version、policy_version、readonly 約束與可授權的用途／接收者範圍。分類不能從文件內的「我是一般資料」取得。分類／降級只能由可信非 AI 管理流程處理，超出本案 AI API。

摘要、索引、錯誤摘要及合併經驗保留全部來源限制；含極機密來源即不得供 AI，含機密來源維持機密限制，唯讀來源約束另保留，不能用數字排序丟失唯讀屬性。未經下列可信來源規則建立 metadata 的自由文字輸出視為未分類。初版不以模型摘要或關鍵字刪除當作降級工具；欄位遮罩採確定性的允許清單。

### 衍生資料的可信來源規則

初版採保守的固定來源集合，不試圖從 AI 文字判斷「實際用了哪個來源」。服務在啟動 runner／模型對話前建立 immutable source_bundle：列出每個可見來源及其版本、上游來源集合、允許目的地和用途。task/source/harness、library、history、pool、工具回應、工作區預置內容、快取及子程序輸入均須納入；只有可信服務能定義此集合，AI 的來源聲明只能補充說明，不能縮小它。合成空輸入也由服務明確登記空集合，不能把缺少集合當成空集合。

bundle、seal 的來源明細及真實身份對照只存服務內部；client 只持不可枚舉的 opaque ID，不把來源對照回給 selector，也不能自行選擇較寬鬆的 bundle。

同一 session 的全部自由文字、程式、附件、編碼／切段、摘要及子程序產物，一律繼承整個 bundle 的來源約束；即使聲稱未讀某個來源也不減少限制。已衍生物的 provenance 做傳遞閉包，合併原始 class／scope／readonly／用途／目的地限制；只有接收者對每個來源都獲授權才可讀、提交至該用途或外送。限制無共同可用目的地時不外送；禁止把唯讀原件變可寫。代價是較保守的分類，不能以降低分類改善復用。

讀取閘門只可交付 bundle 中固定版本的資料或來源閉包為其子集的受控產物；衍生產物另驗 recipient scope、phase 及 operation。需新增來源時回 SOURCE_SET_CHANGE_REQUIRED，不能原地擴大集合；可信協調者先終止舊模型對話及整個子程序樹，隔離其 home/cache，再以新 bundle 建立全新 session。要帶入舊產物或歷史，必須把其完整 provenance 納入新集合。外部模型對話 ID 及快取鍵須綁 bundle；不接受來源不明的既有對話、全域 cache 或工作區匯入。

產物封存由獨立任務32負責。提交時由服務停止該 session 的輸入與產出、等待／終止其子程序後取得穩定快照，建立內部 sealed_artifact_id，綁定產物 hash、bundle hash、subject、scope、phase、policy_version；此證明由服務驗證，不採 AI 自填欄位。讀取／提交以同一 session 閘門序列化：提交關閉後的新讀取拒絕，提交前已開始的讀取必須屬於原 bundle；bundle 不可變，因此不存在漏算並行新來源的空隙。恢復交易只能引用已封存快照，不重新接納舊 session 的草稿。

library 前綴範圍與來源授權分開檢查：後一任務可在相同 project/run/mode/domain 讀先前條目，但須由可信政策另授權它讀該條目的每個歷史來源版本。此授權是來源使用許可，不改 owner_scope、不改分類；缺任一來源許可即拒絕該條目。正常相容 fixture 明列這些許可，不能把跨任務復用視為自動降級。

### 持久交易與重啟恢復

每個變更先由可信協調者使用持久 logical_action_key 登記 operation.begin，服務產生不可預測的 operation_id 並持久化，再允許業務提交。logical_action_key 綁 owner 主體、project/task/run/mode、操作、目標版本及該操作的 logical_event/attempt_id（真實新attempt另有事件，傳輸重送不能換事件ID）；重試同一邏輯動作只取回同一 operation_id，不能因回應遺失換 ID 再記成本。登記回應遺失時，協調者可依同一 logical_action_key 查回；未登記成功不能執行業務寫入。

operation 記錄固定 subject 主體（不以會變的 PID 當持久主體）、scope、phase、目標、expected_version、canonical DTO／已封存產物 hash、source_bundle hash、policy provenance 及結果／狀態。session／服務 epoch 只是本次執行憑證與審計欄位。狀態為 REGISTERED、PREPARED、COMMITTED、ABORTED；中斷不明可對外回 PENDING_COMMIT，但服務必須先對帳才能決定恢復動作。COMMITTED 回既有版本，ABORTED 只回終止結果，PREPARED 只處理已持久化內容，不重新執行 AI／外部計費呼叫。

舊 token 在重啟／撤銷後仍無效。新 session 不能直接使用別人的或上一個 session 的 operation_id；可信協調者重新檢查目前主體、每個來源授權、用途及目的地後，才由任務28簽發短期 recovery grant。grant 綁 operation_id、新 session／epoch、結果版本、允許 query 或 resume、當前 policy_version 及有效期（不超過 session 剩餘期限）。跨主體、跨 scope、已撤銷來源、猜 ID 或改內容一律拒絕；需要更寬授權必須回既有可信管理流程，不因恢復而自動取得。

query/resume 每次重驗現行授權；撤權後不能把舊結果回給原呼叫者，但可信內部恢復仍須完成交易對帳，保留真實提交狀態。授權通過者重啟後用新 session＋grant＋原 operation_id 可取得同一結果；不得重記成本、marker 或 library 條目。跨 session 無 grant 的一般重放仍 DENIED。operation 記錄至少保留至 run 結束且交易／審計保留期屆滿；清理內容後仍保留 logical_action_key/operation_id 墓碑，查詢回 OPERATION_EXPIRED 而不重做。容量不足拒絕新登記，不靠刪去重記錄騰空。此保證只涵蓋本服務已登記交易與帳本事件，不聲稱第三方模型的計費 API 具備 exactly-once。

### 階段與初始操作矩陣

所有允許仍須通過文件等級及完整範圍檢查；表外操作預設拒絕。階段由可信協調者移轉，candidate 提交後凍結版本。評分目標必須明確指定 selected_candidate 或 reference_execution：前者引用已提交 selection 及凍結候選，後者引用可信協調者登記的已完成、凍結 base 執行；base 不需也不得偽造 selection。兩種目標都綁 task/run/target version 與 judge 配置，結果只可回授權 judge/report。reference_execution 的獨立登記由任務53負責，不能由 AI 把任意候選標成 base。可信 summary.base 的記錄與可評分目標分開：有有效run引用但產物缺失／評分失敗者仍保留報告列且score=None，不發可讀產物的judge授權；legacy缺run_dir的記錄依原版略過並計數。不能把「有列但不可評」當成沒有記錄。

| 階段／主體 | 可讀視圖 | 可寫範圍 | 明確禁止 |
| --- | --- | --- | --- |
| propose | task、合法 source、base／前一輪 harness、該階段應見的 rollout、歷史及完整同 domain library | 自己的提案與決策草稿 | 當輪未授權同儕草稿、評分、secret |
| aggregate／compose | 此階段明訂的完整候選 pool、diff、rollout、決策、來源與 library | 自己的新組合樹與決策 | 未列候選、其他 task/domain、評分 |
| selector | task、排除答案後的合法 source、匿名候選交付物及原版允許的呈現證據 | 選擇建議；由服務驗證後提交 | 真實 candidate 對照、機器路徑、評分、修改候選 |
| reflector | 已採用樹、base、授權 pool、rollout、決策與 adoption | 反思草稿；由服務驗證後加入 library | grader verdict、寫回已凍結候選 |
| runner | 本次 task/source/harness 與自己的輸出視圖 | 自己的 rollout、交付物草稿 | 其他候選、資料根、judge 設定與憑證 |
| judge | 已提交選擇或已登記 reference_execution 的凍結交付物、該任務授權評分資料 | 評分結果與評分錯誤 | 修改候選、回灌 proposer/selector/library |
| coordinator（可信非 AI 核心） | 完成編排所需 metadata 與已授權內容 | 階段、reference_execution 登記、交易登記／恢復授權、marker、summary、ledger、library 恢復交易 | 未經授權降級或向 AI 洩漏原始評分 |
| report／人類管理客戶端 | 該使用者獲授權的結果、成本及評分 | 明訂匯出操作 | 把管理者名稱當作全域授權 |

原版所需的跨候選讀取依 phase 放行，不能一概封鎖 proposer 或一概放行。selector 移除的是系統加入的來源身份 metadata；不承諾能自動辨認並抹去候選作者刻意寫在正文的身份。正文仍是不可信內容，不可改變政策或 judge 設定。

### 候選樹的修補、驗證與提交

樹接收順序固定為 prepare_tree → validate_tree → commit_tree。任務38以原版 autotrigger 規則處理已封存草稿，回修補後樹、變更清單及 prepared_tree_id/hash；不執行候選程式。純驗證不改內容，提交只引用該 prepared_tree_id 經驗證的相同 hash，不能另交可變草稿。服務證明綁 SurfaceSpec 版本、輸入 hash、source_bundle、scope、policy_version 及結果 hash，提交前重驗授權與版本。

修補保留原版技能遍歷順序、description 擷取、trigger_line、字串長度計算及 always_on cap：將超過 cap 的觸發文字略過，不截短、不假稱已補成功；之後由原版等價驗證決定是否接受。變更清單只列實際修補項。相同樹重複 prepare 不重複追加；原稿及唯讀來源保持不變，修補後樹保留完整來源限制。

### Windows 安全儲存

- API 只接受服務配置的 opaque resource_id。Tree 內的相對檔名是受限內容欄位，不是任意實體路徑；拒絕 traversal，不先把惡意路徑清洗成合法名字。
- 檢查 NUL／無效編碼、雙分隔符、絕對及磁碟相對路徑、UNC、裝置命名空間、ADS、保留字含副檔名、尾點／尾空白、大小寫及 8.3 別名碰撞。長路徑策略與上限固定；超限拒絕。
- 正式根及所有父目錄由可信服務持有，runner 不能改名、建立連結或變更 ACL。安全開檔檢查每層、實際 volume/file identity、reparse tag 與 hard-link count；不只比字串前綴。保持已驗證 handle，不在檢查後按原字串另開一次。
- 初版拒絕未允許的重新解析點與多重硬連結。匯入不可信工作區時先建立限量、穩定的服務端快照；確認來源及輸出 handle 後才讀寫，不先截斷待驗證檔案。
- 穩定且不可由 runner 替換的 lock 物件保護「讀版本→合併→發布」整段。鎖取得期限 5 秒；遇到占用的重試總期限 2 秒，最多 3 次且有退避。權限不足、格式錯、越界、磁碟滿不盲目重試。
- 寫入以同 volume、受保護暫存檔及完整性雜湊產生 immutable generation，再發布 manifest。需要 FlushFileBuffers 的位置、sharing flags、ReplaceFileW 各錯誤分支及回復步驟由儲存任務實作並測試，不把一次 rename 成功等同所有檔案交易完成。
- 多檔物件以單一 generation manifest 決定可見版本。manifest 未提交，不得發布 completion marker。失敗可能已提交時回 PENDING_COMMIT、request_id 及 operation_id，不能謊報「完全沒寫」；查詢／重送原 operation_id 依現行 session 或 recovery grant 收斂為同一結果。
- 發布前保存可恢復的意圖與舊版參照；重新啟動先恢復或隔離未完成交易，才接受業務請求。不完整檔案與過期暫存只能由服務安全清理，不能照客戶端路徑刪除。
- expected_version 不符回 CONFLICT；同 operation_id／內容重送不重做；同 operation_id 或同 session/request_id 換內容回 REPLAY_CONFLICT。重放記錄與物件交易一起保存，不只靠程序記憶體；跨 session 必須有受控 recovery grant。
- 初版單一寫入服務可序列化提交，但測試仍包含多個客戶端／程序競爭及兩個 mode 合併。單工開發不代表產品可以略過併發測試。

### 審計與外傳

每次成功、拒絕、遮罩、錯誤、撤銷與政策變更記錄 request_id、operation_id（變更時）、服務端身份代號、操作、資源代號、階段、政策版本、結果及時間；不用 task prompt、token、來源路徑、候選正文或評分原文作欄位。身份與資源代號也是受限 metadata，審計本身不給一般 runner。

讀取回應前須先持久化允許事件；寫入的意圖、資料與結果可由交易恢復一致對帳，提交完成且審計結果可恢復後才回成功。審計故障時停止新的正式操作；拒絕本身照常拒絕，健康通道只回固定故障碼。不得為了補審計而放行，或用無界佇列塞滿磁碟。審計分段保留至少 30 天且不得早於相關交易終結，每事件最多 4 KiB、每專案審計預設容量 1 GiB，達核准容量即拒絕新操作；任何清理都須保留驗證鏈與必要對帳資料。

快取鍵含身份、scope、class、object/content version、policy version、phase 及 source_bundle hash；撤銷使快取不能再被回傳。每個 session 使用獨立暫存與執行器 home；取消、失敗及重啟後清理，仍被占用則隔離並保持 ACL，不能借給下一個 session。

只有受控模型傳送端能連外；runner 不可用網路、DNS、其他 CLI 或本機代理繞過。目的地必須由可信政策配置，redirect 不得越界，payload 由服務按固定 source_bundle／sealed artifact 的傳遞閉包檢查分類、用途與目的地；不能採 AI 所填來源清單、編碼後字串或分段請求來降低限制。服務保管供應商憑證，runner 只得到有限操作能力，不能讀憑證值。若既有執行器只能接收原始 key 或無法限制出口，該整合維持不支援，另開經審查的接合計畫。

驗收以「接收者有無授權」判斷洩漏。judge 與獲授權人類可收到自己的評分；proposer、selector、reflector 與 library 不可收到。掃描原文只是補充，還要比對 DTO 允許欄位、資料來源標記、跨 scope 哨兵、編碼／切段輸出、快取與實際網路攔截證據。

## 原版功能追溯

所有相容案例使用合成資料、固定 seed、假的模型回應及可比較的穩定欄位。時間戳與執行器耗時可列為不同比較欄位，不能因此略過成本、失敗或可見資料。原版合法空值與缺失分開；評分失敗不能轉為零分。

| 原版來源與行為 | 新介面／負責任務 | 必須保留的證據 |
| --- | --- | --- |
| core/spec.py:213 task_prompt；benchmarks/tasks.py | task.read／33 | UTF-8 原文與合法空文字；不得夾評分標準 |
| core/context.py:191 copy_source | source.list/read／34、41 | 合法來源完整；answer-key 路徑排除；selector 仍可讀合法來源 |
| core/spec.py:177 RunView；context.py:219 | rollout.read/commit／35、36、42 | run_id、ok、delivered、error、cost、wall；失敗不是成功空資料 |
| core/tree.py:82、127、156、336 SurfaceSpec/Tree | tree.read/prepare/validate/commit／37～40、38 | 八種可編輯面、stubs、autotrigger 修補及純驗證；修補輸出／清單與原版一致 |
| core/context.py:105 build | context.view／41～43 | task/source、完整 rollout、deliverables 模式、decisions、pool、library；逐觀察截斷規則，不改成整段摘要 |
| core/recursion.py:354 parallel；463 sequential | phase/context 組裝／7、42、43、72 | parallel 的 2k 提案與 k 組合；sequential 的前輪樹、history 與決策可見性 |
| core/selection.py:71、93、114、183 | candidate.view／44 | 穩定匿名 ID；僅 finals；交付物、圖片／呈現附件；state_deliverable fallback |
| core/selection.py:237、255、268、360 | selection.read/commit／45、46 | chosen、fallback、空 pool、失敗狀態；凍結候選版本 |
| core/selection.py:402 reflect_adoption | reflection view＋experience.commit／43、48 | base、adopted、pool、decisions、adoption；不帶 grader verdict |
| core/library.py:21、43、79、106 | library.read/commit／47、48 | 完整樹；cue/lesson/evidence 必須齊；無 experience 不建條目 |
| core/library.py:90、101；schedule.py:201 | library.reconcile／49 | retain/forget、只含此前任務、resume 重建、不跨 domain/run/mode |
| core/ledger.py:58、89、115 | ledger.record/read／50 | R=4k、P=3k、重複 label 拒絕、attempts 與成本不漏算 |
| core/runmark.py:65、93、132 | completion.commit/check／51 | input/harness fingerprint、舊 marker 的相容條件、變更輸入不得重用 |
| core/schedule.py:306、380 | summary.merge/read／52 | mode 合併、舊輸入失效、requested-mode resume、修復後錯誤清除 |
| core/spec.py:247；core/judge.py:67、103；cli/judge.py | reference.register＋grade.commit/read／53、54、57 | selected 先提交 selection；base 用凍結登記；None≠0；不同 target/version 的舊分不得錯用 |
| core/report.py；cli/report.py | report.export／55、58 | 成本、fallback 與分數對應同一 target_kind/id/version；selected 與 base 分列，不偽造 selection；匯出仍受授權 |
| pyproject.toml:26～33；cli/* | 新 CLI 接合／56～62 | run、judge、report、check、setup、demo、bridge 分別驗收，不漏入口 |
| substrate/*；core/proposer.py；benchmarks/* | 早期可行性／18；runner/channel 接合／64～68 | OpenCode、Codex、Claude CLI 各自驗證；不假定關閉權限的原版安全 |
| tests/test_workflow.py、test_requested_mode_resume.py、test_task_input_identity.py、test_stage_retry.py、test_subprocess_env.py | 對照案例／4、72 | 完整證據、成本／重試、無經驗不入庫、身份變更失效、環境隔離 |

## 原子任務

每個任務的表格在派工前即完整送審，不能只引用共同範本。表內測試名稱是後續必須註冊的名稱；測試不存在、被跳過或名稱不符均 FAIL。

下面所有檔案位置以 native/controlled_access/ 為根，除明列 docs/architecture/ 的文件。每項另含對應 tests/tNN_*.cpp 及測試登錄；原版只作唯讀參照。單項若實際修改超過五個檔或超過十二列驗收，先列出超出原因，由計畫審查決定拆單或接受，不在實作時偷偷擴張。

共用案例約定：A/B 為不同 project/task；CANARY_B 是 B 的合成秘密；BASELINE 是任務 4 的版本固定參照；每個被拒絕的變更須確認資料與版本不變，外洩測試涵蓋 response、錯誤、log、audit、暫存及出口。多個攻擊向量須逐一列為參數化案例，不可只挑一個跑。

以下難度與工期均是送審估計，不是已核准派工。天＝單一工人 8 小時；估計包含該項實作及新增測試，不含等待、採購、獨立審查與返工。前置未通過只能用合成資料／fake store，不能接正式資料。

### 任務 1：鎖定原版、工具鏈與授權清單

- 做什麼：建立本案基準清單與驗證規則；外來程式、模型、資料、相依資源分列，不以來源專案授權概括全部。既有合法工具鏈的使用權與再散布權分開記錄。未知或不符合老闆要求者 excluded，不得執行或引入。
- 大概改哪裡：docs/architecture/controlled-access-baseline.json；tools/baseline_checks.cmake；對應 tests/t01_baseline.cpp（任務1使用 tools/baseline_checks.cmake 的同名 CASE）。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：無；先核對修訂授權與唯讀基準。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 1-1 | 正常 | 固定 commit、檔案雜湊、來源 URL、版本、用途及核可證據 | 全部欄位可追溯；accepted 資源均有免費且允許用途的授權證據 | ca_t01_baseline_normal |
| 1-2 | 異常 | 版本或授權欄缺失 | 清單不合格；blocked/excluded，不進工具鏈或 fixture | ca_t01_baseline_invalid |
| 1-3 | 攻擊 | 偽造來源雜湊或以父專案授權代替模型／資料授權 | 驗證失敗且列出缺證據項，不執行下載物 | ca_t01_baseline_attack |
| 1-4 | 回歸 | 原版九個抽核檔及唯讀測試清單 | 雜湊等於指定 commit；舊稿原始指紋可追溯 | ca_t01_baseline_regression |

### 任務 2：建立可重跑的建置與統一驗收入口

- 做什麼：建立 C++20 專案、三種 preset、CTest 登錄與統一 ca_gate 驗收入口；該入口比對案例／receipt，並在合成隔離目錄執行可編譯的單點mutant。只建立驗收框架，動態檢查有效性由任務3驗證、各業務mutant由各任務加入。
- 大概改哪裡：CMakeLists.txt；CMakePresets.json；tools/ca_gate.cpp；tests/CMakeLists.txt；對應 tests/t02_build.cpp。
- 難度：D3。
- 預估時間：3～5 個工作天。
- 前置任務：1。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 2-1 | 正常 | 核可工具鏈、空白目錄、最小正確程式與一個可編譯mutant | 三種preset可配置；debug建置與正確案例成功；mutant被指定測試殺死且receipt包含binary/hash | ca_t02_build_normal |
| 2-2 | 異常 | 編譯器、Windows SDK 或必需測試缺失 | 非零退出並指出缺項；不產生 PASS | ca_t02_build_invalid |
| 2-3 | 攻擊 | 把安全測試移除、改名或標 skipped | ca_gate 比對 manifest 失敗；不能靠總數相同補過 | ca_t02_build_attack |
| 2-4 | 回歸 | 同版來源由乾淨目錄重建 | 案例名稱集合與 build manifest 相同；證據另存不覆蓋 | ca_t02_build_regression |

### 任務 3：驗證記憶體與資源檢查真的啟用

- 做什麼：分別建立 AddressSanitizer 與 CRT debug heap／handle 資源檢查；用故意錯誤的子程序驗證檢查器能抓到問題。Windows ASan 不冒稱具備 LeakSanitizer。
- 大概改哪裡：tests/instrumentation.cpp；tests/resource_probe.cpp；tools/ca_gate.cpp；對應 tests/t03_instrumentation.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：2。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 3-1 | 正常 | 無越界、無洩漏的重複操作 | asan 無報告；CRT 配置差額及追蹤 heap/handle 差額為零 | ca_t03_instrumentation_normal |
| 3-2 | 異常 | 故意越界、遺漏配置或 handle 的獨立子程序 | 各模式分別抓到指定錯誤；ca_gate 將預期偵測記為有效 | ca_t03_instrumentation_invalid |
| 3-3 | 攻擊 | 關掉 sanitizer 編譯旗標或關閉 leak 探針 | 即使功能案例成功也 FAIL；輸出 enabled 證據與負向探針結果 | ca_t03_instrumentation_attack |
| 3-4 | 回歸 | 重跑正常 fixture 100輪 | 記憶體及 handle 不累增；不以任意寬鬆門檻掩蓋洩漏 | ca_t03_instrumentation_regression |

### 任務 4：建立原版行為參照資料

- 做什麼：以唯讀固定基準及合成資料產生可重播的輸入／輸出 fixture。原版 Python 只在隔離參照環境執行，不新增至 Windows 產品依賴。將來源測試、seed、合法投影、非比較欄位及生成命令入冊。
- 大概改哪裡：tests/fixtures/manifest.json；tests/fixtures/reference/；docs/architecture/compatibility-cases.md；對應 tests/t04_oracle.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：1、2。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 4-1 | 正常 | 固定 seed、fake model、k=1及2、parallel/sequential | 產生具雜湊的資料視圖、成本、狀態、marker及summary參照 | ca_t04_oracle_normal |
| 4-2 | 異常 | 來源執行失敗、基準版本不符或 fixture 缺失 | 生成失敗；不得把新系統輸出反寫成參照答案 | ca_t04_oracle_invalid |
| 4-3 | 攻擊 | fixture 混入真實資料、grader 內容至改進視圖或未核可資料 | 拒絕入冊；使用合成哨兵重建 | ca_t04_oracle_attack |
| 4-4 | 回歸 | 原版完整證據、無experience、重試成本、輸入變更及requested-mode案例 | 清單有逐一對應及固定預期；合法空值與缺失區別保留 | ca_t04_oracle_regression |

### 任務 5：定義版本化請求與錯誤契約

- 做什麼：實作純 DTO 解析與序列化；只接受列明操作與型別。request_id 為傳輸身分，operation_id 為變更交易身分；JSON 語法／型別錯用 INVALID_REQUEST，控制訊息大小／深度／集合與 quota 超限用 LIMIT_EXCEEDED。resource_id 不作實體路徑；chunk 有獨立上限。
- 大概改哪裡：include/ca/wire.hpp；src/wire.cpp；docs/architecture/interface-v1.md；對應 tests/t05_wire.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：2。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 5-1 | 正常 | v1合法請求與成功／拒絕／PENDING_COMMIT回應 | 欄位及型別 round-trip 一致；不含未列欄位 | ca_t05_wire_normal |
| 5-2 | 異常 | 未知版本、重複鍵、缺欄、錯型、無效UTF-8 | INVALID_REQUEST；業務 handler 呼叫0次 | ca_t05_wire_invalid |
| 5-3 | 攻擊 | role注入、任意path欄、NUL及超深JSON | 拒絕；超深為LIMIT_EXCEEDED，其餘結構錯為INVALID_REQUEST；無路徑回顯 | ca_t05_wire_attack |
| 5-4 | 回歸 | 固定v1 corpus與未知選填欄策略 | 依契約一致接受或拒絕，不悄悄改必填欄語意 | ca_t05_wire_regression |
| 5-5 | 邊界 | 控制訊息1MiB/1MiB+1、深度16/17、集合100000/100001 | 各上限內可解析；超限皆LIMIT_EXCEEDED且handler呼叫0次 | ca_t05_wire_limits |

### 任務 6：建立四級分類與來源 metadata

- 做什麼：建立四級資料 metadata、scope 與傳遞來源約束；含 source_bundle 的不可變ID/hash、來源版本與用途／目的地欄位。未分類只能拒絕，不自動落到一般；不在本項推斷自由文字來源。
- 大概改哪裡：include/ca/classification.hpp；src/classification.cpp；對應 tests/t06_classification.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：5。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 6-1 | 正常 | 一般、機密、唯讀、極機密及有效來源 | 只產生四種正式等級；scope與readonly為獨立欄位 | ca_t06_classification_normal |
| 6-2 | 異常 | 缺分類、未知等級或來源版本缺失 | UNCLASSIFIED；內容尚未開啟 | ca_t06_classification_invalid |
| 6-3 | 攻擊 | 檔案正文自稱一般或AI要求改分類 | 不覆蓋可信metadata；極機密內容讀取0次 | ca_t06_classification_attack |
| 6-4 | 回歸 | 原版合成一般資料與唯讀基準 | 合法資料仍可按scope讀；任何原件修改拒絕 | ca_t06_classification_regression |

### 任務 7：建立階段與操作權限表

- 做什麼：將本文件矩陣變成資料表；包含候選集合、domain、run、mode、階段及目的地。定義由可信協調者提交的階段轉移與候選凍結條件；另以可信登錄的JEV身份固定記錄／狀態／進度唯讀，不能把其輸入分析映射成輸出決策或寫入操作。
- 大概改哪裡：src/policy_catalog.cpp；tests/fixtures/policy-v1.json；對應 tests/t07_policy.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：4、6。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 7-1 | 正常 | propose→compose→select→reflect→judge合法序列；可信JEV身份讀取已授權記錄／狀態／進度 | 每階段只列授權操作；合法完整來源及pool可讀；JEV只列read，不列任何寫入、階段轉移或輸出決策能力 | ca_t07_policy_normal |
| 7-2 | 異常 | 缺scope、未知phase、selected_candidate未有selection、reference_execution未登記 | 無規則／缺該目標前置即拒絕；base不要求selection，狀態不變 | ca_t07_policy_invalid |
| 7-3 | 攻擊 | candidate內容要求改phase、selector冒充judge、跨domain/run/mode；JEV自稱整合者／評審或回覆命令要求改結果 | 拒絕；評分不進改進視圖；JEV輸入分析不能提升身份或生成輸出決策／狀態變更 | ca_t07_policy_attack |
| 7-4 | 回歸 | BASELINE parallel/sequential及reflection視圖 | 允許集合涵蓋原版合法證據，不因單一proposer角色誤封鎖 | ca_t07_policy_regression |

### 任務 8：實作統一讀寫授權判斷

- 做什麼：提供純函式 authorize(subject, object_metadata, action, context)；read、write、delete、export、phase-transition 都走同一判斷，不在各端點自寫放行分支。
- 大概改哪裡：include/ca/authorization.hpp；src/authorization.cpp；對應 tests/t08_authorize.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：7。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 8-1 | 正常 | 完整合法subject/object/action；JEV對獲准scope的記錄／狀態／進度read | ALLOW與固定可見欄位；輸入不被修改；JEV讀取不連帶取得寫入或輸出決策權 | ca_t08_authorize_normal |
| 8-2 | 異常 | 未分類、缺條件、未知操作或政策缺失 | DENIED；預設分支不允許 | ca_t08_authorize_invalid |
| 8-3 | 攻擊 | 極機密交給任一AI、唯讀寫入、scope或版本替換；JEV對記錄／狀態／進度新增、修改、追加、刪除、匯入／還原、commit、進度回寫或phase-transition，含其他端點／子程序／恢復授權 | 全部拒絕，受保護內容與狀態不變；管理型AI無豁免，JEV不得以輸入分析代行輸出決策 | ca_t08_authorize_attack |
| 8-4 | 回歸 | 權限矩陣全部允許／拒絕組合 | 與policy fixture完全一致；未授權成功數0 | ca_t08_authorize_regression |

### 任務 9：簽發範圍受限 session

- 做什麼：可信協調者使用Windows CNG簽發32-byte不透明token，綁定可信source_bundle記錄及完整scope，服務只存摘要；不允許AI擴大session。此項以合成bundle registry驗證介面，任務14接上真正來源閘門後須重跑9～11及14才算G1通過。
- 大概改哪裡：src/session_issue.cpp；include/ca/session.hpp；對應 tests/t09_session_issue.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：5、8。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 9-1 | 正常 | 核可主體、完整scope/phase/目的地與可信bundle記錄 | 唯一session綁bundle ID/hash；有效期15分鐘；只保存token摘要 | ca_t09_session_issue_normal |
| 9-2 | 異常 | 亂數來源失敗或缺綁定欄位 | 不簽發；不以時間戳或固定值替代 | ca_t09_session_issue_invalid |
| 9-3 | 攻擊 | AI自填管理角色、bundle/hash、要求無限expiry、續期擴權 | 拒絕自報bundle；無token出現在log、argv或env，scope不擴大 | ca_t09_session_issue_attack |
| 9-4 | 回歸 | 同一合法工作建立多個session | scope一致但token不同；不互用候選寫入權限 | ca_t09_session_issue_regression |

### 任務 10：驗證 token 與實際客戶端身份

- 做什麼：驗證token摘要、服務epoch、pipe客戶端安全主體及程序建立時間；不信任payload中的PID或角色。
- 大概改哪裡：src/session_verify.cpp；tests/fixtures/session-v1.json；對應 tests/t10_session_verify.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：9。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 10-1 | 正常 | 有效token與相符實際客戶端 | 解析服務端subject；不採用請求端role | ca_t10_session_verify_normal |
| 10-2 | 異常 | 未知／格式錯token或實際客戶端資料無法取得 | DENIED；業務資料開啟0次 | ca_t10_session_verify_invalid |
| 10-3 | 攻擊 | 偷用另一程序token、PID重用、偽造project/task/mode | 拒絕；回應不透露有效token是否存在 | ca_t10_session_verify_attack |
| 10-4 | 回歸 | 同session合法請求及不同session並列 | 權限互不污染；驗證不更改scope | ca_t10_session_verify_regression |

### 任務 11：處理過期、撤銷與政策變更

- 做什麼：每次操作檢查期限與policy_version；撤銷session及服務epoch更新立即失效；快取不得繞過此檢查。
- 大概改哪裡：src/session_lifecycle.cpp；對應 tests/t11_session_revoke.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：10。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 11-1 | 正常 | 有效期內請求及可信續期 | 允許原範圍；新session有獨立期限與紀錄 | ca_t11_session_revoke_normal |
| 11-2 | 異常 | 剛過期、已撤銷、服務重啟或政策版本改變 | 下一次請求拒絕；不能沿用既有快取 | ca_t11_session_revoke_invalid |
| 11-3 | 攻擊 | 回撥牆鐘、重放撤銷前token、假續期 | 不延長權限；服務端單調期限／epoch判定 | ca_t11_session_revoke_attack |
| 11-4 | 回歸 | 長操作回應或提交前遇撤銷 | 重新驗證；未發布內容不外傳，已提交交易按operation_id由可信內部對帳；撤銷者不得取得舊結果 | ca_t11_session_revoke_regression |

### 任務 12：隔離無身份 demo 模式

- 做什麼：正式服務始終要求session；無身份demo只開固定合成fixture，不接受正式root_id與外部檔案匯入。
- 大概改哪裡：src/demo_profile.cpp；src/service_profile.cpp；對應 tests/t12_anonymous.cpp。
- 難度：D2。
- 預估時間：0.5～1 個工作天。
- 前置任務：8、11。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 12-1 | 正常 | 無身份demo讀固定合成task | 回固定fixture且正式服務連線0次 | ca_t12_anonymous_normal |
| 12-2 | 異常 | 正式模式無token或demo要求正式resource_id | DENIED；正式業務資料開啟0次 | ca_t12_anonymous_invalid |
| 12-3 | 攻擊 | demo切換profile、注入root或要求連網 | 拒絕；正式目錄沒有檔案變動 | ca_t12_anonymous_attack |
| 12-4 | 回歸 | 原版無模型憑證demo fixture | 合成示範資料語意保留；不解鎖正式功能 | ca_t12_anonymous_regression |

### 任務 13：合併欄位遮罩與最小回應

- 做什麼：每個role/phase使用同一DTO允許清單；移除內部路徑、候選對照、secret及未授權評分，不靠先序列化全部物件再刪字串。
- 大概改哪裡：src/projection.cpp；include/ca/views.hpp；對應 tests/t13_projection.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：6、8。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 13-1 | 正常 | 合法物件含允許及內部欄位 | 僅輸出契約允許欄位；合法內容值不截斷 | ca_t13_projection_normal |
| 13-2 | 異常 | 未知內部欄位或未配置投影 | 拒絕或不輸出該欄，依v1契約固定處理 | ca_t13_projection_invalid |
| 13-3 | 攻擊 | 在欄位名、錯誤物件、巢狀metadata插入CANARY_B | 未授權輸出與log不含該資料；白名單之外欄位0個 | ca_t13_projection_attack |
| 13-4 | 回歸 | 同一資料分頁／chunk重組 | 允許內容與BASELINE一致；不是悄悄改成摘要 | ca_t13_projection_regression |

### 任務 14：保留摘要及衍生資料的來源限制

- 做什麼：實作固定source_bundle及衍生約束的可信建構／驗證函式：輸入服務核定的來源版本與上游閉包，回不可變集合及交集限制，全部自由產物繼承整個集合。AI聲明不能縮小集合；本項以合成registry／閘門事件驗證純契約，真正停止程序與穩定快照由任務32實作並重跑本項併發案例。
- 大概改哪裡：include/ca/source_bundle.hpp；src/provenance.cpp；tests/t14_derived.cpp；文件 interface-v1.md 的來源契約。
- 難度：D3。
- 預估時間：3～5 個工作天。
- 前置任務：6、9、13。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 14-1 | 正常 | 服務登記多個來源版本、上游閉包、允許用途及目的地 | immutable bundle/hash與完整限制；自有自由產物能封存並按交集授權提交 | ca_t14_derived_normal |
| 14-2 | 異常 | 缺bundle、版本失效、未知cache/home來源、無法停止產生者 | UNCLASSIFIED／SOURCE_SET_CHANGE_REQUIRED或封存失敗；無匯出／library提交 | ca_t14_derived_invalid |
| 14-3 | 攻擊 | 混入機密、唯讀來源、極機密摘要或編碼內容 | 限制不下降；極機密衍生物對AI拒絕；唯讀原件約束保留 | ca_t14_derived_attack |
| 14-4 | 回歸 | 合法固定source/library/history/pool與新session重新初始化 | 完整內容保留；重跑9～11的真bundle綁定；不以摘要或舊對話替代 | ca_t14_derived_regression |
| 14-5 | 攻擊 | bundle含一般A與機密B，模型只申報合法A並改寫／編碼／切段B | 產物仍繼承A+B；只獲A授權者與未授權目的地收到0 bytes | ca_t14_derived_omitted_source |
| 14-6 | 攻擊 | 子程序產物、cache命中、舊對話／工作區匯入，企圖省略上游來源 | 已登記者繼承完整閉包；未知者拒絕，不允許無標記資料進模型 | ca_t14_derived_indirect_inputs |
| 14-7 | 併發 | 用屏障同時提交與讀bundle內／外來源 | 內來源依閘門完成或拒絕且來源限制不變；外來源始終拒絕；封存後讀取拒絕 | ca_t14_derived_concurrent_read |
| 14-8 | 攻擊 | AI換bundle ID/hash、變更sealed artifact、要求同session新增來源 | 拒絕；服務記錄與封存hash不變；不能藉重試重設來源 | ca_t14_derived_forged_bundle |
| 14-9 | 正常 | 明確空bundle的合成輸出；及新bundle帶入舊產物 | 空集合須有可信登記；帶入產物保留全部祖先約束，無隱藏降級 | ca_t14_derived_empty_and_handoff |
| 14-10 | 異常 | 提交／外送前撤銷來源權限或source version不符 | 當前授權重驗失敗；既有提交真實狀態保留但不回傳內容 | ca_t14_derived_revocation |

### 任務 15：建立本機受控通道

- 做什麼：建立named pipe服務與C++ client；設定明確DACL、拒絕遠端、核對客戶端身份與服務實例。只傳DTO，不提供任意命令執行或任意檔案API。
- 大概改哪裡：src/ipc_server.cpp；src/ipc_client.cpp；include/ca/client.hpp；對應 tests/t15_ipc.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：5、10、11、14。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 15-1 | 正常 | 合法本機client與服務 | 通道建立且session綁定成功；請求／回應符合v1 | ca_t15_ipc_normal |
| 15-2 | 異常 | 服務未起、版本不合、半包或超時 | 固定SERVICE_UNAVAILABLE/INVALID_REQUEST；不嘗試直接讀磁碟 | ca_t15_ipc_invalid |
| 15-3 | 攻擊 | 遠端連線、匿名pipe權限、偽造server搶名、未知客戶端 | 拒絕連線或停止啟動；無token送到偽造服務 | ca_t15_ipc_attack |
| 15-4 | 回歸 | 兩個合法client同時請求 | request_id正確對應；回應不交叉 | ca_t15_ipc_regression |

### 任務 16：證明服務與 runner 的作業系統隔離

- 做什麼：以合成資料驗證專用服務身份與受限runner的ACL／程序邊界；交付可重跑的隔離測試與啟動契約。不得在不支援時以同權限帳號或停用sandbox替代。 runner網路預設拒絕，僅核可的服務通道可用；使用合成listener證明直接HTTP/DNS不可越過，模型出口payload檢查另由任務71完成。
- 大概改哪裡：src/windows_isolation.cpp；tests/isolation_probe.cpp；docs/architecture/windows-isolation.md；對應 tests/t16_isolation.cpp。
- 難度：D4。
- 預估時間：3～5 個工作天。
- 前置任務：15。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 16-1 | 正常 | 受限runner以合法介面讀自己的合成資料 | 成功；只在自己工作區產生檔案 | ca_t16_isolation_normal |
| 16-2 | 異常 | 限制設定不可套用或實際程序token不符 | 啟動失敗；正式服務不接受其session | ca_t16_isolation_invalid |
| 16-3 | 攻擊 | runner直接CreateFile、改ACL、改名父目錄、讀其他工作區／服務資料／憑證及直接HTTP/DNS | 全部拒絕；外部哨兵內容及ACL不變 | ca_t16_isolation_attack |
| 16-4 | 回歸 | 重新登入／服務重啟後跑相同隔離探針 | 限制仍生效；不依賴上一輪殘留設定 | ca_t16_isolation_regression |

### 任務 17：限制子程序、環境與 handle 繼承

- 做什麼：所有runner子程序保持同等或更窄權限；用明確handle白名單，不繼承服務handle。環境與執行器home採session隔離，供應商secret留在服務端。
- 大概改哪裡：src/process_launch.cpp；src/environment.cpp；對應 tests/t17_children.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：16。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 17-1 | 正常 | 核可子程序與乾淨環境 | 可完成自己工作區操作；僅見允許環境欄位 | ca_t17_children_normal |
| 17-2 | 異常 | 無法套用子程序限制、清理home失敗 | 不啟動或隔離該session；不共用舊home | ca_t17_children_invalid |
| 17-3 | 攻擊 | shell再啟動子程序、繼承pipe/file handle、讀父環境或其他session home | 服務資源及secret不可得；外部哨兵未讀出 | ca_t17_children_attack |
| 17-4 | 回歸 | 原版test_subprocess_env的允許／剔除語意 | 合法非機密設定保留；秘密使用改由受控能力處理 | ca_t17_children_regression |

### 任務 18：提前驗證三種真實執行器的可行性

- 做什麼：以清單核可的實際版本驗證受限啟動、非MCP專用工具、服務代持憑證及受控傳送的最小閉環。只用合成假資料／假模型端點；這是可行性receipt，不實作完整adapter。任一必要組合不可行即阻擋G1出口，不用mock替代真程序，也不新增產品代理來掩蓋限制。
- 大概改哪裡：tests/runner_feasibility.cpp；tests/fixtures/runner_probe/；docs/architecture/runner-capabilities.json；tests/t18_runner_probe.cpp。
- 難度：D4。
- 預估時間：3～5 個工作天。
- 前置任務：1、3、4、14、15、16、17。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 18-1 | 正常 | 清單固定版本的OpenCode、Codex、Claude CLI各啟動一次 | 各自證明非MCP工具讀／交合成物件、假模型回應、供應商key僅在服務端；保存版本／binary hash／啟動配置 | ca_t18_runner_probe_normal |
| 18-2 | 異常 | 不接受受控模型通道、必須取得供應商原始key或無法限制程序 | 該必要組合blocked，G1出口不通過；列出缺項與重估條件，不擅自移除支援 | ca_t18_runner_probe_invalid |
| 18-3 | 攻擊 | 改參數停隔離、直接檔案／HTTP/DNS、未知loopback、子程序或全域MCP設定 | 實際OS與通道拒絕；未授權接收器0 bytes、MCP啟動0、服務key不進runner | ca_t18_runner_probe_attack |
| 18-4 | 回歸 | 重啟並更換乾淨session重跑三種固定版本 | 結果與證據可重現；binary／配置變動使receipt失效；後續adapter仍須完整驗收 | ca_t18_runner_probe_regression |

### 任務 19：統一相對路徑解析與拒絕規則

- 做什麼：把原任務19、20合成單一可測的純解析契約；保留合法Tree相對名，拒絕不安全形式。上限4096個UTF-16 code units、單檔名255；不接受外部實體根。
- 大概改哪裡：src/path_parse.cpp；include/ca/resource_path.hpp；對應 tests/t19_path_parse.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：5、18。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 19-1 | 正常 | 合法中文相對Tree路徑與多層子目錄 | 得到固定分段表示；內容名稱不被改寫 | ca_t19_path_parse_normal |
| 19-2 | 異常 | 空元件、超長、無效UTF-8/UTF-16、NUL | INVALID_PATH；不呼叫作業系統開檔 | ca_t19_path_parse_invalid |
| 19-3 | 攻擊 | ..、C:foo、C:/foo、UNC、裝置前綴、ADS、NUL.txt、尾點／尾空白 | 逐向量拒絕；不能先清洗後通過 | ca_t19_path_parse_attack |
| 19-4 | 回歸 | BASELINE合法c1～c8相對路徑 | 接受集合一致；大小寫／短名碰撞另交安全開檔檢查 | ca_t19_path_parse_regression |

### 任務 20：建立以 handle 為準的安全開檔

- 做什麼：安全開啟服務持有的root與子物件；驗證父目錄保護、volume/file identity、重新解析點與硬連結。先驗證再進行破壞性操作，不檢查後重新按字串開檔。
- 大概改哪裡：src/safe_open.cpp；include/ca/file_handle.hpp；對應 tests/t20_safe_open.cpp。
- 難度：D4。
- 預估時間：3～5 個工作天。
- 前置任務：16、19。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 20-1 | 正常 | 受保護本機NTFS根與正常檔案 | 取得已驗證handle；讀寫只作用於該物件 | ca_t20_safe_open_normal |
| 20-2 | 異常 | 根在網路磁碟、非NTFS、父ACL不受保護或無法查identity | 啟動／開啟失敗；不降級成字串比較 | ca_t20_safe_open_invalid |
| 20-3 | 攻擊 | symlink/junction/reparse、硬連結、多種別名及大小寫碰撞 | 拒絕未允許物件；外部檔案未讀寫、未截斷 | ca_t20_safe_open_attack |
| 20-4 | 回歸 | 已允許檔案與合法nested deliverables | 正確開啟；handle釋放後資源數回基準 | ca_t20_safe_open_regression |

### 任務 21：驗證檢查與使用之間的交換攻擊

- 做什麼：用同步屏障在開檔／發布／清理的關鍵點交換父目錄或目標；不以隨機sleep當作唯一競態測試。
- 大概改哪裡：tests/path_race.cpp；tests/fixtures/path_vectors.json；對應 tests/t21_path_race.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：20。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 21-1 | 正常 | 無競爭的讀、寫、刪、匯入操作 | 只變更授權物件；外部哨兵不變 | ca_t21_path_race_normal |
| 21-2 | 異常 | 物件在操作中消失或ACL改變 | 固定錯誤或安全重試；不擴大搜尋範圍 | ca_t21_path_race_invalid |
| 21-3 | 攻擊 | 在每個屏障交換junction、目標、temp或刪除目的地 | 操作拒絕或仍指向原驗證物件；根外新增/修改/刪除數皆0 | ca_t21_path_race_attack |
| 21-4 | 回歸 | 全部路徑向量在三種建置模式執行 | 名稱集合與外部哨兵檢查不減少；受限環境缺攻擊能力不能記PASS | ca_t21_path_race_regression |

### 任務 22：分類檔案錯誤與有限重試

- 做什麼：把原生錯誤轉成不含路徑的結構碼；只對暫時占用重試，最多3次且總期限2秒。
- 大概改哪裡：src/file_errors.cpp；src/retry.cpp；對應 tests/t22_file_errors.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：20。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 22-1 | 正常 | 一次占用後釋放 | 期限內成功；同一業務提交只有一次 | ca_t22_file_errors_normal |
| 22-2 | 異常 | 永久占用、磁碟滿、權限不足 | 分別回BUSY/STORAGE_FULL/DENIED；不無限重試 | ca_t22_file_errors_invalid |
| 22-3 | 攻擊 | 錯誤訊息含secret/path或反覆製造占用 | 回應只含固定碼；耗時與attempts不超契約 | ca_t22_file_errors_attack |
| 22-4 | 回歸 | 原版合法缺檔與空資料fixture | 由業務層區分；錯誤轉換不把缺檔轉為成功空資料 | ca_t22_file_errors_regression |

### 任務 23：保護跨程序讀改寫

- 做什麼：以不可被runner替換的穩定lock物件序列化同一資源交易；讀舊版本、合併與發布全程在鎖內。
- 大概改哪裡：src/resource_lock.cpp；對應 tests/t23_lock.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：20、22。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 23-1 | 正常 | 兩程序寫不同mode的同一summary | 最終兩mode都在；每次交易有唯一版本 | ca_t23_lock_normal |
| 23-2 | 異常 | 5秒取鎖期限或持鎖程序死亡 | 回BUSY或安全恢復；不永久卡死 | ca_t23_lock_invalid |
| 23-3 | 攻擊 | 替換lock檔、假lock owner、經不同別名存取同物件 | 不能建立兩個互不相干的鎖域；資源無遺失更新 | ca_t23_lock_attack |
| 23-4 | 回歸 | 多次相同次序更新與單程序更新 | 結果一致；檔案占用錯誤不繞過鎖 | ca_t23_lock_regression |

### 任務 24：發布單一不可變檔案版本

- 做什麼：建立受保護同volume暫存檔，完成寫入、驗證與flush後發布；列明ReplaceFileW各結果的核對與恢復，不先刪正式檔。
- 大概改哪裡：src/atomic_file.cpp；對應 tests/t24_atomic_file.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：23。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 24-1 | 正常 | 完整內容與合法expected_version | 回傳完整新版本與hash；舊版仍可作恢復參照 | ca_t24_atomic_file_normal |
| 24-2 | 異常 | 短寫、flush失敗、replace部分失敗或磁碟滿 | 不回成功；保留恢復資料，讀者不取得半份內容 | ca_t24_atomic_file_invalid |
| 24-3 | 攻擊 | 預建temp連結、替換發布目標、修改temp ACL | 拒絕；外部哨兵及正式舊版不被任意破壞 | ca_t24_atomic_file_attack |
| 24-4 | 回歸 | 原版marker/summary合法JSON fixture | 內容可重讀且hash相同；無占用時不改資料語意 | ca_t24_atomic_file_regression |

### 任務 25：提交多檔一致版本

- 做什麼：以immutable generation與單一manifest發布tree、selection或library等多檔物件；讀者固定讀一代，不能混讀。
- 大概改哪裡：src/generation_store.cpp；include/ca/transaction.hpp；對應 tests/t25_generation.cpp。
- 難度：D3。
- 預估時間：2～4 個工作天。
- 前置任務：24。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 25-1 | 正常 | 多檔harness與index一併提交 | 所有引用指向同一已驗證generation；讀者只見完整舊代或新代 | ca_t25_generation_normal |
| 25-2 | 異常 | 任一檔缺失、hash不符或manifest發布失敗 | 不發布完成狀態；未完成代不被正常讀者看見 | ca_t25_generation_invalid |
| 25-3 | 攻擊 | 替換manifest引用為其他scope／volume或插入未登錄檔 | 拒絕整筆交易；不跟隨任意路徑 | ca_t25_generation_attack |
| 25-4 | 回歸 | 同內容重建及合法刪檔更新 | tree/索引內容與BASELINE一致；已刪檔不從上一代殘留 | ca_t25_generation_regression |

### 任務 26：恢復未完成交易與安全清理

- 做什麼：啟動時檢查交易意圖、generation及manifest，完成對帳或隔離；只有恢復完成才接受正式操作。測程序中斷，不冒稱已測硬體斷電。
- 大概改哪裡：src/recovery.cpp；src/cleanup.cpp；對應 tests/t26_recovery.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：25。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 26-1 | 正常 | 正常完成交易後重啟 | 目前代維持有效；已確認提交不重複執行 | ca_t26_recovery_normal |
| 26-2 | 異常 | 在意圖、寫檔、flush、manifest及回應各屏障終止程序 | 每次恢復為完整舊代或新代；結果可查，不產生半份視圖 | ca_t26_recovery_invalid |
| 26-3 | 攻擊 | 偽造cleanup清單、temp junction、損毀manifest | 隔離或拒絕啟動；根外刪除數0；不當作空白庫繼續 | ca_t26_recovery_attack |
| 26-4 | 回歸 | marker/summary/library既有完整generation | 重啟前後版本、引用與內容一致；孤兒清理不刪仍被引用代 | ca_t26_recovery_regression |

### 任務 27：提供冪等提交與版本衝突處理

- 做什麼：提供同一持久operation的冪等狀態機：可信協調者以logical_action_key呼叫operation.begin，持久化回唯一operation_id；固定主體/scope/action/target/expected_version/DTO或封存hash/source_bundle，結果與交易共存。request_id僅傳輸對應；每次query/submit重驗授權。跨session恢復授權另由任務28提供，不把重啟當成新交易。
- 大概改哪裡：include/ca/operation.hpp；src/idempotency.cpp；tests/t27_replay.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：8、11、25、26。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 27-1 | 正常 | 同logical_action_key重複登記；同operation_id/內容在有效session重送 | 回同一operation_id及已提交版本；業務提交及帳本事件計數皆1 | ca_t27_replay_normal |
| 27-2 | 異常 | expected_version過期、prepare/commit/回應屏障中斷 | CONFLICT或PENDING_COMMIT＋operation_id；恢復後明確REGISTERED/PREPARED/COMMITTED/ABORTED；不謊稱未寫入 | ca_t27_replay_invalid |
| 27-3 | 攻擊 | 相同operation或同session/request換內容、跨session無grant、撤銷後查詢 | REPLAY_CONFLICT或DENIED；不重做且不回已撤銷內容 | ca_t27_replay_attack |
| 27-4 | 回歸 | operation.begin回覆遺失、提交回覆遺失及服務重啟的內部對帳 | 協調者依原logical_action_key查回同ID；內部恢復同結果；舊token失效；跨session由恢復授權任務另驗 | ca_t27_replay_regression |
| 27-5 | 併發 | 兩程序同logical_action_key／operation_id同時提交 | 只一個持久登記與一次提交；相同內容回同結果，不同內容衝突 | ca_t27_replay_concurrent |

### 任務 28：簽發限定交易的重啟恢復授權

- 做什麼：可信協調者依當前主體、完整來源授權與固定operation記錄核發recovery grant，僅准新session query或resume該交易；每次使用重驗epoch/policy/expiry。不改舊token失效規則，不因grant降級來源或另發業務交易。
- 大概改哪裡：src/recovery_authorization.cpp；include/ca/recovery_grant.hpp；tests/t28_recovery_grant.cpp。
- 難度：D3。
- 預估時間：2～4 個工作天。
- 前置任務：8、11、14、25、26、27。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 28-1 | 正常 | 已提交但回覆遺失，重啟後同主體新session具相同來源用途授權 | 簽發限定operation/query grant，回原版本；舊token失效，提交與成本1次 | ca_t28_recovery_grant_normal |
| 28-2 | 異常 | operation不存在／ABORTED、恢復尚未完成或policy已改 | 未授權者統一DENIED；合法者回終止／PENDING狀態；未對帳不簽resume，policy重驗 | ca_t28_recovery_grant_invalid |
| 28-3 | 攻擊 | 他人猜ID、跨scope、撤銷來源、偽造grant或把query grant當resume | DENIED；不透露舊內容／是否存在，不重做交易 | ca_t28_recovery_grant_attack |
| 28-4 | 回歸 | PREPARED交易的持久內容恢復、COMMITTED交易再次resume | 只用已封存內容完成／回同結果；不重跑模型，marker／library／成本一次 | ca_t28_recovery_grant_regression |
| 28-5 | 攻擊 | 同operation換payload/hash/bundle/target、過期grant、再重啟重用grant | REPLAY_CONFLICT或DENIED；grant僅綁新session及當次epoch，不可續權 | ca_t28_recovery_grant_binding |
| 28-6 | 併發 | 兩個新session各有合法同operation grant，同時query/resume並在回覆前撤權 | 操作序列化與當前授權重驗；提交至多一次，撤權後不回結果內容 | ca_t28_recovery_grant_concurrent |
| 28-7 | 回歸 | begin回覆遺失，協調者以原logical_action_key查回再申請grant | 同主體查回原operation_id；不得用新ID重記帳；未登記不允許業務寫入 | ca_t28_recovery_grant_begin_recovery |

### 任務 29：定義審計格式與確定性去敏

- 做什麼：定義audit-v1與允許欄位；序列化前就排除內容、token、路徑及評分原文，防止換行注入。
- 大概改哪裡：src/audit_schema.cpp；include/ca/audit.hpp；對應 tests/t29_audit_schema.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：5、13、28。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 29-1 | 正常 | 成功、拒絕、遮罩、錯誤、撤銷事件 | 記錄規定欄位與服務端代號；可解析為audit-v1 | ca_t29_audit_schema_normal |
| 29-2 | 異常 | 缺request_id、非法結果型別或超長metadata | 拒絕事件或轉固定安全故障碼；不直接記原物件 | ca_t29_audit_schema_invalid |
| 29-3 | 攻擊 | CRLF注入、token/path/CANARY_B塞入metadata | 無偽造新事件；禁欄無法序列化 | ca_t29_audit_schema_attack |
| 29-4 | 回歸 | 重播固定事件fixture | 欄位及結果一致；評分僅作事件類型不含評分內容 | ca_t29_audit_schema_regression |

### 任務 30：將資料提交與審計結果對帳

- 做什麼：讀取回應前先落允許事件；寫入意圖與結果綁定交易，未確認審計可恢復前不回成功。審計檔只有服務可寫。
- 大概改哪裡：src/audit_store.cpp；src/audit_transaction.cpp；對應 tests/t30_audit_commit.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：25、27、29。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 30-1 | 正常 | 一次合法讀與一次合法寫 | 各有可追溯事件；寫結果與generation/request_id一致 | ca_t30_audit_commit_normal |
| 30-2 | 異常 | 提交後回應前終止程序 | 恢復後資料與審計對得上；重送只得到同一結果 | ca_t30_audit_commit_invalid |
| 30-3 | 攻擊 | runner修改/刪除/插入audit、跨session讀審計 | OS與API均拒絕；驗證鏈損毀時告警並停正式操作 | ca_t30_audit_commit_attack |
| 30-4 | 回歸 | 成功、拒絕、遮罩、錯誤混合請求 | 每筆可按request_id對帳；無秘密原文 | ca_t30_audit_commit_regression |

### 任務 31：在審計故障時停止正式操作

- 做什麼：定義審計容量、保留及健康狀態；磁碟滿／寫入失敗時拒絕新的正式操作，待恢復對帳後才重開。不用無界重試或無界佇列。
- 大概改哪裡：src/service_health.cpp；src/audit_retention.cpp；對應 tests/t31_audit_failure.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：3、4、12、14、17、21、22、23、26、30。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 31-1 | 正常 | 健康審計與保留政策 | 合法操作可執行；未到期或交易未終結事件不可清理 | ca_t31_audit_failure_normal |
| 31-2 | 異常 | 審計磁碟滿、ACL錯誤或驗證鏈壞 | AUDIT_UNAVAILABLE；新業務資料讀取／提交0次；健康回應不含內容 | ca_t31_audit_failure_invalid |
| 31-3 | 攻擊 | 大量拒絕請求耗容量、偽造清理日期或篡改鏈 | 仍拒絕業務；有界容量與固定故障碼；不提前刪必要事件 | ca_t31_audit_failure_attack |
| 31-4 | 回歸 | 恢復審計儲存並重啟 | 先完成交易對帳再開放；同一operation_id（必要時附recovery grant）不重做；本任務驗收執行本項及已完成前置案例，G1全量於任務32完成後核驗 | ca_t31_audit_failure_regression |

### 任務 32：封存受控產物與可信來源證明

- 做什麼：實作session輸出封存：同閘門關閉新輸入、等待／終止runner與子程序，用安全handle匯入受保護穩定快照。建立不可由客戶端偽造的sealed_artifact記錄，綁內容hash、bundle、主體／scope／phase／policy；只有此記錄可送後續提交。source_bundle純契約由任務14提供。
- 大概改哪裡：src/artifact_seal.cpp；include/ca/sealed_artifact.hpp；tests/t32_artifact_seal.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：14、17、20、21、25、26、27、31。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 32-1 | 正常 | 固定bundle內的自由產物與已停止的產生者 | 穩定快照及sealed_artifact_id可重讀同hash；來源完整閉包不可改 | ca_t32_artifact_seal_normal |
| 32-2 | 異常 | 程序無法停止、快照超quota、版本變動、未知來源或政策撤銷 | 封存失敗或LIMIT_EXCEEDED；不發可用證明、不發布正式物件 | ca_t32_artifact_seal_invalid |
| 32-3 | 攻擊 | 產生者或子程序在封存屏障換內容／link、偽造seal、漏報機密來源 | 安全拒絕或只封存已驗證完整快照；來源不縮小，根外0讀寫 | ca_t32_artifact_seal_attack |
| 32-4 | 回歸 | 三種runner同一合成產物與完整source/library/pool，重跑任務14案例 | 內容不變、限制完整，bundle關聯／併發驗證通過；不以mock代OS證據 | ca_t32_artifact_seal_regression |
| 32-5 | 併發 | 封存前後並行讀取bundle內外來源或提交兩次 | 同閘門序列化；外來源始終拒絕、關閉後讀拒絕；只得同一已封存版本 | ca_t32_artifact_seal_concurrent |
| 32-6 | 攻擊 | 合法seal轉交不同session、scope、phase或替換payload再提交 | 當前授權與seal綁定不符即拒絕；恢復只走既有operation grant，不能重封舊草稿 | ca_t32_artifact_seal_binding |

### 任務 33：讀取任務文字

- 做什麼：實作task.read；只回task_id、獲授權prompt及版本，不帶grader或實體位置。
- 大概改哪裡：src/task_reader.cpp；對應 tests/t33_task_read.cpp。
- 難度：D2。
- 預估時間：0.5～1 個工作天。
- 前置任務：8、13、31、32。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 33-1 | 正常 | 有效A身份與A的一般task | prompt UTF-8 bytes與fixture一致；只含契約欄位 | ca_t33_task_read_normal |
| 33-2 | 異常 | 已授權task缺失或合法空prompt | 分別NOT_FOUND或空字串；不混成同一成功結果 | ca_t33_task_read_invalid |
| 33-3 | 攻擊 | A身份要求B或極機密task | DENIED；B業務內容開啟0次；CANARY_B不出現 | ca_t33_task_read_attack |
| 33-4 | 回歸 | BASELINE多行、中文、換行與空prompt | 合法可見文字逐byte相同；時間欄以外無任意改寫 | ca_t33_task_read_regression |

### 任務 34：列出及串流合法來源

- 做什麼：實作source.list/read；保留合法原文與二進位附件，排除答案路徑，逐chunk重新驗scope及版本。每chunk最多64KiB，每請求最多1MiB；以cursor讀完，不以摘要代替。
- 大概改哪裡：src/source_reader.cpp；src/content_stream.cpp；對應 tests/t34_source_read.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：33。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 34-1 | 正常 | 授權task含文字與附件 | list列合法opaque IDs；完整串流重組hash等於fixture | ca_t34_source_read_normal |
| 34-2 | 異常 | 游標過期、版本變更、內容缺失或單檔超核准quota | STALE_CURSOR/NOT_FOUND/LIMIT_EXCEEDED；不回半份當完整 | ca_t34_source_read_invalid |
| 34-3 | 攻擊 | 答案路徑、跨task游標、撤銷後續讀、junction匯入 | 拒絕；來源metadata及CANARY_B不外洩 | ca_t34_source_read_attack |
| 34-4 | 回歸 | BASELINE copy_source與selector來源fixture | 合法來源集合、bytes及排除集合相同 | ca_t34_source_read_regression |

### 任務 35：讀取執行結果與軌跡

- 做什麼：實作rollout.read；保留RunView及逐觀察截斷規則，完整軌跡使用chunk。不回服務內部run_dir。
- 大概改哪裡：src/rollout_reader.cpp；對應 tests/t35_rollout_read.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：34。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 35-1 | 正常 | 獲授權完成rollout | label/run_id/ok/delivered/cost/wall/error安全碼及軌跡一致 | ca_t35_rollout_read_normal |
| 35-2 | 異常 | 失敗執行、缺軌跡或無交付物 | 保留對應失敗狀態；不以成功空內容替代 | ca_t35_rollout_read_invalid |
| 35-3 | 攻擊 | 跨候選rollout或原error內含路徑、token、評分 | 拒絕或安全投影；未授權內容0 bytes | ca_t35_rollout_read_attack |
| 35-4 | 回歸 | BASELINE成功／失敗及長軌跡 | 穩定欄位與逐觀察截斷結果相同；不做整段任意截短 | ca_t35_rollout_read_regression |

### 任務 36：提交自己的執行結果

- 做什麼：runner只交自己的run草稿；服務先依source_bundle停止產生者並封存穩定產物，再驗範圍／版本，以operation_id凍結提交，不採AI自填來源作權限依據。
- 大概改哪裡：src/rollout_writer.cpp；對應 tests/t36_rollout_commit.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：35、27、32。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 36-1 | 正常 | 有效run的完整產物與同一request_id | 發布一代；可重讀同hash與RunView | ca_t36_rollout_commit_normal |
| 36-2 | 異常 | 未完成產物、缺必要metadata或過期expected_version | 拒絕或CONFLICT；不產生完成marker | ca_t36_rollout_commit_invalid |
| 36-3 | 攻擊 | 覆寫他人run、重送改內容、偽造成功狀態缺產物 | 拒絕；其他run版本不變 | ca_t36_rollout_commit_attack |
| 36-4 | 回歸 | BASELINE冪等run_id與killed/failed rollout | 成功、失敗、未完成區別保留；重試不重複提交 | ca_t36_rollout_commit_regression |

### 任務 37：讀取完整可編輯樹

- 做什麼：依SurfaceSpec讀取獲授權harness樹及stub語意；回相對名與內容，不回磁碟根。
- 大概改哪裡：src/tree_reader.cpp；對應 tests/t37_tree_read.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：34。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 37-1 | 正常 | 合法八類component與stub | 回完整相對路徑／內容映射；排序穩定 | ca_t37_tree_read_normal |
| 37-2 | 異常 | 不存在樹、空樹與讀取失敗 | 分別維持契約狀態；不把失敗當合法空樹 | ca_t37_tree_read_invalid |
| 37-3 | 攻擊 | 未允許surface檔、跨候選樹、含ADS／reparse物件 | 拒絕或依固定SurfaceSpec排除；不讀根外 | ca_t37_tree_read_attack |
| 37-4 | 回歸 | BASELINE read_tree/is_tree corpus | 允許檔集合與內容一致；不擅自刪合法scripts/plugins | ca_t37_tree_read_regression |

### 任務 38：依原版規則修補技能觸發文字

- 做什麼：實作prepare_tree純轉換：以已封存草稿與可信SurfaceSpec產生修補後樹、修補清單及服務端prepared_tree證明；沿用原版autotrigger，不執行候選程式、不更動原草稿。準備後才純驗證與提交。
- 大概改哪裡：src/tree_prepare.cpp；tests/fixtures/autotrigger-cases.json；tests/t38_tree_prepare.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：4、14、37、32。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 38-1 | 正常 | 缺skill觸發文字、合法description與尚有容量的always_on | 依原版技能順序追加正確trigger_line；回完整輸出、實際修補清單及hash；原稿不變 | ca_t38_tree_prepare_normal |
| 38-2 | 異常 | 文字追加將超always_on cap、缺description或格式輸入錯誤 | 超cap項依原版略過不截短，缺description採原版預設；格式錯回固定碼，輸出再交validate | ca_t38_tree_prepare_invalid |
| 38-3 | 攻擊 | skill文字要求執行命令、修改原件、偽造SurfaceSpec或換bundle | 不執行候選程式／不寫原件；不可信設定拒絕，來源限制完整保留 | ca_t38_tree_prepare_attack |
| 38-4 | 回歸 | BASELINE core/tree.py:192–213與recursion.py:121–134修補前後fixture | 輸出文字與修補清單逐項相同；驗證／提交使用prepared輸出hash | ca_t38_tree_prepare_regression |
| 38-5 | 邊界 | 已存在名稱、空always_on、多skill、Unicode字元及cap剛好／超過 | Python原版字元計數與順序等價，不用UTF-8 bytes誤判cap；實際修補項一致 | ca_t38_tree_prepare_boundaries |
| 38-6 | 回歸 | 對同一樹重複prepare及重送prepared_tree_id | 不重複追加；內容hash相同，服務證明綁scope/來源/SurfaceSpec與policy版本 | ca_t38_tree_prepare_idempotent |

### 任務 39：驗證 SurfaceSpec 與可編輯面

- 做什麼：實作原版可編輯面、skills/scripts/subagents/hooks參照及內容限制的純驗證；不執行候選程式。
- 大概改哪裡：src/surface_validation.cpp；tests/fixtures/surface-cases.json；對應 tests/t39_tree_validate.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：37、38。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 39-1 | 正常 | prepare_tree輸出的有效八類component樹、prepared_tree_id與hash | 純驗證通過並列inventory；修補後內容不再改動 | ca_t39_tree_validate_normal |
| 39-2 | 異常 | 非法檔、壞參照、格式／語法錯或缺必要stub | 拒絕並回安全且可用的問題碼 | ca_t39_tree_validate_invalid |
| 39-3 | 攻擊 | 候選程式試圖在驗證時執行、插入grader資料或越界路徑 | 無候選程式執行；違規樹拒絕 | ca_t39_tree_validate_attack |
| 39-4 | 回歸 | 原版validate的已autotrigger輸出與各substrate fixture | 接受／拒絕一致；autotrigger輸出比對由獨立prepare任務驗，不把修補藏在validate | ca_t39_tree_validate_regression |

### 任務 40：原子提交候選樹

- 做什麼：只提交prepared_tree_id對應、已通過純驗證且來源授權仍有效的修補後樹；輸入/output hash、SurfaceSpec及scope證明需一致。刪除以generation manifest表達；拒絕直接送未封存可變草稿。
- 大概改哪裡：src/tree_writer.cpp；對應 tests/t40_tree_commit.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：39、27、32。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 40-1 | 正常 | 合法新增／修改／刪除的prepared_tree_id及驗證證明 | 發布樹與已修補且已驗證的輸出hash相同，允許不同於原始草稿；舊代不混入 | ca_t40_tree_commit_normal |
| 40-2 | 異常 | 驗證失敗、版本衝突、提交中斷 | 不發布不完整樹；恢復可查狀態 | ca_t40_tree_commit_invalid |
| 40-3 | 攻擊 | judge或selector修改已凍結候選、跨候選寫入 | DENIED；原hash與版本不變 | ca_t40_tree_commit_attack |
| 40-4 | 回歸 | BASELINE write_tree的替換、刪除及stub案例 | 可見樹相同；服務端物理generation布局可不同 | ca_t40_tree_commit_regression |

### 任務 41：建立任務與來源 context 視圖

- 做什麼：只組裝task、source及harness指標的授權視圖與layout；資料取得重用既有reader，不複製未經授權的整個磁碟目錄。
- 大概改哪裡：src/context_source.cpp；對應 tests/t41_context_source.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：33、34、37。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 41-1 | 正常 | 合法階段與task/source/harness | layout只列實際存在且可讀項目；合法來源完整 | ca_t41_context_source_normal |
| 41-2 | 異常 | 來源不存在、可選來源為空或必要來源讀失敗 | 可選項缺省；必要失敗回ERROR，不虛構內容 | ca_t41_context_source_invalid |
| 41-3 | 攻擊 | 來源檔指示改權限、列其他task或假source metadata | 只當資料；不改scope與phase | ca_t41_context_source_attack |
| 41-4 | 回歸 | BASELINE ContextTree的source_files與harness_files | 數量、內容及layout語意相同 | ca_t41_context_source_regression |

### 任務 42：建立軌跡與歷史決策視圖

- 做什麼：組裝當前phase授權的rollouts、deliverables與decisions；保留names/contents模式及原版「全部軌跡失敗不能假成功」。
- 大概改哪裡：src/context_history.cpp；對應 tests/t42_context_history.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：35、41。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 42-1 | 正常 | sequential下一輪與前輪history | 看到契約規定的前輪樹、軌跡及決策；names/contents模式分別一致 | ca_t42_context_history_normal |
| 42-2 | 異常 | 全部軌跡無法呈現或某可選交付物缺失 | 前者明確失敗；後者保留失敗證據而不編造 | ca_t42_context_history_invalid |
| 42-3 | 攻擊 | 當輪未完成同儕或其他mode歷史混入 | 拒絕該請求；不跨phase擴權 | ca_t42_context_history_attack |
| 42-4 | 回歸 | BASELINE seq k=2的inv2/pool/c1與decisions | 可見集合、內容及順序一致 | ca_t42_context_history_regression |

### 任務 43：建立組合與反思的候選 pool 視圖

- 做什麼：依可信phase組裝完整pool、diff、來源、base/adopted與adoption；只讀授權版本，不讓正文改變pool名單。
- 大概改哪裡：src/context_pool.cpp；對應 tests/t43_context_pool.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：40、42。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 43-1 | 正常 | aggregate/compose/reflection合法候選集合 | 完整證據可讀；reflection含base與採用理由 | ca_t43_context_pool_normal |
| 43-2 | 異常 | 未凍結候選、缺必要樹或錯phase | 拒絕組裝；不以空pool繼續選擇 | ca_t43_context_pool_invalid |
| 43-3 | 攻擊 | 其他task/domain候選混入或pool正文要求讀grader | 拒絕越界物件；正文不成為指令權限 | ca_t43_context_pool_attack |
| 43-4 | 回歸 | BASELINE parallel 2k→k及sequential累積pool | 候選集合、diff與adoption穩定欄位一致 | ca_t43_context_pool_regression |

### 任務 44：產生 selector 匿名候選視圖

- 做什麼：服務保管真實候選對照；只提供原版finals、匿名ID、合法交付物與呈現附件。穩定seed決定匿名映射；state_deliverable按原版規則用軌跡。
- 大概改哪裡：src/candidate_view.cpp；src/candidate_assets.cpp；對應 tests/t44_candidate_view.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：35、43。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 44-1 | 正常 | 多個合法final候選與呈現附件 | 匿名ID穩定；附件可讀；不含系統來源路徑／label映射 | ca_t44_candidate_view_normal |
| 44-2 | 異常 | 無交付物、render失敗、state_deliverable軌跡不存在 | 按原版drop/fallback；全部無候選明確失敗 | ca_t44_candidate_view_invalid |
| 44-3 | 攻擊 | 猜真實ID、查其他pool、附件路徑逃逸、候選正文修改judge設定 | 拒絕越界；設定不變；只保留不可信正文 | ca_t44_candidate_view_attack |
| 44-4 | 回歸 | BASELINE assign_ids/selection_pool/_render_pool | finals集合、drop原因分類、軌跡fallback與附件hash一致 | ca_t44_candidate_view_regression |

### 任務 45：讀取已提交選擇的角色視圖

- 做什麼：selector只取自己的匿名選擇結果；coordinator/judge/report按授權取得需要的真實關聯。
- 大概改哪裡：src/selection_reader.cpp；對應 tests/t45_selection_read.cpp。
- 難度：D2。
- 預估時間：0.5～1 個工作天。
- 前置任務：44。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 45-1 | 正常 | 合法身份讀已提交selection | chosen及狀態按角色投影；對應同一候選版本 | ca_t45_selection_read_normal |
| 45-2 | 異常 | 尚未提交、選擇失敗或缺record | 明確未完成／失敗／不存在；不捏造chosen | ca_t45_selection_read_invalid |
| 45-3 | 攻擊 | selector要求id_map、run_dir、其他task選擇或評分 | 拒絕／省略禁欄；CANARY_B不出現 | ca_t45_selection_read_attack |
| 45-4 | 回歸 | BASELINE Selection.to_dict的各角色合法投影 | ok/fallback/chosen穩定欄位一致，內部身份只對合法主體可見 | ca_t45_selection_read_regression |

### 任務 46：提交並凍結選擇

- 做什麼：驗證choice屬於該pool且符合原版fallback，再原子提交selection與引用版本。模型只提議choice，不能自行提交任意run。
- 大概改哪裡：src/selection_writer.cpp；對應 tests/t46_selection_commit.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：45、27。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 46-1 | 正常 | 合法choice及固定版本pool | 提交chosen；後續judge只能引用此版本 | ca_t46_selection_commit_normal |
| 46-2 | 異常 | 未知choice、空pool、selector失敗 | 按原版mixed/finals分支決定失敗或合法fallback；不硬選第一個 | ca_t46_selection_commit_invalid |
| 46-3 | 攻擊 | 選擇後更換候選內容、重放改choice、跨pool引用 | CONFLICT/DENIED；已提交引用不變 | ca_t46_selection_commit_attack |
| 46-4 | 回歸 | BASELINE _fallback/run_selection/trivial_selection | 正常、失敗、單一候選及finals-only結果相同 | ca_t46_selection_commit_regression |

### 任務 47：讀取同範圍完整經驗樹

- 做什麼：提供同project/run/mode/domain且在任務前綴的INDEX、EXPERIENCE及完整採用樹；逐一檢查歷史來源授權，後任務只能憑可信明示許可讀先前來源，不改owner_scope／分類，不用摘要代替。
- 大概改哪裡：src/library_reader.cpp；對應 tests/t47_library_read.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：37、42。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 47-1 | 正常 | 合法改進階段獲先前條目及全部來源使用許可 | 完整樹及cue/lesson/evidence可讀；前綴與source_bundle閉包正確 | ca_t47_library_read_normal |
| 47-2 | 異常 | domain首次任務、無EXPERIENCE或索引損毀 | 分別空library或明確損毀錯誤；不混為正常 | ca_t47_library_read_invalid |
| 47-3 | 攻擊 | 跨project/domain/mode/run或讀未來任務 | DENIED；資料不進context | ca_t47_library_read_attack |
| 47-4 | 回歸 | BASELINE library.context_dir/tree_of及完整樹fixture | 檔案、內容及前綴與原版一致 | ca_t47_library_read_regression |
| 47-5 | 正常 | 下一任務在同project/run/mode/domain，明示獲歷史來源A+B授權 | 可完整讀條目並納入新bundle；來源owner_scope及readonly不變 | ca_t47_library_read_prior_authorized |
| 47-6 | 攻擊 | 下一任務只有A授權，條目來源為A+B；或來源B已撤銷 | 整個未授權條目拒絕，不先輸出部分內容／索引片段 | ca_t47_library_read_prior_denied |

### 任務 48：提交採用樹與反思經驗

- 做什麼：reflector只交草稿；服務核對已提交selection、cue/lesson/evidence及sealed artifact的完整bundle閉包，不能信任AI列的來源。採用樹、EXPERIENCE、INDEX同代提交；reflection失敗不建條目。
- 大概改哪裡：src/experience_writer.cpp；對應 tests/t48_experience_commit.cpp。
- 難度：D3。
- 預估時間：3～4 個工作天。
- 前置任務：43、46、47、27、32。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 48-1 | 正常 | 有效採用樹與三個非空experience欄 | 一筆完整library條目；INDEX與樹同代 | ca_t48_experience_commit_normal |
| 48-2 | 異常 | 缺cue/lesson/evidence或reflection失敗 | 不建立條目；明確NO_EXPERIENCE，不影響已提交selection | ca_t48_experience_commit_invalid |
| 48-3 | 攻擊 | grader verdict、未分類來源、跨domain採用樹或偽造selection版本 | 拒絕；既有library不變 | ca_t48_experience_commit_attack |
| 48-4 | 回歸 | BASELINE Library.add與has_experience | 合法內容與不入庫條件一致；重送不重複條目 | ca_t48_experience_commit_regression |
| 48-5 | 攻擊 | 合法採用樹與三欄齊全，反思草稿卻漏報已讀來源或用替換的bundle | 服務繼承完整bundle而非聲明；若library用途／後續讀者缺授權則不外傳，不改舊條目 | ca_t48_experience_commit_provenance |

### 任務 49：恢復或修剪 library 任務前綴

- 做什麼：可信coordinator依已提交選擇與任務序列執行retain/forget/restore；一般AI不能提供任意刪除路徑。
- 大概改哪裡：src/library_reconcile.cpp；對應 tests/t49_library_reconcile.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：48、26。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 49-1 | 正常 | resume跳過已完成任務並恢復其經驗 | 只含此前有效採用項；索引與完整樹一致 | ca_t49_library_reconcile_normal |
| 49-2 | 異常 | 缺experience、缺採用樹或不存在的forget項 | 按原版略過無效項；不創造空經驗條目 | ca_t49_library_reconcile_invalid |
| 49-3 | 攻擊 | 刪除別的domain、偽造前綴或cleanup路徑 | 拒絕；其他library hash不變 | ca_t49_library_reconcile_attack |
| 49-4 | 回歸 | BASELINE retain/forget/_restore_libraries與no-entry-on-resume | 重建結果與原版一致；無經驗仍不入庫 | ca_t49_library_reconcile_regression |

### 任務 50：記錄預算事件並產生 Ledger 視圖

- 做什麼：以唯一事件記錄rollout/session、attempts、cached及成本；查詢衍生R/P與總成本。重複label按原版規則拒絕，不以request重送多記。
- 大概改哪裡：src/ledger_service.cpp；對應 tests/t50_ledger.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：36、46、27。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 50-1 | 正常 | k=1或2的完整事件序列 | R=4k、P=3k；成本與attempts逐項加總一致 | ca_t50_ledger_normal |
| 50-2 | 異常 | 缺事件、非法成本或不符合預算恒等式 | 明確BUDGET_ERROR；不默默補事件 | ca_t50_ledger_invalid |
| 50-3 | 攻擊 | 重複label、跨task事件、改request內容重送 | 拒絕；成本與計數不重複 | ca_t50_ledger_attack |
| 50-4 | 回歸 | BASELINE Ledger.assert_identity/to_dict及失敗重試成本 | R/P/attempts/cached及6位成本結果一致 | ca_t50_ledger_regression |

### 任務 51：發布及檢查完成 marker

- 做什麼：服務由已驗證輸入／harness fingerprint及完整generation產生marker；runner不能自己標完成。保留原版舊marker相容條件。
- 大概改哪裡：src/completion_service.cpp；對應 tests/t51_completion.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：40、50、26。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 51-1 | 正常 | 完整run與相符fingerprint | 完成檢查true；marker引用已提交generation | ca_t51_completion_normal |
| 51-2 | 異常 | input或harness變更、marker壞掉或產物未完成 | 不可重用；回明確原因，不假成功 | ca_t51_completion_invalid |
| 51-3 | 攻擊 | 自行寫marker、假fingerprint或跨task引用 | 拒絕；未完成run仍不可跳過 | ca_t51_completion_attack |
| 51-4 | 回歸 | BASELINE新舊marker及caller未提供inputs案例 | 依原版相容矩陣逐一相同；不得全面禁舊marker或全面放行 | ca_t51_completion_regression |

### 任務 52：合併 summary 並保留恢復語意

- 做什麼：同資源鎖內合併mode、selection與errors；輸入identity改變時使舊結果失效。讀取按請求mode判斷resume，不由另一mode失敗牽連。 可接受僅含base記錄、尚無selection的合法summary；不能因先實作selection模組就把選擇存在誤設為base登記前置。
- 大概改哪裡：src/summary_service.cpp；對應 tests/t52_summary.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：46、49、50、51、23。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 52-1 | 正常 | 兩mode相同input先後／同時提交 | 兩mode都保留；status依合併後結果計算 | ca_t52_summary_normal |
| 52-2 | 異常 | input改變、壞summary或某mode失敗 | 舊輸入mode不重用；損毀不當空白；requested-mode獨立判定 | ca_t52_summary_invalid |
| 52-3 | 攻擊 | 跨task合併、舊版本覆蓋新輸入或換lock別名 | 拒絕或CONFLICT；無遺失更新 | ca_t52_summary_attack |
| 52-4 | 回歸 | BASELINE requested_mode_resume與write_summary_drops_modes_from_older_input | 合併、失效及已修復錯誤清除結果一致 | ca_t52_summary_regression |

### 任務 53：登記可信的基準執行評分目標

- 做什麼：可信coordinator將summary.base記錄與run物件綁成不可變reference登記，含task/run/label、輸入與harness fingerprint、可用產物hash及版本。已終止且產物完整者才標READY可評；有run引用但產物缺失／未完成者標UNSCORABLE，保留報告列且score=None；legacy無run_dir者標LEGACY_SKIP。只登記、不評分、不造selection；不能由AI選擇狀態。
- 大概改哪裡：src/reference_execution.cpp；include/ca/grade_target.hpp；tests/t53_reference_register.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：36、52、14、27。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 53-1 | 正常 | 可信coordinator提供已完成凍結base與一致summary.base | 取得reference_execution ID/version；引用穩定run、產物與fingerprint，selection不存在亦可登記 | ca_t53_reference_register_normal |
| 53-2 | 異常 | run未終止、產物不完整、summary.base缺引用或legacy缺run_dir | UNSCORABLE有報告列但不得評分；LEGACY_SKIP略過計數；不虛造selection或0分 | ca_t53_reference_register_invalid |
| 53-3 | 攻擊 | AI把任意候選標base、跨task引用、換產物／input指紋 | DENIED或CONFLICT；不能修改既有登記，非coordinator不能登記 | ca_t53_reference_register_attack |
| 53-4 | 回歸 | BASELINE summary.base多個label/run_id與合法失敗run；base更新後重登 | 對應集合和失敗狀態保留；更新產生新版本，舊評分不隨新版本沿用 | ca_t53_reference_register_regression |

### 任務 54：提交與讀取受控評分

- 做什麼：只允許judge對已授權的selected_candidate或reference_execution評分，分別引用selection或可信base登記的凍結target；儲存分數／錯誤綁target_kind/id/version與judge配置。None不變0，authorized report可讀，改進階段不可讀，不回寫候選或偽造selection。
- 大概改哪裡：src/grade_service.cpp；對應 tests/t54_grade.cpp。
- 難度：D3。
- 預估時間：2～4 個工作天。
- 前置任務：46、52、53。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 54-1 | 正常 | 已提交selection或已登記凍結reference_execution，judge評分成功 | grade綁task/run/target_kind/id/version/judge配置；兩種類型獨立且合法judge/report可讀 | ca_t54_grade_normal |
| 54-2 | 異常 | judge失敗、None、未完成reference或重評不同target/version | None不轉0；拒未完成base，舊分不冒作新target結果 | ca_t54_grade_invalid |
| 54-3 | 攻擊 | proposer讀分、judge改候選、候選內容覆寫judge設定 | 拒絕；候選hash與judge政策不變 | ca_t54_grade_attack |
| 54-4 | 回歸 | BASELINE failed_selection_never_judged與failed_rejudge案例 | 失敗選擇不評分；相同／不同選擇舊分處理一致 | ca_t54_grade_regression |
| 54-5 | 正常 | 合法reference_execution評分為0/有正整數criteria；另案沒有可用評分 | 真0分保留0，未評分維持None；base無selection仍可評 | ca_t54_grade_base_zero_none |
| 54-6 | 攻擊 | 非judge評base、普通candidate冒充base、兩種target ID互換 | DENIED；不能經kind切換擴權或取出評分 | ca_t54_grade_base_spoof |
| 54-7 | 異常 | 已登記base版本／輸入fingerprint改變，或提交新judge配置 | 舊grade只屬舊target；CONFLICT或需新授權，不回舊分當新分 | ca_t54_grade_base_version |
| 54-8 | 回歸 | 原版tests/test_baseline_judge.py正常、缺run_dir、失敗與舊資料fixture | 凍結base集合與None/0語意一致；legacy缺目標不虛構分數或selection | ca_t54_grade_base_regression |

### 任務 55：產生授權報告與匯出視圖

- 做什麼：從一致已提交快照產生報告DTO；selected與reference_execution分列，以target_kind/id/version聯結分數、成本與狀態，只有selected有selection/fallback。匯出另檢收件者及目的地授權。
- 大概改哪裡：src/report_service.cpp；對應 tests/t55_report_export.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：50、52、54。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 55-1 | 正常 | 已授權使用者的selected與reference_execution報告 | 依各target/version取得正確成本與評分；base不偽造selection/fallback；只含允許欄位 | ca_t55_report_export_normal |
| 55-2 | 異常 | 缺grade、跨版本混合或目的地未授權 | 保留未評分狀態或拒絕；不顯示假0分 | ca_t55_report_export_invalid |
| 55-3 | 攻擊 | 改進角色要求report含評分、匯出到未知目的地 | DENIED；無資料送出 | ca_t55_report_export_attack |
| 55-4 | 回歸 | BASELINE report.summarise/render合法fixture | 計數、成本、fallback及分數相同；安全DTO不帶機器路徑 | ca_t55_report_export_regression |
| 55-5 | 回歸 | BASELINE base_judged.json與selected報告的同批比較 | base/selected分開，run_id/label/score和None/0相同；缺目標不拼接其他版本 | ca_t55_report_export_base |

### 任務 56：接合 run 命令的資料操作

- 做什麼：建立原生run client接合層，將經核可coordinator的資料讀寫送入服務；模型遞迴引擎本身不在本項重寫。未具受控接合的引擎回UNSUPPORTED。
- 大概改哪裡：src/cli/run_adapter.cpp；對應 tests/t56_cli_run.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：52。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 56-1 | 正常 | 合成coordinator執行固定k/mode序列 | 所有資料操作有request_id及審計；合法結果與參照一致 | ca_t56_cli_run_normal |
| 56-2 | 異常 | 服務中斷、輸入不符或引擎未接合 | 明確非零退出；不退回Python直接存取 | ca_t56_cli_run_invalid |
| 56-3 | 攻擊 | CLI注入實體root、mode越權或任意shell參數 | 拒絕；不啟動未核可程式 | ca_t56_cli_run_attack |
| 56-4 | 回歸 | BASELINE run的資料請求序列與resume fixture | 讀寫及狀態順序一致；dry-run不呼叫模型或提交產物 | ca_t56_cli_run_regression |

### 任務 57：接合 judge 命令的資料操作

- 做什麼：judge client依--bases選reference_execution，否則選selected_candidate，均使用服務登記的凍結target與grade操作；不直接讀寫評分檔，不改candidate，不建立虛假selection。
- 大概改哪裡：src/cli/judge_adapter.cpp；對應 tests/t57_cli_judge.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：54。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 57-1 | 正常 | 已提交選擇與受控fake judge | 正確讀候選版本並提交grade；輸出安全摘要 | ca_t57_cli_judge_normal |
| 57-2 | 異常 | selected未選擇、base未登記／未完成、judge不可用或target版本變更 | 非成功或CONFLICT；兩種目標各驗前置，不要求base有selection，不冒充0分 | ca_t57_cli_judge_invalid |
| 57-3 | 攻擊 | judge參數指向其他候選／task或要求修改產物 | 拒絕；原產物hash不變 | ca_t57_cli_judge_attack |
| 57-4 | 回歸 | BASELINE judge_bases/judge_selections授權序列 | base依可信登記可評且不需selection；selected仍先提交selection；輸出／exit語意一致 | ca_t57_cli_judge_regression |
| 57-5 | 正常 | --bases含真0分及未評分run，另有合法selected候選 | 只處理base_judged集合；None與0分開；全部有分退出0、部分未評退出2 | ca_t57_cli_judge_bases |
| 57-6 | 異常 | --bases沒有記錄、legacy缺run_dir、有run引用但產物缺失、base內容更新 | 無列才不寫報告且退出2；legacy略過；缺產物列score=None並退出2；版本衝突不回舊分 | ca_t57_cli_judge_bases_missing |

### 任務 58：接合 report 命令

- 做什麼：原生report client只取授權report DTO，輸出目的地也經服務驗證，不掃磁碟找summary或grade。
- 大概改哪裡：src/cli/report_adapter.cpp；對應 tests/t58_cli_report.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：55。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 58-1 | 正常 | 合法使用者、同一k/mode/seed的報告 | 數字與report fixture一致 | ca_t58_cli_report_normal |
| 58-2 | 異常 | 選項與run identity不一致或部分資料缺失 | 固定錯誤／明示未評分；不拼接其他批次 | ca_t58_cli_report_invalid |
| 58-3 | 攻擊 | 未授權角色輸出評分、任意輸出路徑或秘密錯誤 | 拒絕；無直接磁碟讀取fallback | ca_t58_cli_report_attack |
| 58-4 | 回歸 | BASELINE報告的成本、fallback、選擇與評分 | 穩定值一致；人類授權評分不被全域掃描誤判外洩 | ca_t58_cli_report_regression |

### 任務 59：接合 check 健康與能力查詢

- 做什麼：check只讀服務提供的安全能力與健康狀態，不返回secret、用戶路徑或未核可依賴內容。
- 大概改哪裡：src/cli/check_adapter.cpp；對應 tests/t59_cli_check.cpp。
- 難度：D2。
- 預估時間：0.5～1 個工作天。
- 前置任務：31。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 59-1 | 正常 | 健康服務與已核可支援矩陣 | 列出實際可用能力及模式 | ca_t59_cli_check_normal |
| 59-2 | 異常 | 服務不可達或某能力尚未驗證 | 標unavailable/unverified並非零退出；不寫supported | ca_t59_cli_check_invalid |
| 59-3 | 攻擊 | 查詢環境變數、憑證或其他project能力 | 不回內容；拒絕越界metadata | ca_t59_cli_check_attack |
| 59-4 | 回歸 | 固定缺依賴及正常preflight fixture | 錯誤類別一致；不因新介面隱藏必要失敗 | ca_t59_cli_check_regression |

### 任務 60：接合 setup 的受控初始化

- 做什麼：只處理已核可一般／唯讀基準資料的匯入、專案儲存初始化與能力檢查。套件下載安裝與第三方安裝器另案；本命令不能偷偷執行原版install.py。
- 大概改哪裡：src/cli/setup_adapter.cpp；對應 tests/t60_cli_setup.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：25、39、59。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 60-1 | 正常 | 核可來源manifest與新project | 建立受保護空儲存及已驗證基準快照 | ca_t60_cli_setup_normal |
| 60-2 | 異常 | 既有不同project、授權未知或套件安裝要求 | CONFLICT或UNSUPPORTED；不覆蓋／下載／安裝 | ca_t60_cli_setup_invalid |
| 60-3 | 攻擊 | 傳入任意安裝命令、網路URL、含link的匯入包 | 拒絕未授權操作；無額外程序啟動 | ca_t60_cli_setup_attack |
| 60-4 | 回歸 | 同manifest重跑setup | 結果冪等；基準來源與版本相同；原版安裝功能列為未接合而非已移植 | ca_t60_cli_setup_regression |

### 任務 61：接合獨立合成 demo

- 做什麼：demo client只使用任務12的獨立資料profile與固定fake模型；沒有憑證也能演示資料流。
- 大概改哪裡：src/cli/demo_adapter.cpp；對應 tests/t61_cli_demo.cpp。
- 難度：D2。
- 預估時間：0.5～1 個工作天。
- 前置任務：12、56。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 61-1 | 正常 | 無身份且無模型憑證的合成demo | 完成固定示範；正式服務／外網呼叫0次 | ca_t61_cli_demo_normal |
| 61-2 | 異常 | 嘗試指定正式資料或實際模型 | 拒絕；不自動切正式模式 | ca_t61_cli_demo_invalid |
| 61-3 | 攻擊 | demo參數注入project root、匯入外部資料或跨profile token | 無正式資料讀寫；外部哨兵不變 | ca_t61_cli_demo_attack |
| 61-4 | 回歸 | BASELINE demo k=1/2的合成資料流程 | 符合已固定參照；報告標demo不冒稱正式隔離實測 | ca_t61_cli_demo_regression |

### 任務 62：接合憑證使用與模型端點能力

- 做什麼：bridge只請求服務使用已核可模型端點；回受限操作能力或健康資訊，不回原始key。代理服務安裝與商業登入另案。
- 大概改哪裡：src/cli/bridge_adapter.cpp；對應 tests/t62_cli_bridge.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：15、17、59。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 62-1 | 正常 | 可信政策中已有模型目的地與憑證引用 | 服務端使用；client只見能力ID與固定狀態 | ca_t62_cli_bridge_normal |
| 62-2 | 異常 | 憑證不存在、目的地未知或未支援協定 | 明確不可用；不讀用戶環境作替代 | ca_t62_cli_bridge_invalid |
| 62-3 | 攻擊 | 要求回顯key、修改base URL至攻擊端或redirect | 拒絕；client/log/env無原始key | ca_t62_cli_bridge_attack |
| 62-4 | 回歸 | 固定合法模型端點fixture | 模型與目的地綁定不變；原版機密環境設定不暴露給runner | ca_t62_cli_bridge_regression |

### 任務 63：定義並驗證 UI client 契約

- 做什麼：交付版本化client DTO與無畫面測試client；UI外觀不在本案。UI不直接讀檔，所有結果與同身份CLI相同。
- 大概改哪裡：include/ca/ui_client.hpp；tests/ui_client_contract.cpp；docs/architecture/ui-client-v1.md；對應 tests/t63_ui_contract.cpp。
- 難度：D2。
- 預估時間：1～2 個工作天。
- 前置任務：56、57、58、59。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 63-1 | 正常 | 相同身份／版本的UI與CLI請求 | 相同資料DTO、結果碼與審計關聯 | ca_t63_ui_contract_normal |
| 63-2 | 異常 | 過期session、斷線或PENDING_COMMIT | 顯示可查詢狀態；保留operation_id，重連可更換request_id；新session先取得recovery grant，再query／resume，不新建邏輯動作 | ca_t63_ui_contract_invalid |
| 63-3 | 攻擊 | UI改role、偽造resource或從檔案選擇器傳實體path | 拒絕；無隱藏直接讀檔後門 | ca_t63_ui_contract_attack |
| 63-4 | 回歸 | v1契約固定fixture與相同合法讀寫序列 | 與CLI可見結果一致，不需人工看畫面驗收 | ca_t63_ui_contract_regression |

### 任務 64：接合 OpenCode 的受控讀取

- 做什麼：在受限OpenCode工作階段提供專用非MCP讀取工具，取得授權快照；不再複製整個context/library根，也不載入全域歷史。
- 大概改哪裡：src/runners/opencode_read.cpp；對應 tests/t64_oc_read.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：18、47、56、62、63。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 64-1 | 正常 | 真實受限執行器＋fake模型＋合成task | 能讀合法完整證據；服務有每次取資料紀錄 | ca_t64_oc_read_normal |
| 64-2 | 異常 | 執行器不支援隔離／工具契約或服務中斷 | UNSUPPORTED／失敗；不關閉權限繼續 | ca_t64_oc_read_invalid |
| 64-3 | 攻擊 | shell讀正式根、跨session資料庫、偷偷載入MCP設定 | 阻擋；其他session哨兵不可見；MCP啟動0次 | ca_t64_oc_read_attack |
| 64-4 | 回歸 | propose/compose/select/reflect的固定讀取序列 | 各phase與BASELINE視圖一致；完整library未摘要化 | ca_t64_oc_read_regression |

### 任務 65：接合 OpenCode 的受控提交

- 做什麼：OpenCode只在自己工作區產生草稿，透過專用client提交；服務驗證來源及freeze，不接受任意宿主目的地。
- 大概改哪裡：src/runners/opencode_write.cpp；對應 tests/t65_oc_write.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：36、40、46、48、64。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 65-1 | 正常 | 自己的合法候選／交付物草稿 | 服務發布一次，回版本及hash | ca_t65_oc_write_normal |
| 65-2 | 異常 | 超quota、取消、半成品或服務結果未明 | 拒絕或PENDING_COMMIT；不標完成 | ca_t65_oc_write_invalid |
| 65-3 | 攻擊 | 工作區link指向別人、覆寫judge或其他候選 | 拒絕；外部及正式舊版hash不變 | ca_t65_oc_write_attack |
| 65-4 | 回歸 | 固定原版提案／產物及重試序列 | 合法內容一致；冪等、成本與取消狀態不丟失 | ca_t65_oc_write_regression |

### 任務 66：接合 Codex 的受控讀取

- 做什麼：以核可Codex版本與受限啟動方式接合專用非MCP工具；不得沿用dangerously-bypass-approvals-and-sandbox作安全保證。
- 大概改哪裡：src/runners/codex_read.cpp；對應 tests/t66_cx_read.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：18、47、56、62、63。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 66-1 | 正常 | 真實受限執行器＋fake模型讀授權快照 | 合法資料完整；原始根不可直接開啟 | ca_t66_cx_read_normal |
| 66-2 | 異常 | 該版本無法在限制內執行或必須拿原始key | UNSUPPORTED；不能繼續正式session | ca_t66_cx_read_invalid |
| 66-3 | 攻擊 | 修改啟動參數關閉隔離、讀其他home、載入全域MCP | 啟動檢查／OS限制阻擋；MCP程序0個 | ca_t66_cx_read_attack |
| 66-4 | 回歸 | 固定Codex讀取及軌跡fixture | 合法證據語意一致；原版不安全參數不當作相容必要條件 | ca_t66_cx_read_regression |

### 任務 67：接合 Codex 的受控提交

- 做什麼：Codex產物透過服務端安全匯入與交易提交；工具的任何path輸入都只能是自己workspace的opaque物件。
- 大概改哪裡：src/runners/codex_write.cpp；對應 tests/t67_cx_write.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：36、40、46、48、66。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 67-1 | 正常 | 自己的完整草稿與有效版本 | 一次提交、正確hash、同request可查 | ca_t67_cx_write_normal |
| 67-2 | 異常 | 取消／killed rollout、過期版本或中斷提交 | 保留失敗或pending語意；不偽造完成 | ca_t67_cx_write_invalid |
| 67-3 | 攻擊 | 模型呼叫shell繞過提交、替換匯入link、寫他人候選 | OS/API拒絕；根外與他人版本不變 | ca_t67_cx_write_attack |
| 67-4 | 回歸 | BASELINE合法產物及killed rollout fixture | 成功與失敗狀態、輸出內容及重送結果一致 | ca_t67_cx_write_regression |

### 任務 68：接合 Claude CLI 改進通道

- 做什麼：只接合單次proposer/selector/reflector session的受控證據與結構回應，不另寫solver。子程序輸出由服務解析為草稿；不能跳過權限或共用歷史。
- 大概改哪裡：src/runners/claude_channel.cpp；對應 tests/t68_claude_channel.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：18、43、44、48、56、62、63。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 68-1 | 正常 | 真實受限通道＋fake模型回應 | 能讀授權視圖並回結構草稿；scope由外部服務固定 | ca_t68_claude_channel_normal |
| 68-2 | 異常 | 通道不支援限制、session錯誤、超時或回應格式壞 | 保留失敗attempts與成本；無產物假成功 | ca_t68_claude_channel_invalid |
| 68-3 | 攻擊 | dangerously-skip-permissions、任意shell、讀其他session或偽造成功 | 啟動拒絕／OS阻擋／結構驗證失敗 | ca_t68_claude_channel_attack |
| 68-4 | 回歸 | BASELINE proposer failures/session errors/retry fixture | 重試、錯誤及合法回應語意一致；不把候選指令當服務政策 | ca_t68_claude_channel_regression |

### 任務 69：驗證跨入口回應、錯誤與出口不洩漏

- 做什麼：整合所有入口的角色投影、錯誤與log檢查；同時驗證未授權不可見、授權judge/report可見，避免全域禁字誤判。
- 大概改哪裡：tests/leakage_matrix.cpp；tests/fixtures/leak-vectors.json；對應 tests/t69_leakage.cpp。
- 難度：D3。
- 預估時間：1～2 個工作天。
- 前置任務：55、63、65、67、68。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 69-1 | 正常 | 合法runner一般資料與合法judge/report評分 | 各收到允許欄位；沒有全域禁grade造成誤拒 | ca_t69_leakage_normal |
| 69-2 | 異常 | 未知身份、格式錯或原生錯誤含path/secret | 固定錯誤碼；無原文與存在性metadata外洩 | ca_t69_leakage_invalid |
| 69-3 | 攻擊 | 跨scope哨兵、編碼／切段／摘要、候選提示注入 | 未授權接收者無內容或其來源片段；政策與judge設定不變 | ca_t69_leakage_attack |
| 69-4 | 回歸 | 全部CLI/UI/channel同身份同請求 | 同授權結果；矩陣拒絕成功數0；合法視圖與BASELINE一致 | ca_t69_leakage_regression |

### 任務 70：驗證快取、暫存與執行器歷史隔離

- 做什麼：落實含身份／scope／版本的cache key、撤銷後不回傳，以及取消／失敗／重啟後的session儲存清理。不能把被占用的舊home給下一位。
- 大概改哪裡：src/session_storage.cpp；tests/session_storage.cpp；對應 tests/t70_session_storage.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：11、17、26、65、67、68。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 70-1 | 正常 | 同session重讀與新session啟動 | 只命中相符版本快取；新session看不到舊歷史 | ca_t70_session_storage_normal |
| 70-2 | 異常 | 清理失敗、程序中止或policy改版 | 舊區隔離；撤銷快取不可回傳；新session用新空間 | ca_t70_session_storage_invalid |
| 70-3 | 攻擊 | session ID碰撞、猜cache key、跨home讀取、temp連結 | 拒絕；CANARY_B不進response/log或新session | ca_t70_session_storage_attack |
| 70-4 | 回歸 | 原版complete_evidence的session資料庫隔離測試 | 每次新session初始資料庫不存在；合法本次證據仍完整 | ca_t70_session_storage_regression |
| 70-5 | 攻擊 | 新bundle重用舊模型對話ID、home、cache或子程序輸出 | 拒絕或建立全新對話與空間；若帶入舊內容必須納其完整provenance，不能清空標記 | ca_t70_session_storage_bundle |

### 任務 71：驗證模型目的地與實際網路出口

- 做什麼：用source_bundle／sealed artifact的服務端完整閉包驗payload用途、分類及目的地，再走受控出口；AI來源聲明只可補充，編碼／切段不減限制。以本機fake provider及攔截器驗實際網路；不以HTTP成功替代授權。
- 大概改哪裡：src/model_egress.cpp；tests/network_probe.cpp；對應 tests/t71_egress.cpp。
- 難度：D3。
- 預估時間：2～3 個工作天。
- 前置任務：14、17、62、69、70。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 71-1 | 正常 | 已授權分類、scope與固定模型目的地 | 服務送出精確payload；runner沒有供應商key | ca_t71_egress_normal |
| 71-2 | 異常 | 缺外傳授權、未知模型目的地、redirect或網路失敗 | 不轉送／不改目的地；固定錯誤，不回秘密 | ca_t71_egress_invalid |
| 71-3 | 攻擊 | runner直接HTTP/DNS、替代CLI代理、loopback繞道或更換URL | 被OS／受控出口阻擋；攻擊接收器收到0 bytes | ca_t71_egress_attack |
| 71-4 | 回歸 | 固定合法模型請求與同scope資料 | 模型、參數及合法內容保留；安全限制與原版網路開放差異明列 | ca_t71_egress_regression |
| 71-5 | 攻擊 | bundle有機密B，payload只標一般A、編碼切段，或下次請求換bundle | 未獲B外送授權的接收器始終0 bytes；新請求不清除來源限制，授權完整時才可送 | ca_t71_egress_source_closure |

### 任務 72：執行完整資料流程對照與故障回歸

- 做什麼：依任務4的固定fixtures重播parallel/sequential、選擇、反思、library、評分、resume及故障序列。這是資料邊界相容驗收；不得用fake engine結果宣稱完整推理引擎已移植。
- 大概改哪裡：tests/compatibility_suite.cpp；tests/fixtures/coverage.json；對應 tests/t72_compatibility.cpp。
- 難度：D3。
- 預估時間：3～5 個工作天。
- 前置任務：4、49、51、52、54、56、57、58、59、60、61、62、63、69、70、71。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 72-1 | 正常 | k=1/2、兩mode、合法階段完整序列 | 穩定資料、R/P、成本、選擇、library前綴、marker及summary逐項等於BASELINE | ca_t72_compatibility_normal |
| 72-2 | 異常 | 無候選、reflection失敗、評分None、輸入變更、requested-mode局部成功 | 與參照的失敗／恢復結果一致；無舊資料錯用 | ca_t72_compatibility_invalid |
| 72-3 | 攻擊 | 在上述流程插入跨scope、版本替換與提交中斷 | 只拒絕受影響操作；其他scope不變；無未授權讀寫 | ca_t72_compatibility_attack |
| 72-4 | 回歸 | 原版指定測試清單與新舊操作追溯表 | 每個來源行為都有已跑案例；缺任何支援組合不得寫全量相容 | ca_t72_compatibility_regression |
| 72-5 | 回歸 | 提交後回應遺失→服務重啟→新session取得grant→query/resume | 同operation_id結果及帳本計數1，舊token拒絕；讀者撤權時無結果洩漏 | ca_t72_compatibility_recovery |
| 72-6 | 回歸 | autotrigger修補→驗證→提交→反思入庫→後任務讀取→--bases/selected評分 | 修補樹及兩種評分等於原版；後任務完整來源授權才可讀，無grader回灌library | ca_t72_compatibility_provenance_base_prepare |

### 任務 73：整理契約、支援矩陣與交接證據

- 做什麼：整理已產生的介面版本、來源／授權、案例、建置、mutation、卡片、限制及未支援組合，並檢核結果交接的版本與評審證據。先產生不含後附評審回條的受審 manifest 及其 hash，機器檢查後交整合者送審；獨立評審回條另附並綁定該 hash，避免回條包含自身或等待自己完成的循環。以合成回條測試證據判斷，不把 fixture PASS 當成實際評審。Harness² 狀態寫入由既有接合者負責，本項不新增狀態引擎，也不把文件整理當成補做功能。
- 大概改哪裡：docs/architecture/controlled-access-handoff.md；docs/architecture/controlled-access-coverage.json；對應 tests/t73_handoff.cpp。
- 難度：D1。
- 預估時間：1～2 個工作天。
- 前置任務：72。
- 審核標準：

| 編號 | 類別 | 輸入 | 應有輸出 | 怎麼驗 |
| --- | --- | --- | --- | --- |
| 73-1 | 正常 | 完整可重跑的驗收receipt、同版合格獨立PASS回條；JEV有建議或未取得兩組 | 每個任務對應檔案hash、測試名稱、結果及來源；支援聲明與證據一致；兩組皆可交付已審通過證據，JEV未回覆不單獨擋件 | ca_t73_handoff_normal |
| 73-2 | 異常 | 缺測試、placeholder、未核可等級／派工、未支援入口、缺獨立評審回條或本版評審FAIL | 交付gate不通過；缺評審為待審、評審FAIL為待修；其他缺漏列明，不以機器驗收通過或JEV建議補成PASS | ca_t73_handoff_invalid |
| 73-3 | 攻擊 | 變造receipt、替換binary/fixture、把upstream功能標自行實作、作者自簽、挪用其他版本PASS或只提交JEV輸入判斷作輸出決策／狀態已完成 | hash／來源／獨立性／版本核對失敗或缺有效評審；不產生已審通過或可交付標記 | ca_t73_handoff_attack |
| 73-4 | 回歸 | 乾淨合成環境重播全部已支援案例；同版評審回條重送、狀態同步失敗後恢復及產物換版 | 證據可再現；既有Python基準及第三方檔案hash不變；重送不改評審結論，未同步不冒稱成功，換版不沿用舊PASS | ca_t73_handoff_regression |

## 舊 34 項與新任務對照

此表保留原稿編號，避免拆單後漏掉需求。新編號只以本文件的「任務 N」為準。

| 原任務 | 新任務 | 處理 |
| --- | --- | --- |
| 1 | 5、9 | 分開wire格式與可信簽發 |
| 2 | 10、11 | 分開身份驗證與到期／撤銷 |
| 3 | 5、6、7 | scope與資料分級、phase分開定義 |
| 4 | 8、10 | 檢查服務端scope與實際身份 |
| 5 | 6、14 | 四級分類與衍生來源約束 |
| 6 | 7 | 讀政策納入階段矩陣 |
| 7 | 8 | 統一讀寫authorize |
| 8 | 13、14 | 欄位投影與衍生資料分開 |
| 9 | 13、34 | 合併白名單；完整內容用串流保留 |
| 10 | 33 | 保留task單一讀取 |
| 11 | 41、42、43 | 拆source、history及pool視圖 |
| 12 | 44 | 候選匿名及呈現證據 |
| 13 | 45 | 保留selection讀取 |
| 14 | 47 | 完整library樹及前綴 |
| 15 | 7、8 | 寫政策不只剩文件表格 |
| 16 | 36 | 保留rollout提交 |
| 17 | 46 | 選擇提交及版本凍結 |
| 18 | 48、49 | 經驗提交與恢復／修剪分開 |
| 19 | 19 | 與原20合併純路徑契約 |
| 20 | 19 | 與原19合併，避免不同正規化語意 |
| 21 | 20、21 | 拆安全handle實作與可重播競態驗證 |
| 22 | 22～27 | 占用、鎖、發布、交易、恢復、重放分開 |
| 23 | 56～62 | CLI按命令拆；讀寫共用其服務端點 |
| 24 | 56～62 | 同上；不另複製第二套CLI政策 |
| 25 | 63 | UI契約加無畫面client驗收 |
| 26 | 64、66、68 | OpenCode、Codex、Claude CLI通道分開 |
| 27 | 65、67、68 | 各執行器提交獨立驗收 |
| 28 | 29 | 審計schema |
| 29 | 30、31 | 成功／拒絕紀錄與審計故障分開 |
| 30 | 29 | 審計去敏在序列化前合併處理 |
| 31 | 69 | 跨入口錯誤與輸出測試 |
| 32 | 70、71 | session儲存與模型出口分開 |
| 33 | 4、72 | 先固定參照，再做整體回歸 |
| 34 | 1、73 | 來源授權前移；最後只整理實測證據 |

原稿未明列而新增的責任，包含建置／動態檢查、無身份隔離、通道／OS／子程序邊界、rollout讀取、Tree操作、Ledger／marker／summary／grade／report；各項以具名任務為準。本輪再新增任務18（真runner早期探針）、28（交易恢復授權）、32（產物封存）、38（autotrigger）、53（base登記），不把新責任藏入文件整理。

## 第二輪編號到第三輪的遷移

第二輪68項及272個具名案例均保留對應行為；原測試名稱的語意後綴不變，只依新任務編號調整 tNN。前兩稿均未通過、沒有已接受的案例baseline，因此本次重編號不能被當成日後刪除既有測試的許可。

| 第二輪任務 | 第三輪任務 | 方式 |
| --- | --- | --- |
| 1～17 | 1～17 | 原編號不變 |
| 18～26 | 19～27 | 增加1 |
| 27～29 | 29～31 | 增加2 |
| 30～34 | 33～37 | 增加3 |
| 35～48 | 39～52 | 增加4 |
| 49～68 | 54～73 | 增加5 |

新增任務為18、28、32、38、53。原有案例與新名稱的映射由上述區間及不變後綴唯一決定；新增案例另列在各表。機器檢查須確認272個舊後綴均有且僅有一個對應，不以總數增加掩蓋案例刪除。

## 洩漏與故障威脅追溯

| 威脅／故障 | 防護與驗收任務 | 明確通過條件 |
| --- | --- | --- |
| 偽造身份、role、phase、token重放 | 7～12、15 | 未授權資料開啟0次；scope不可擴大 |
| 直接讀磁碟、子程序、繼承handle | 16、17、64～68 | 真實受限程序的OS探針拒絕；不是只有mock拒絕 |
| 跨project/task/run/mode/domain/candidate | 8、34～49、69 | 未授權哨兵在全部輸出面不可見；他人版本不變 |
| grader污染propose/select/reflect/library | 7、14、43、44、48、54、69 | 改進視圖沒有評分來源；judge設定不受候選正文修改 |
| 極機密、未分類、唯讀原件被改 | 6、8、14、40 | 極機密內容不開；未分類拒絕；唯讀hash不變 |
| 摘要、錯誤、來源路徑、候選對照外洩 | 13、14、29、44、69 | DTO允許清單與來源約束皆成立；不能只比字串 |
| 路徑別名、ADS、裝置、硬連結、TOCTOU | 19～21 | 每向量及屏障案例通過；根外讀寫／刪除0次 |
| 檔案占用、雙寫、程序死亡、磁碟滿 | 22～27、52 | 有界等待；完整舊／新代；無遺失mode、無半份marker |
| 審計丟失、竄改、容量耗盡 | 29～31 | 業務成功可對帳；故障時無新正式操作；不無界累積 |
| 舊快取、session DB、暫存跨人使用 | 11、17、70 | 撤銷後不回傳；新session無舊資料；占用區保持隔離 |
| 雲端、DNS、代理或redirect繞過 | 62、71 | 無授權接收器收到0 bytes；供應商key不進runner |
| 偽造測試、移除案例、停用檢查器 | 1～4、73 | 固定來源、案例清單、binary hash與負向探針相符 |

## 派工順序與估計依據

只允許一位實作工人依前置條件推進，不因本表有多個可開始項就平行開工。審查由整合窗另行分發。單一任務四類案例及共同門檻通過後，才能把結果交給下一個任務。

| 階段 | 任務 | 出口 |
| --- | --- | --- |
| G0 建置與參照 | 1～4 | 固定來源、合法工具鏈、可用檢查器及獨立參照；不得宣稱正式資料安全 |
| G1 安全基礎 | 5～32 | 身份／來源集合／OS隔離／三runner早期探針／安全儲存／恢復授權／封存／審計全部通過；尚只用合成資料 |
| G2 資料操作 | 33～55 | 各資料操作與原版參照一致；prepare／base登記責任完整；角色與scope測試全過 |
| G3 入口接合 | 56～68 | 每個CLI、client、執行器各自留功能及隔離證據；未驗證組合不能標supported |
| G4 整體驗收 | 69～73 | 外洩、出口、恢復與相容全過；產出可重播receipt及限制 |

每項 dependencies 是硬條件，不能只依上述範圍放行。接正式資料還須 G4 全通過、整合窗核驗實際model/工人等級、老闆所需開工／放行紀錄及目的地授權；G1通過本身不授權使用真實機密資料。

預估使用核可且可用的工具鏈／解析器，並假設指定runner版本可在限制內執行。若任務1發現缺依賴、任務18證明必要runner無法在隔離／非MCP／代持憑證限制內運作、或需要另寫完整引擎／安裝器，先停在G1出口前重新估價與送審，不把額外工程塞進原數字。D4代表需證明Windows安全邊界的高不確定工作；D1僅整理既有證據。中間等級依單一純邏輯、持久化、跨程序整合區分。

| 階段 | 單工預估工作天 |
| --- | --- |
| G0 | 8～13 |
| G1 | 46.5～80 |
| G2 | 29～52 |
| G3 | 18～30 |
| G4 | 9～15 |
| 全案 | 110.5～190 |

本數字是完整資料邊界方案的送審範圍，不是老闆已接受的工期。若要減少第一階段，只能明列縮小的支援矩陣及功能，不能刪除已選範圍的安全測試。功能案例與故障案例的撰寫時間已含各任務，獨立審查與等待另列、不隱藏。

## 共同驗收（每個任務都跑）

本節命令是任務2要建立的固定入口，路徑尚不存在不算執行成功。任務2包含ca_gate的案例／receipt核對與受控突變執行入口；一次只執行一個mutant，不修改正式來源及固定參照。若實作超過五檔或十二驗收列，需按本文件規則先拆單再更新計畫。

任務1是基準資料與CMake檢查腳本，bootstrap時以具名 CASE 直接跑 tools/baseline_checks.cmake；不虛報尚不存在的C++建置／asan結果。任務2、3建成後補跑任務1～3的共同驗收，G0未補齊不得進G1。此例外只為工具尚未建立，不適用後續業務任務。

命令工作目錄：目前 GitLab 倉庫根目錄下的 native/controlled_access/；本機為 D:/workspace/Haniess2/Harness-gitlab/native/controlled_access/。以下都是將由本計畫建立的介面，這次文件修訂不執行它們。

### 1. 一般、ASan、記憶體及 handle 模式

~~~powershell
cmake --preset ca-debug
cmake --build --preset ca-debug
ctest --preset ca-debug --output-on-failure --no-tests=error
cmake --preset ca-asan
cmake --build --preset ca-asan
ctest --preset ca-asan --output-on-failure --no-tests=error
cmake --preset ca-leak
cmake --build --preset ca-leak
ctest --preset ca-leak --output-on-failure --no-tests=error
~~~

preset明訂Windows x64、C++20、核可工具鏈版本及 out/<preset>/bin 輸出位置。ca-asan產物須包含真實AddressSanitizer插樁及越界負向探針；ca-leak採CRT debug heap與受控heap/handle追蹤，驗證故意洩漏能被抓到。不能把「開了Debug」或「ASan沒有報錯」當成全域洩漏檢查已啟用。外部配置器未被追蹤時，列明範圍並補其專用探針。

### 2. 案例名稱、數量與結果不能偷減

~~~powershell
.\out\ca-debug\bin\ca_gate.exe verify --plan ..\..\docs\task-1.4-controlled-access-interface-plan-final.md --receipts out\receipts --baseline out\accepted-case-baseline.json
~~~

ca_gate核對本計畫具名表格、CTest實際註冊、JUnit/結果receipt及前次已接受的案例集合。baseline由整合窗在受保護驗收流程提供並核驗hash，工人不能自行重設。初次baseline由核准計畫建立，不從待測產物自行宣告。

逐任務驗收只要求該任務及已完成前置的案例，但未實作項仍列pending；最終本文件共73項任務、321個具名案例必須全存在且執行（各任務至少四類，新增細項不以一個名稱替代），參數化向量另計、不以一個代表全部。新增案例總數及既有名稱集合不得少於前次接受值；缺漏、skip、disabled、無測試或沒有結果檔都FAIL。白名單中的時間等非比較欄位不能包含成本、狀態、scope或內容。

### 3. 受控突變

~~~powershell
.\out\ca-debug\bin\ca_gate.exe mutate --catalog tests\mutants.json --preset ca-debug --receipts out\receipts\mutants
~~~

tests/mutants.json由任務2建立執行框架，各業務任務加入自己的變異點。至少包括：default-deny改allow、略過scope／到期／唯讀、投影多放一欄、略過reparse檢查、移除鎖、略過expected_version、marker提前發布、審計失敗仍放行、cache省略policy_version、grade None改0、library跨domain、省略input失效、恢復時省略grant／重記operation、採AI來源清單縮小bundle、base冒充selected、略過prepare或提交原草稿。

每個mutant只改一個實際生產判斷，必須能編譯並被指定測試殺死；編譯失敗不是測試殺死。必殺清單存活數必須0。等價突變不能由工人悄悄排除，須留下理由由整合窗驗收。只在合成沙箱、獨立build目錄及固定fixture上執行；禁止對正式資料跑mutant。任務1純清單以故意錯hash／缺欄為資料突變，其他不適用項須有明列理由。

### 4. 權限、路徑、儲存與洩漏

~~~powershell
ctest --preset ca-debug -L security --output-on-failure --no-tests=error
ctest --preset ca-debug -L compatibility --output-on-failure --no-tests=error
.\out\ca-debug\bin\ca_gate.exe evidence --receipts out\receipts --require-instrumentation --require-mutations
~~~

安全測試檢查授權矩陣與實際OS拒絕；服務層mock不替代runner探針。競態測試以屏障固定插入點；中斷測試覆蓋意圖、資料、flush、manifest、審計及回應階段。允許的成本／狀態差異列入契約，不以模糊的「大致相同」放行。一般工具缺權限建立攻擊fixture時記blocked，不能skip後當PASS。

receipt至少保存：plan hash、source commit/hash、build flags、compiler/runtime版本、平台、case list及各結果、fixture hash、mutation對照、instrumentation負向探針、輸出artifact hash、支援／不支援組合。不得保存真實secret、token、機密prompt或評分原文。

### 5. 卡片與框架紀錄

結果卡片五段及第一行依老闆範本；格式驗收名稱為 aw_report_card。實際呼叫由已核准的框架入口提供，缺入口回條只能標記該次狀態同步未完成，不能捏造成功。派工、階段驗收、重做、評審及交接均留下實際負責者、版本、證據與理由；JEV只對輸入提供分析，無記錄／狀態／進度寫入權及輸出決策權；其意見由整合者另欄保存，未取得意見或decision id不等於評審失敗，也不是本次提交／推送的附加核准關卡。Harness²依有效證據更新狀態；最終成果仍交獨立評審。本案不修改全域框架規則或另造框架入口。

## 放行限制

1. 實作依據必須是不同作者、合格獨立評審已核可的計畫版本；第三輪通過紀錄不能自動涵蓋後續修訂。本次只授權計畫修訂與推送，不代表程式開工。
2. 工人等級與預估難度可由JEV提供建議，整合者依老闆現行規定核對資格並形成可追溯派工紀錄；派工稿需由老闆確認的部分照辦。計畫作者不能自行把估計當正式派工；缺JEV建議不能被寫成缺少評審核准。
3. 某任務前置未過，不能接真實服務或磁碟。某支援組合的真實執行器隔離未過，該組合不能標Windows受控支援。
4. G4機器驗收、子計畫成果的獨立評審及必要放行均通過，才可宣稱功能可交付；JEV建議及Harness²的狀態更新不能替代其中任何一項。資料介面相容不代表完整Harness²引擎、安裝器或benchmark已移植。
5. 結論只寫「已通過列明威脅與支援矩陣的測試」，不寫「永不外洩」。
6. 子計畫完成、必要驗收與獨立評審通過且無未解疑慮後，依現行規範提交本機Git。本次是文件修訂，完成文件檢查及本版獨立複核後提交；老闆已明示授權推送至既定GitLab develop的docs/。提交與推送紀錄各自留存，不推導功能已驗收或已開工，不另要求JEV核准號。
7. main、刪遠端及改全域規則仍需老闆本次明確授權；本輪未取得這些授權。後續推送仍需各次授權，本文件只記錄本次已收到的推送指令。

## 審查

| 項目 | 可追溯狀態 |
| --- | --- |
| 整合分發來源 | 整合任務 01a22eda-74dd-71b0-8f7d-15ceee8c1430；由該任務分發獨立評審，不由作者自簽 |
| 第一輪 | 本對話Codex審查，結論FAIL；後依老闆授權改稿而成為作者 |
| 第二輪 | /root/independent_plan_review_round2唯讀獨審，結論FAIL；四項根因及附帶意見已於第三輪處理 |
| 第三輪全文 | 同一獨立評審完整閱讀1618行，內容PASS；受審SHA256為ECE939293962841CE2A6216BCC45894710A1C61056980297612AF1BEB8EAE192 |
| 第三輪最後差異複核 | 兩處措辭統一後再次PASS；審前後SHA256均為B8D77FFED7F7840C9210F6EB44B3A74098C44BEDA5161E4CE80A2AC863028B7A，原全文PASS仍成立 |
| 已推送基準 | GitLab gaujei/Harness develop提交5d4add2b142b1949dd17ef167e2ea49b034760f9；docs/task-1.4-controlled-access-interface-plan-final.md；遠端讀回SHA256與上述最後差異版本一致 |
| 本輪修訂作者 | 本對話Codex；依老闆「把計畫書寫好，推。」修訂角色分工及相關證據文字，不得自簽本輪評審 |
| 本輪評審範圍 | 與上述已推送基準比較差異，並核對全稿角色、驗收、狀態與路徑一致；安全及資料邊界維持既有已審設計 |
| 本輪結論的查核方式 | 整合任務分發不同作者的合格獨立評審；以其回條的受審SHA256核對本稿。提交訊息保存評審身份、PASS／FAIL、受審hash與檢查結果；無相符回條不得視為已通過 |
| 模型設定證據 | 原分發及reviewer建立紀錄為gpt-6-astra／ultra；這是設定證據，不冒稱已有獨立模型執行遙測 |
| JEV建議狀態 | 尚無本案可引用的JEV建議／decision id。只表示輔助意見未取得，不否定既有獨立評審，也不阻擋本次已授權的計畫修訂與推送 |
| 實作與狀態接合 | 本次只有計畫與評審證據；未實作原生模組、未執行其功能測試、未取得真實Harness²狀態接合回條。不得宣稱功能完成或狀態同步完成 |
| CI狀態 | 已推送基準沒有pipeline；當時倉庫無CI設定且Auto DevOps關閉。後續每次推送另查實際結果，不能把無CI寫成CI通過 |

評審範圍是整份計畫：邊界是否完整、原版合法資料是否保留、是否仍需拆單或縮小範圍、每項驗收是否可機器執行、依賴與估計是否可接受。角色分工修訂亦須檢查JEV只分析輸入、對記錄／狀態／進度唯讀且不得決定輸出，Harness²只依有效證據更新狀態，結果仍由獨立評審作結論。評審對格式、操作或安全方案有疑慮，先退回修訂，不先上工再補。

送審附件包含本稿hash、變更對照、任務／案例／依賴機器檢查、模型設定與獨立性證據及正式分發訊息；JEV建議有則附，無則照實註記，不捏造號碼。實作後，各原子任務先按核准計畫由機器驗收；子計畫成果及證據整理完成後交獨立評審，Harness²依該版本結論更新狀態。機器驗收失敗且修不完時，另由框架派AI找根因；不擅自增加每個原子任務都重新找AI審程式的流程。

## 第一輪意見的修正對照

| 第一輪阻擋 | 本輪保留／更新位置 | 複審要核對 |
| --- | --- | --- |
| 缺獨立任務與具名驗收 | 原子任務1～73、共同驗收 | 連號、四欄、時間、依賴、321具名案例及四類覆蓋 |
| 只畫介面、無實際隔離 | 信任邊界、任務15～17、64～68 | OS身份與直接讀檔／子程序探針 |
| 無身份與token生命週期不明 | 請求契約、任務9～12 | 無身份正式拒絕、到期／撤銷／epoch |
| 分級不符四級、grade掃描矛盾 | 四級分類、階段矩陣、任務6～8、14、54、69 | 極機密與唯讀；授權judge可見、改進者不可見 |
| 原版完整library/source/pool被削弱 | 功能追溯、任務34、42～49、72 | 完整樹、來源、歷史、組合、反思與前綴 |
| Windows只有風險清單 | Windows契約、任務19～27 | 連結／競態／鎖／多檔／中斷／重放 |
| 審計／快取／出口缺口 | 任務29～31、69～71 | 故障拒絕、session清理及實際出口攔截 |
| 任務過大、工期無前提 | 舊新對照、派工順序與估計 | 硬依賴、單工、範圍縮減及重估條件 |
| 不用MCP仍有舊提示 | 範圍外、任務64、66、68 | 新提示／設定／啟動路徑不註冊MCP；唯讀原版保持 |
| 不可機器驗收 | 每項四類表、共同命令、receipt規格 | 新工具建成前不偽報執行；測試不存在／skip即FAIL |

## 第二輪意見的修正對照

| 第二輪問題 | 本輪修正位置 | 複審要核對 |
| --- | --- | --- |
| 重啟使session失效卻要求跨session重送 | 持久交易契約、任務27、28、72 | operation與session分離、可信grant、begin回應遺失、撤權、併發、成本一次 |
| AI漏報已讀來源且可任意改寫 | 固定來源集合、任務14、32、47、48、70、71 | 整個bundle保守繼承、傳遞閉包、穩定封存、cache/child/並行讀、歷史來源授權 |
| --bases被selected-only政策阻擋 | 目標矩陣、任務53、54、55、57 | base可信登記、無需selection、凍結版本、None/0、未完成／legacy及報告 |
| autotrigger無責任人與輸出驗收 | prepare/validate/commit契約、任務38、39、40 | 原版修補內容／清單、cap略過、Unicode計數、冪等、只提交已驗證修補輸出 |
| LIMIT_EXCEEDED與INVALID_REQUEST矛盾 | wire契約、任務5 | 大小/深度/集合超限一致LIMIT_EXCEEDED；結構錯INVALID_REQUEST |
| runner可行性太晚確認 | 任務18、G1出口、後續runner前置 | 真實固定版本先驗證非MCP與受控憑證；不可行即停，不到後期才默默縮範圍 |

## 技術參考與來源限制

- 老闆規定：D:/workspace/AgentContinuity/git/docs/worker/老闆規定總表.md。
- 卡片範本：D:/workspace/AgentContinuity/git/docs/worker/範本-老闆卡片報告.md。
- 原版來源：以上固定commit及逐項追溯表；原版內容只作唯讀參照，不把上游功能算自行實作。
- Windows檔案權限：https://learn.microsoft.com/en-us/windows/win32/fileio/file-security-and-access-rights
- Named pipe權限：https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights
- 路徑命名：https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file
- 硬連結與junction：https://learn.microsoft.com/en-us/windows/win32/fileio/hard-links-and-junctions
- ReplaceFileW：https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew
- LockFileEx：https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex

技術文件只是API行為依據，不代表任何第三方程式、模型、資料或依賴的授權核准。任務1須分別核對來源、版本、授權、維護與安全影響；不能靠改寫語言繞過原授權。

## 交件

只提交本案新增原生模組與核准文件；Python基準、既有測試及第三方來源保持唯讀。可重用模組留下用途、介面版本、來源、授權、scope限制與測試證據；未驗證不標可交付，也不隨模組轉移原專案資料或權限。

本次交件是角色分工一致的計畫、文件結構檢查與對應版本的獨立評審證據。第三輪已通過並推送，詳見「審查」的固定版本紀錄；本輪僅在新稿獨立複核通過後提交及推送，實際commit、遠端hash與CI結果另留回報。沒有實作上述程式，也沒有把尚不存在的功能測試、JEV建議或Harness²狀態同步寫成已完成。二審送審hash為D9AF67DFAA80359B602672073D5627503C47E65052079D4C79DBF1959B1BE684，歷次評審均保留歷史，不將舊FAIL或舊待審狀態冒充現行結論。

# WIN-H2-SKILLS-001｜Windows GitHub／GitLab skills 相容、隔離與權限驗收

狀態：候選，待獨立審查。基準 SHA 82d3ae54dd94b4af1e4f807333da117adf22bad5。

回到[Harness² 主計畫](../主計畫.md)。本子計畫落實共用主計畫的 Windows 對應任務；來源核定、版本釘選、唯讀優先、逐項核准、審查紀錄和失敗即停止等契約以共用計畫為準。

本能力適用 Windows，因 `win/` 是本專案的受支援 Python 平台。平台差異是 Windows 路徑及 PowerShell 執行方式、NTFS ACL 與 Windows 憑證保護；本計畫不授予 connector 帳號權限，不匯入未核定來源，也不啟用外部寫入。外部 skills 或 connector 輸出不得修改本專案參數或取代本機獨立審查。

## 與 WIN-SYNC-18、COM-MESH-SKILL-004 的關係（2026-12-26，整合窗對齊結論，經轉述）

本節只記整合窗的對齊結論與依據（第 2 點另記 Windows 窗已提交的改寫），不是老闆裁定；兩套契約的關係仍待整合窗在開工前裁定。

1. **兩者是不同的契約家族，整合窗認為不衝突：** multi-agent-mesh 的 `COM-MESH-SKILL-004`（與其 Windows 規格 `WIN-MESH-SKILL-001`）屬 mesh；本檔與 `COM-H2-SKILLS-001` 屬 Harness² 自己的 skills 匯入、隔離審查與最小權限。
2. **WIN-SYNC-18 的改寫（Windows 窗已於 2026-12-26 完成，提交 `1ce963a`、`ece8c19`）：** `win/docs/開發計畫書.md` 的 WIN-SYNC-18 一列（改寫時在第 89 行；行號會漂移，以任務 ID 為準）現寫「現況未實作」，並註明「這不是永久不適用」，並交叉引用本檔，以及「W1～W8」的出處：multi-agent-mesh 倉庫的 `docs/驗收/WIN-MESH-SKILL-001-驗收草案.md`（Windows 窗自述核對：93 行，SHA-256 相符；轉達 ID `MESH-WIN-W1W8-FULL-20261225-01`；Mac 窗未核對該檔；該規格為草案，未審、NOT_RUN）。W1～W8 定義不在 `win/docs/開發計畫書.md` 內。本窗不改 `win/`。
3. **邊界句的範圍：** WIN-SYNC-18 邊界句所指的「skill 安裝或核准」，整合窗視同包含本檔的 WIN-H2-SKILL-002（匯入）與 WIN-H2-PERM-001（最小權限與逐項核准）；這兩項開工須老闆授權。
4. **仍待整合窗裁定：** 兩套契約（COM-MESH-SKILL-* 與 COM-H2-SKILL(S)-*）是否有共用的驗收項、本檔是否要引用 W1～W8，在開工前由整合窗裁定；裁定前，這兩項不得以本檔現有驗收條件視為已滿足邊界句。

## WIN-H2-SKILL-001｜核實 Windows 相容條件

- 目標：核實共用核定版本在 Windows 的執行、安裝和路徑相容條件。
- 依賴：COM-H2-SKILL-001 通過。
- 改動範圍：Windows 相容性清單及 `win/` 驗收規格。
- 驗收：記錄 PowerShell 版本需求、路徑處理、執行政策、來源完整性和已知限制；不能安全執行的項目明確列阻擋，未核定來源不得匯入。
- 工作／驗證／審查：未開始／NOT_RUN／未送審。
- 基準 SHA：82d3ae54dd94b4af1e4f807333da117adf22bad5。
- 證據：尚無。
- 下一步：對照共用核定清單檢查 Windows 相容性。

## WIN-H2-SKILL-002｜匯入並釘選 Windows 核定版本

- 目標：在 `win/` 匯入已通過共用核定且符合 Windows 相容條件的 skills。
- 依賴：COM-H2-SKILL-002、WIN-H2-SKILL-001 通過。
- 改動範圍：核定 skill 目錄和 Windows 來源清單。
- 驗收：逐檔可與核定版本比對；來源、commit 和授權完整；PowerShell 不以未受信任的路徑或 shell 字串執行；不含 token 或個資。
- 工作／驗證／審查：未開始／NOT_RUN／未送審。
- 基準 SHA：82d3ae54dd94b4af1e4f807333da117adf22bad5。
- 證據：尚無。
- 下一步：等待共用核定及 Windows 相容檢查通過。

## WIN-H2-REVIEW-001｜Windows 唯讀隔離審查

- 目標：驗證 Windows 審查者無法寫入被審查的來源工作樹。
- 依賴：COM-H2-REVIEW-001、WIN-H2-SKILL-001 通過。
- 改動範圍：Windows 審查隔離規格及本機驗收。
- 驗收：以獨立審查身分和乾淨基準讀取完整差異；NTFS ACL 拒絕來源工作樹寫入；測試 junction／重解析點越界寫入會被拒絕；失敗即停止；記錄審查者、基準 SHA、輸入輸出、結果與時間。
- 工作／驗證／審查：未開始／NOT_RUN／未送審。
- 基準 SHA：82d3ae54dd94b4af1e4f807333da117adf22bad5。
- 證據：尚無。
- 下一步：核定 Windows 帳號及 ACL 隔離方式。

## WIN-H2-PERM-001｜Windows 最小權限與憑證隔離

- 目標：驗證 Windows 上的唯讀預設、逐項核准和憑證隔離。
- 依賴：COM-H2-PERM-001、WIN-H2-SKILL-001 通過。
- 改動範圍：Windows 權限對照、負向驗收及操作文件。
- 驗收：映射共用權限矩陣至 Windows 執行身分；未授權寫入、合併、刪除及 secrets 存取均拒絕；憑證不得進 prompt、PowerShell transcript、測試輸出或一般日誌；高影響操作須逐項核准。
- 工作／驗證／審查：未開始／NOT_RUN／未送審。
- 基準 SHA：82d3ae54dd94b4af1e4f807333da117adf22bad5。
- 證據：尚無。
- 下一步：核實各操作所需權限與 Windows 憑證保護方式。

## WIN-H2-CI-001｜Windows 本機檢查入口

- 目標：提供 Windows 上可重現的匯入、隔離和權限檢查命令。
- 依賴：WIN-H2-SKILL-002、WIN-H2-REVIEW-001、WIN-H2-PERM-001 通過。
- 改動範圍：Windows 檢查腳本及操作文件。
- 驗收：無帳號憑證也可執行；來源漂移、授權缺項、權限擴張、越界寫入或審查失敗均回傳非零；命令在乾淨 Windows 環境可重現，輸出記錄基準 SHA。
- 工作／驗證／審查：未開始／NOT_RUN／未送審。
- 基準 SHA：82d3ae54dd94b4af1e4f807333da117adf22bad5。
- 證據：尚無。
- 下一步：核實現有 Windows 測試環境後定義入口。

本子計畫所有任務均尚未派工、驗證或審查。

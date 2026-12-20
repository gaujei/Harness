# 工單 mac-h2-claude-cli-backend

- 目標：macOS 的 proposer 加上 claude_cli 後端（由 win 版移植），只用訂閱登入，測試只用假 claude。
- 完成條件：全套測試通過；Codex 審查無阻擋。
- 允許改的路徑：macOS/harness2/core/proposer.py、spec.py；macOS/tests/test_core_proposer.py、test_core_spec.py、fixtures/fake_claude.py；README。
- 級別 L3；打算交給：Codex gpt-6.2-sol（對照表 = mid）。
- 詢問 JEV：2026-12-21 失敗（本機失敗代碼 2，倉庫沒有規則檔，需 --rules）。照原本方式派工，未當作已詢問。（補問：這張是先派工、後補問。）
- 嘗試：第 1 次 Codex 寫成，全套 1115 通過；第 1 次 Codex 審有 5 個阻擋（2 個正確性、3 個安全核心待老闆決定）。尚無定論，不回報。

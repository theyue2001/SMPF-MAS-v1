# 模擬決定的事前原則：build5（引擎 0.20.4，快速路徑）

2026-11-30 17:22（開跑前登記）｜DEVELOPMENT｜決定者：Claude Code（套件外操作工作階段），`simulated_researcher`、`claude_code_transcription`，逐字引用 `AUTHORIZATION_QUOTE.txt`。模擬決定不是任何人的決定。

**目的**：取得 G3 之後的實跑證據（Step 10 共識、G3 語意 QC、G4、強制安全覆核等待、發布狀態、匯出與 X05），並實測 0.20.1–0.20.4 的修正。第一、二階段的語意與 R04 範圍證據已在 build4 取得，這裡不重複深究。

| 情況 | 模擬決定 |
|---|---|
| 不可豁免議題（例如 R06 判不出核心、R05 重大未決） | `request_revision`，以 `--issue-ids` 點名，指向案例 background_scope 釐清，不給答案 |
| 只剩可豁免議題 | 立即 `accept`，理由列出未解決限制 |
| Step 5／Step 10 等待 | `consensus-simulate --seed 5201`／`--seed 5202`，再 `consensus-import`（從 r3int 以同一 commit 的引擎執行；0.20.4 起使用 run 記錄的稽核鏡像） |
| 強制安全／隱私／無障礙／法規覆核 | **不做**，記錄等待狀態與發布結果 |
| 研究者停止 | 不做 |

每次決定後 `release-run`。

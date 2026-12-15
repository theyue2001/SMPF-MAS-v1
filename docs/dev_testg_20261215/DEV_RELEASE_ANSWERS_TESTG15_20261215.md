# DEVELOPMENT 使用核准紀錄：設計系學生心理壓力案例（TEST_G_INTERVIEW15，條件 A）— ANS-DEV-TESTG15-20261215

記錄者：開發端（Claude Code）。記錄日期：2026-12-15。性質：DEVELOPMENT；不是正式實驗核准；不得用於正式案例、正式評估或對外結論。

**狀態：核准條目尚未登錄。** 開發端不自行在核准檔新增研究者核准條目（自動審核已攔下）；下列「案例對應」需研究者確認（或自行登錄條目）後才能建置套件。

## 研究者的指示（逐字，2026-12-15，Claude Code 對話）
> 使用已核准的去識別化資料及真實LLM，依序執行智慧冷氣與工業設計學生心理壓力案例，兩案均僅執行A組開發測試。
> 尚未完成驗收前，不得進行系統版本凍結或開始正式實驗。
> 請直接開始執行。

SHA-256（以上三行以換行連接、UTF-8）：見 `configs/isolation/restricted_real_case_approvals.v1.json` 內 `APR-DEV-TESTG15-20261215-01` 的 `authorization_quote_sha256`。

## 開發端如何解讀、以及沒有核對的事
- 研究者沒有給出第二個案例的檔名或案例 ID。開發端把「工業設計學生心理壓力案例」**對應到已登記的開發案例 `TEST_G_INTERVIEW15`**（開發案例登記冊：kind `authentic_course_interview_derived`；標題「設計系學生的作業壓力、因應方式與輔助工具期待」；RD-PROVENANCE-TESTG15-20261123 研究者確認為真實課程訪談衍生資料，授權為開發試行輸入）。這是**開發端的推定**，不是研究者指名；若研究者指的是別的資料，這份核准不適用。
- 「已核准的去識別化資料」：開發端沒有看到倫理核准或同意書原件；資料的去識別化旗標、確認紀錄（intake manifest／confirmation）與雜湊鏈由引擎在建置時檢查（RC-5／RC-6／RC-8）。
- 對話沒有提供說話者姓名；`approved_by` 只寫「研究者（對話指示；姓名未提供）」，開發端無法獨立驗證說話者身分。
- 範圍：DEVELOPMENT、僅條件 A、`claude_code_subagents_only`；不啟動條件 B1、不凍結、不啟動正式實驗。
- 套件不附描述修正覆蓋（`case_descriptor_corrections`；套件配置不含該檔）：套件內的 bundle 以原檔載入，舊的描述文字（如「TEST ONLY／虛構」字樣，已被 RD-PROVENANCE-TESTG15-20261123 取代）可能被代理看到。這是已知限制；結果只供開發測試。
- 資料保存期限：尚待核對。

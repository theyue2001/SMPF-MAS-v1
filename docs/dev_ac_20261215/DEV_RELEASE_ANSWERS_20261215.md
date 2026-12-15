# DEVELOPMENT 使用核准紀錄：AI 智慧冷氣案例（條件 A）— ANS-DEV-AC-20261215

記錄者：開發端（Claude Code）。記錄日期：2026-12-15。性質：DEVELOPMENT；不是正式實驗核准；不得用於正式案例、正式評估或對外結論。

## 研究者的指示（逐字，2026-12-15，Claude Code 對話）
> Use the attached ZIP file, "20261120第二輪測試案例＿AI 智慧冷氣使用需求研究－第一組.zip", as the designated input source for this development test.
> Execute only the AI Smart Air Conditioner case under Condition A (Single LLM).
> Use real LLM calls for analytical tasks and deterministic programs for numerical calculations.

SHA-256（以上三行以換行連接、UTF-8）：`3b29f1872aa99f16ffd3594aa0385807d47ffbcf87dce265dcb6d2eb2828b56c`

同一則指示另規定：不啟動第二個案例、不修改條件 B 的架構、不凍結系統、不啟動任何正式實驗。

## 開發端如何解讀、以及沒有核對的事
- 把上面的指示當作「用這份 ZIP 的資料，在 DEVELOPMENT 模式、只跑條件 A、經 Claude Code 子代理處理」的使用核准（範圍：DEVELOPMENT、條件 A、`claude_code_subagents_only`）。
- 對話沒有提供說話者姓名；`approved_by` 只寫「研究者（對話指示；姓名未提供）」。開發端無法獨立驗證說話者身分。
- 開發端沒有看到倫理核准、受訪者同意書原件，也沒有檢視帳號的模型訓練設定。表單第 8 項是研究團隊的自述（已取得使用權限、已去識別化），不是開發端驗證的事實。
- 圖片中受訪者的姓名／暱稱未轉錄；年齡只留在表單『研究對象』欄的原文中。
- 這份資料與先前登記的 DEV2_AC_INTERVIEW8 可能是同一批受訪資料（ZIP 日期 2026-11-20）。本次依指示不讀取、不比對舊檔。
- 資料保存期限：尚待核對。

## Addendum 2026-12-15 (case id renamed after the first run failed)

The first A run (package ISO-DEV3-AC-RA2-20261215, run RUN-20261215T011504-a4cf3b) ended with status `failed` at
`stage1_selfcheck`: the engine's external-transfer guard blocked the self-check packet ("possible identifiers:
long_digit_sequence"). Cause: the case id `DEV3_AC_INTERVIEW8_ZIP20261120` carried an 8-digit run and every agent output
repeats `case_id`, so the stage output inside the self-check packet matched the identifier pattern. No evidence text was
involved. The failed run and its package are kept unchanged as evidence and are not continued.

Correction: the case id was renamed to `DEV3_AC_INTERVIEW8_ZIPR2` (no digit run). The evidence content is unchanged (69
items, same normalized-text hashes); the input hash changed because it covers the case id. Case file SHA-256 is now
8f542eeea631e8a921b539ade16aad0e75b54b294530aa6eb437b4d31b7dcf0c, input hash
5587272c89c59e1bce79fec542190e00bad26a8d6e5c507bfe8cf7445aff0246. The approval entry, the development-case registry and
the test were updated accordingly. A second package (build id ISO-DEV3-AC-RA2-20261215B) and a second run follow; this is a
fix of an input defect, not a rerun to obtain a success.

# build12c 終止紀錄（RD-R3-B12C-TERM-20261203）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜引擎 0.26.2、規則 R3-CANDIDATE-RULES-v1（都沒有改）

**結果：** 這是開發 run 的終止結果，**不是 G2 通過**。研究者以 W-8 (b) 正式終止 build12c，以 W-9 (b) 不延長修訂預算。研究者的話逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD12C_TERMINATION_V2_DECISIONS_VERBATIM_20261203.txt`。事前登記為補充登記 5（commit daca1bd）。

## 1. 兩個條件的最終狀態

| | A（單一 LLM） | B1（完整 MAS） |
|---|---|---|
| run | `RUN-20261202T083114-134667` | `RUN-20261202T085404-669925` |
| 終止方式 | 依規則停止：`d04_budget`，第二階段第 2 輪自我修訂（2026-12-02）。這次**不寫入任何狀態** | 研究者停止：`r3-stop --reason researcher_stop`（2026-12-03 02:43 UTC），以研究者名義轉錄，不是模擬 |
| 停止位置 | stage2_selfcheck | G2。請求 `REQ-G2-20261203T022954-6d8716` **不作決定** |
| 合法階段 | stage1 | stage1（G1 核准）；**G2 沒有核准** |
| 發布狀態 | partial，名次不可發布 | partial，名次不可發布 |
| 部分匯出 | `A_partial_export/`，X05-1FBD1D52B042 | `B1_partial_export/`，X05-7645ED910C33 |
| 匯出檢查 | pass | pass |

## 2. 保留下來的未解決內容（B1，G2 v6，59 項；全部未改）

- **C-10c 具名確認（7 個 DR、21 個假設）：** 都沒有確認。
- **範圍擴大請求 DR12：** 不可豁免，未處理。
- **UR04 核心部分覆蓋：** 未處理。
- **QC 發現 9 項：**
  - DR03 safeguard 不足；
  - DR04、DR09 safeguard；
  - DR03\|UR03、DR07\|UR05；
  - DR06 證據；
  - DR11 合併；
  - roof:DR09~DR10、roof:DR09~DR11 嚴重度。
- **常設覆核提示 41 項：** 未處理。
- **強制覆核 8 項：** 仍是 pending。

**未作的事：**
- 沒有接受任何 C-10c 確認、隱私 safeguard 或衝突嚴重度分級，也沒有點名確認任何議題；
- 沒有延長預算；
- 沒有整批接受；
- 沒有模擬任何決定。

議題全文見 `docs/R3_BUILD12C_W_G2_REVIEW_SHEET_20261203.md` 第 3～5 節。第二階段 v1～v6、第一階段 v1～v6、所有 QC 報告、假設、覆蓋與衝突紀錄都留在 run 的記憶中。

## 3. 原 run 寫入核對

- **停止前後的檔案雜湊**（`ORIGINAL_HASHES_before_termination.sha256`、`ORIGINAL_HASHES_after_termination.sha256`）：
  - 新增 3 個檔：X05 封存檔，和 2 個匯出檢查檔。
  - 改變的檔案只有 4 個：`.run.lock`、`control.sqlite`、`execution_log.jsonl`、`memory.sqlite`。
- **日誌：** 只在尾端追加，舊內容逐位元組相同。追加的事件是 run_stopped、release partial、R3_PARTIAL 匯出。
- **記憶：** entries 190→191，舊列全部保留。
- **快照：** `snapshots/B1_TERM_researcher_stop`，verify-run exit 0。

## 4. 之後

依研究者訊息第 2～4 節，先實作 v2 與範圍擴大婉拒機制，跑回歸測試，再把修訂後的 CC04 送研究者確認。**研究者確認之後**，才建新的 A／B1 套件。build12c 不再改動。

# 補充登記 3：build12c B1 依研究者 T-1～T-8 作最後一次控制式修訂

2026-12-03（**對 G2 請求作任何決定之前登記**）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B12C-T-20261203

研究者決定逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD12C_T_DECISIONS_VERBATIM_20261203.txt`。引擎 0.26.2，規則 v1，都不改。

## 1. 研究者決定與引擎動作的對應

一個請求只能接受一個決定，所以分兩步執行。兩步都以研究者名義轉錄：`relay`、`researcher`／`researcher-relayed-in-chat`，不是 SIMULATED。

| 研究者決定 | 引擎動作 | 時機 |
|---|---|---|
| T-2 (a)：承認 DR04 實質的有條件重新設計，**不核准**其未解的隱私 safeguard，也**不宣稱**可行性已驗證 | `accept`，只點名 `ad343b358d1d25b0`（R3_SELF_RECLASSIFY:DR04），理由逐字引用 T-2 | 第 1 步，對 `REQ-G2-20261203T013218-46f1db` |
| T-3 (a)：有條件保留已記錄的部分覆蓋與改善計畫 | 同一個 `accept` 也點名 `8859228102b772e4`（R3_COVERAGE_CORE_PARTIAL:UR04），理由逐字引用 T-3，包括前提「provided the existing core-need and safety requirements permit it」 | 第 1 步 |
| T-1：C-10c 延後 | 不點名任何 C-10c 議題確認。C-10c 也不能用 accept 整批清除，引擎本來就拒絕 | — |
| T-6：其餘議題逐項審查 | 第 1 步**不點名**其他議題；它們維持開啟，在新審查單逐項列出 | — |
| T-4 (a)、T-5 (a)＋第 2 節：一次控制式修訂 | 對 G2 重驗後出現的新請求 `request_revision`（stage2），理由逐字引用研究者第 2 節全文 | 第 2 步 |
| T-7 (a) | 只寫入文件，不重啟第一階段 | — |
| T-8：不延長預算 | 不送 `budget_extension` | — |

**第 1 步的影響：**
- R3_SELF_RECLASSIFY 的議題 ID 綁定內容，也就是「A1 第 4 類降為第 3 類，錨點 v3」。之後 DR04 再修訂時，只要 A1 沒有再變回第 4 類或消失，這次確認仍然有效。若變了，會開新議題，要重新確認。
- R3_COVERAGE_CORE_PARTIAL 的議題 ID 綁定缺口文字。修訂後缺口文字若改變，議題會重新出現，T-3 的保留要研究者對新內容再次點名；轉錄者不沿用。
- accept 後 G2 會重驗，可能重跑 QC，產生新的請求。

## 2. 第 2 步：點名範圍

依研究者第 2 節，**依內容**對應新請求中的議題（QC 重跑時議題 ID 會改變）：

| 研究者項目 | 點名的議題 |
|---|---|
| F-1～F-6 | 新請求中，內容對應原 F-1～F-6 的議題 |
| T-5 | roof:DR09～DR11 的嚴重度議題 |
| DR11 可驗證性 | DR11 的 VAGUE_REQUIREMENT 議題 |
| DR04、DR09、DR10、DR11（研究者另列） | 這四個 DR 上其餘非 info 的議題，讓範圍涵蓋它們，包括 DR10 |
| DR07、DR08 | **不點名**（研究者：「Preserve DR07 and DR08 unless dependent revisions are necessary」） |
| C-10c 議題 | 若 DR 上沒有其他議題可點名，才點名 C-10c 議題來納入範圍。點名 C-10c 只是要求修訂，**不是確認** |

**C-8 限制（研究者：「Respect all remaining revision budgets and concern-specific limits」「Do not silently reset counters」）：**
- 已達「同一關切人方退回 2 次」上限的關切不能點名。目前是 `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT|DR04`。新請求若有這類議題，就不點名，在審查單中列為「上限已到，只能由其他終止選項處理」。
- 引擎拒絕時，不換寫法重送，不延長預算（T-8）；照實記錄，交研究者。
- 全 run 已用 8／10 輪。這次退回是第 9 輪；修訂後若被自動退回，會用到第 10 輪。之後若仍有阻擋，引擎就不再提供單純的退回。

## 3. 之後

- 第 2 步之前，先在新的沙盒（從原 run 的複本 fork）做影子檢查。
- 修訂後回到 G2，由獨立 QC 重驗，然後模擬 `pause`；不作 accept、不作模擬退回、不作 C-10c 確認。
- 製作合併的研究者審查單，內容依研究者第 4 節：修訂後的需求、已解與未解議題、C-10c 項目、待決事項、剩餘預算、G2 通過條件。
- **終止：** 若引擎停止 run（例如 `stopped` 或技術重試用盡），或預算用盡後只剩引擎列出的終止選項，就保留部分結果並停止（研究者：「preserve the partial results and stop」），不另建 run。

# 補充登記 4：build12c B1 依研究者 W-1、W-2 作全 run 最後一輪修訂

2026-12-03（**對 G2 請求作任何決定之前登記**）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B12C-W-20261203

研究者決定逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD12C_W_DECISIONS_VERBATIM_20261203.txt`：「W-1 選 (a)，W-2 一次點名全部可點名項目」。審查單是 `docs/R3_BUILD12C_T_G2_CONSOLIDATED_REVIEW_SHEET_20261203.md` 第 7 節。引擎 0.26.2，規則 v1，都不改。補充登記 3 的第 2 節 C-8 限制與第 3 節照舊。

## 1. 研究者決定與引擎動作的對應

| 研究者決定 | 引擎動作 |
|---|---|
| W-1 (a)：「在最後一次修訂中授權（點名三項），讓代理把三對改記為依賴」 | 點名 3 項 `R3_SCOPE_EXPANSION_REQUEST`。引擎把被點名的項目加入 R04 範圍，這就是授權 |
| W-2：「一次點名全部可點名項目」 | 對 `REQ-G2-20261203T020314-7570ae` 送一次 `request_revision`（stage2），以研究者名義轉錄（`relay`），點名下表 17 項 |
| W-3～W-7 | 研究者沒有決定。不作任何 C-10c 確認，不接受任何議題，不延長預算 |
| W-8 | 研究者沒有說停止。作 W-1、W-2 屬於審查單 W-8 (a)「繼續」的路徑；**開發端不判定終止** |

## 2. 點名的 17 項（審查單 W-2 所列的全部）

| 類別 | 議題 ID | 代碼 | 對象 |
|---|---|---|---|
| W-1 範圍擴大 | `0366f3eee0aaab78` | R3_SCOPE_EXPANSION_REQUEST | PAIR:DR04~DR09 |
| | `ad5e7547565efa6c` | R3_SCOPE_EXPANSION_REQUEST | PAIR:DR03~DR11 |
| | `78fd8a4609059410` | R3_SCOPE_EXPANSION_REQUEST | PAIR:DR04~DR11 |
| 證據忠實度 | `3c3cbb24ca771bbd` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | roof:DR01~DR02 |
| | `38da2d10b542bd44` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | roof:DR02~DR03 |
| | `f76b7557b2299f3e` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | roof:DR03~DR06 |
| | `f980d2739823f97d` | SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT | roof:DR05~DR06 |
| | `58011203bce056aa` | SEMANTIC_QC_OTHER | roof:DR05~DR09 |
| safeguard | `c3c4f30eccb3a6f1` | SEMANTIC_QC_SAFEGUARD_UNCLEAR | DR03 |
| | `3980fa096eb5cd3a` | SEMANTIC_QC_SAFEGUARD_UNCLEAR | DR04 |
| | `0be91a3871bf077b` | SEMANTIC_QC_SAFEGUARD_UNCLEAR | DR10 |
| | `1034134d7bef7952` | SEMANTIC_QC_SAFEGUARD_UNCLEAR | DR11 |
| 可驗證性 | `2d8d636972f1da08` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR04 |
| | `df6737eb57572218` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR09 |
| | `b5666c74bb17726b` | SEMANTIC_QC_VAGUE_REQUIREMENT | DR01 |
| DR09 功能合併 | `5df51b3ee53374c0` | SEMANTIC_QC_OTHER | DR09 |
| DR08 關聯 | `50f246eaf1209963` | SEMANTIC_QC_RELATION_DOUBT | DR08\|UR06 |

- **DR08\|UR06：** 審查單寫明是否納入由研究者決定；研究者選「全部」，所以納入。
- **上限核對（決定前，唯讀計算）：** 17 項的關切人方退回次數都低於上限 2，進入同一狀態的次數都低於 3。點名後，DR04 safeguard、DR09 其他、DR11 safeguard、roof:DR05~DR09 這 4 個關切會到 2，也就是上限。
- **預算：** 這是全 run 第 10 輪，也是最後一輪；G2 是第 5 輪，上限 6。

## 3. 沒有點名的，以及原因

「全部可點名項目」依審查單 W-2 所列清單對應。下列項目不在清單內：

| 項目 | 數量 | 不點名的原因 |
|---|---|---|
| 已達人方退回上限的關切下的議題（含 T-5 `f431cc8c57a61962`） | 17 | 點名任何一項，引擎會拒絕整個決定 |
| C-10c | 7 | 研究者 T-1、W-6：修訂重驗後再確認。點名也不是確認 |
| UR04 核心部分覆蓋 `7bfbefa3f63b73a5` | 1 | 屬 W-5，研究者尚未決定 |
| 引擎的常設人方覆核提示：技術假設未驗證 9、負面影響 6、roof 覆核 3、零值覆核 2、代理回報的衝突 3 | 23 | 見下 |

**審查單的更正：** W-2 欄寫「可點名、未達上限的有」，但只列了 QC 發現與範圍擴大請求。上表最後一列的 23 項未達上限，技術上也能點名，審查單漏寫了。不點名的理由：
- 審查單列的清單就是研究者核定的範圍；
- 這些是常設的覆核提示。只要 DR 有未驗證的技術假設、記錄了負面影響、roof 或零值需要覆核、代理回報衝突，引擎就會提出；修訂不會清除它們，只能由人具名接受。上一輪點名過的同類議題，這一輪以相同的 ID 再出現；
- 點名不會擴大範圍。影子檢查顯示，清單中的 roof 配對已把 DR02、DR06 納入，範圍只剩 DR07 不在內。點名只會增加這些關切的退回次數，並要求代理處理本來應揭露的內容，可能促使代理刪掉負面影響或假設的紀錄。

這項更正會寫進新的審查單，交研究者知悉。

## 4. 理由與附註

- 理由：`person_side/r7_20261203/RATIONALE_g2_W1_W2_final_revision.txt`。逐字引用研究者的訊息，以及研究者所選選項在審查單上的原文；17 項以代碼與對象列出。
- 理由會成為代理的修訂說明，所以**不寫議題 ID 與請求 ID**：其中有連續 8 位以上的數字，會觸發移轉防護。
- 理由末尾逐字引用研究者上一輪（T）的三句指示，因為它們仍然適用：「Preserve supporting and contradictory evidence.」「Do not treat undefined critical parameters as resolved.」「Distinguish proposed interface choices from empirical evidence.」
- 不附 payload.notes，不加入研究者沒有給的內容方向。

## 5. 之後

- 決定前，先在新沙盒 SBXW1 作影子檢查（從原 run 的複本 fork）。原 run 的檔案雜湊在前後各記一次（`ORIGINAL_HASHES_before_W.sha256`）。
- 修訂後回到 G2，由獨立 QC 重驗。全 run 預算已用完，引擎不會再自動退回，有阻擋就直接交人。之後模擬 `pause`：不作 accept，不作 C-10c 確認，不作模擬退回。
- 製作新的研究者審查單，內容同補充登記 3 第 3 節，並加上新的 C-10c 範本。
- **終止：** 預算用完後，引擎只剩終止選項：具名確認、C-10c、`explicitly_not_evaluate`、修改限制、新的授權證據、延長預算，或研究者停止 run。開發端照研究者「preserve the partial results and stop」保留部分結果並停止驅動，不另建 run。是否正式終止 build12c 由研究者決定。

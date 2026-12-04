# build16 補充登記 2：B1 G2 受控修訂（補齊 C-10c 紀錄、兩項屋頂 QC 發現）

2026-12-04（**執行前登記**）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B16-G2B-20261204

研究者回覆逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD16_G2_REVISION2_VERBATIM_20261204.txt`。

## 0. 為什麼要做這次修訂

使用者再次說「照建議處理下一步」。報告第 8.4 節只列選項、沒有建議，而 G2 第 4 次的 7 個 C-10c 假設，`harm_if_wrong`、`safeguard`、`residual_risk` 全部是空的，具名人員沒有東西可以確認。因此以選項提問，使用者選擇「受控修訂：補齊 C-10c 紀錄」。

## 1. 執行步驟

1. **影子檢查：** 做法同補充登記 1。從暫存複本開 `pilot-fork` 沙盒，確認：
   - 引擎接受決定；
   - 範圍；
   - 封包的輸入與修訂說明沒有 8 位以上連續數字；
   - verify-run 正常；
   - 原 run 雜湊不變。
2. **轉錄研究者決定：** 對 `REQ-G2-20261204T015839-a73edd` 執行 `request_revision`（stage2），點名 8 項：
   - 6 項 `R3_TAGGED_ASSUMPTION_CONFIRM`：DR03、DR04、DR05、DR06、DR10、DR11。只為納入範圍，不是確認；
   - 2 項 `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT`：roof DR04~DR10、roof DR08~DR09。

   記錄方式：
   - 人方工具 `relay`，角色 `researcher`，reviewer_id `researcher-relayed-in-chat`；
   - 指示檔是上述逐字檔，接收時間 2026-12-04T02:48:38Z；
   - 理由檔 `G2_DIRECTIONS_RATIONALE_2.txt`；
   - 引擎用套件的 0.29.1。
3. **驅動 B1：** 到下一個人方決定或停止為止。
4. **回到 G2 時：** 照 `DECISION_POLICY.md` 第 5 節：
   - C-10c 仍開啟 → 模擬 `pause`；
   - 其他情形照第 5 節的各列；
   - 點名修訂這個選項，已由研究者決定使用；
   - 不接受、不豁免、不延長預算、不執行 `retry-semantic-qc`。
5. **停止後：**
   - 產生 `IN_PROGRESS` 診斷副本、快照、觀察；
   - 為具名人員產生 C-10c 確認單與空白回覆範本。範本的布林值留空，引擎會拒收；
   - 寫報告補充。

## 2. 不變的部分

規則、引擎（0.29.1）、O-B16-1／O-B16-2 的處理都不變；build15 不寫入。

`allow_formal_run=false`。

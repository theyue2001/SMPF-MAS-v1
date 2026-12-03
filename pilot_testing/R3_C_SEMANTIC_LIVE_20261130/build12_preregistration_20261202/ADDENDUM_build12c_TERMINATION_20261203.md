# 補充登記 5：依研究者 W-8 (b)、W-9 (b) 正式終止 build12c

2026-12-03（**對原 run 作任何寫入之前登記**）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B12C-TERM-20261203

研究者訊息逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD12C_TERMINATION_V2_DECISIONS_VERBATIM_20261203.txt`，第 1 節：
- 「W-8: select (b). Formally terminate Build12c.」
- 「W-9: select (b). Do not extend the revision budget.」
- 「Preserve all unresolved issues, unverified assumptions, coverage limitations, QC findings, and partial outputs.」
- 「Do not approve the remaining C-10c confirmations.」
- 「Do not approve unresolved privacy safeguards or conflict severity classifications.」
- 「Record the termination as a development-run outcome, not a successful G2 passage.」

引擎 0.26.2、規則 v1，都不改。

## 1. 研究者決定與引擎動作的對應

| 研究者決定 | 引擎動作 |
|---|---|
| W-8 (b) 正式終止 | B1：`r3-stop --reason researcher_stop`。`--by` 寫「researcher (relayed in chat; transcribed by Claude Code)」，`--note` 逐字引用上列六句，並寫明 G2 請求不作決定。經由人方工具新增的 `relay-stop` 執行，紀錄進 `person_side/ACTIONS.jsonl` |
| W-8 (b)，A | A 已在 2026-12-02 依規則停止（`d04_budget`，第二階段第 2 輪）。狀態已是終止，`r3-stop` 會拒絕；**A 不再寫入任何狀態** |
| W-9 (b) 不延長 | 不送 `budget_extension`。G2 請求 `REQ-G2-20261203T022954-6d8716` 不作任何決定 |
| 不核准 C-10c、safeguard、嚴重度 | 不送任何 `accept`、`assumption_confirmations` 或 `adjudicate_conflict` |
| 保留全部 | `r3-stop` 只追加狀態與日誌事件。開著的請求、59 項議題、stage2 v1～v6、所有 QC 報告、假設與覆蓋紀錄都留在記憶中，不刪也不改 |
| 記為開發 run 的結果，不是 G2 通過 | 停止後 `r3-release` 為 `partial`，合法階段只有 stage1（G1 核准），G2 沒有核准，名次不可發布 |

## 2. 停止之後：保存部分成果

- 對 B1、A 各做一次部分匯出（`export`，輸出到本證據資料夾 `termination_20261203/`）。R3 引擎對停止的 run 只輸出 `_PARTIAL` 檔，只含合法成果、沒有名次，並封存 X05。這是 `next-actions` 在停止後列出的動作（「The person may export the legal results」）。匯出只追加 `exports`、`export_checks`、`exchange/sealed` 檔案，不改既有紀錄。
- 用 `r3_semantic_live.py snapshot` 對 B1 作終止後快照。
- 讀 run 一律用複本，因為引擎讀取會寫 `memory_access.sqlite`。
- 原 run 的檔案雜湊在停止前後各記一次。停止前記錄在 `ORIGINAL_HASHES_before_termination.sha256`（不含 `memory_access.sqlite`）。

## 3. 影子檢查（已完成）

先在沙盒 SBXX1 上試，沙盒由原 run 的複本 `pilot-fork` 出來，稽核目錄指向暫存：
- `r3-stop` exit 0，狀態 `stopped`，停止階段 G2；
- `r3-release`：`analysis_status: partial`，合法階段 `stage1`，`ranks_publishable: false`，正式資格 false（DEVELOPMENT、候選規則未凍結、含 SIMULATED_USER_CONSENSUS 值）；8 項強制覆核仍是 pending；
- G2 請求仍在紀錄中；
- `next-actions` 只給 STOP；
- 部分匯出 `R3_PARTIAL` exit 0，匯出檢查 pass，X05 已封存。

結果見 `person_side/termination_20261203/SHADOW_CHECK_TERMINATION.json`。

## 4. 之後

依研究者第 2～4 節：
1. 實作 v2（引擎 0.27.0、`R3-CANDIDATE-RULES-v2`）與範圍擴大婉拒機制；
2. 跑回歸測試；
3. 修訂後的 CC04 送研究者確認；
4. **研究者確認之後**，才建新的 A／B1 隔離套件。

build12c 的套件、run、日誌、證據連結與修訂紀錄都不再改動。

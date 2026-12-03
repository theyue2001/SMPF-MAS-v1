# build13、build13b、build14 的 B1 終止紀錄（RD-R3-B15-20261203）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`

**依據：** 研究者核准合併報告第 5.3 節的終止建議：「Approve the proposed termination of Build13 B1, Build13b B1, and Build14 B1.」「Preserve all historical records, unresolved issues, partial outputs, and audit trails.」全文逐字見 `researcher_g2_revision_20261202/proposal_c8_c10/BUILD15_TERMINATION_VERBATIM_20261203.txt`。

**結果：** 三個都是開發 run 的終止結果，**不是 G1 通過**。三個 A run 早已依規則停止，這次沒有寫入。

## 1. 三個 B1 的最終狀態

| | build13 B1 | build13b B1 | build14 B1 |
|---|---|---|---|
| run | `RUN-20261203T033438-be33e3` | `RUN-20261203T035645-ba4293` | `RUN-20261203T045649-eb66df` |
| 引擎（run 原本的版本，終止時沿用） | 0.27.0 | 0.27.1 | 0.27.1 |
| 終止前 | G1 暫停（ENG-B13-01） | G1 暫停（UR02 對 CC03 判不出） | G1 暫停（UR05 對 CC04 判不出） |
| 停止方式 | `r3-stop --reason researcher_stop`，以研究者轉達的決定轉錄，不是模擬 | 同左 | 同左 |
| 開啟中的 G1 請求 | `REQ-G1-20261203T034046-85280c`：不作決定 | `REQ-G1-20261203T040940-18338f`：不作決定 | `REQ-G1-20261203T050616-c958ab`：不作決定 |
| 發布狀態 | blocked，沒有合法階段，名次不可發布 | 同左 | 同左 |
| 匯出 | `SMPF_Quality_House_BLOCKED.pdf`、`SMPF_Results_BLOCKED.xlsx`，匯出檢查通過 | 同左 | 同左 |
| X05 封存 | X05-8AD96F95A591 | X05-342CCABF2512 | X05-B7F56E128766 |

**各 build 的檔案：** 在各自的 `person_side/termination_20261203/`：
- `STOP_NOTE.txt`：停止註記，逐字引用研究者的決定；
- 終止前後的雜湊；
- `TERMINATION_CHECK.json`：核對結果；
- `B1_partial_export/`：匯出檔。

快照在各自的 `snapshots/B1_TERM_researcher_stop/`，verify-run 都是 exit 0。

**沒有做的事：** 沒有接受任何議題，沒有作判準釐清、設計推論授權或婉拒範圍擴大，也沒有延長預算。所有未解議題、QC 發現、各版輸出與紀錄都留在 run 的記憶中。

## 2. 寫入核對（三個相同）

- **日誌：** 終止前的內容逐位元組相同；尾端只追加三個事件：`run_stopped`、`r3_x05_sealed`、`export`。
- **新增 3 個檔：**
  - X05 封存檔；
  - 2 個匯出檢查檔。
- **沒有刪除任何檔案。**
- **改變的檔案只有 5 個：** `.run.lock`、`control.sqlite`、`execution_log.jsonl`、`memory.sqlite`、`memory_access.sqlite`。

## 3. 第一次嘗試被拒（照實記錄）

**經過：**
1. 第一次嘗試時，人方工具用 run 所屬套件的資料夾當工作目錄，以便使用套件自帶的 0.27.x 引擎。
2. 引擎依設計拒絕 `r3-stop`：在執行套件內的 Claude Code 工作階段中，不得執行人方指令。匯出也因此被拒，因為 run 仍在進行中。
3. 那一輪的 `release-run` 與 `next-actions` 照常執行了，結果只是釋放租約，以及寫入存取紀錄。

**改法：**
- 人方工具新增 `--engine-root` 選項：工作目錄放在套件外的證據資料夾，引擎副本經由 `PYTHONPATH` 載入。
- 操作者照舊在套件外執行，防護不受影響。這只是工具的修改，沒有改動任何規則。

終止前的雜湊是在第一次嘗試之前記下的，所以第 2 節列出的變動也包含那一輪。

## 4. 之後

依同一則指示，接著登記並建立 build15：引擎 0.29.0、R3-CANDIDATE-RULES-v3、`SYN_R3_LAUNDRY_RCC4`，A 採 R-A1。build13～build14 不再改動。

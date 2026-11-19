# 測試結果：G1 修訂回復機制（引擎 0.9.2）

日期：2026-11-19｜開發試行，規則尚未核准｜所有變更都未 commit

## 1. 全套測試

```
python -m unittest discover -s tests -t .
Ran 764 tests in 295.746s
OK (skipped=1)
```

764 項 = 0.9.1 的 748 項加上本次新增的 16 項。

開發中的失敗與處理：

| 失敗 | 原因 | 處理 |
|---|---|---|
| 3 項（`test_preview`、`test_still_over_the_limit_is_shown_not_hidden`、`test_split_parts_may_carry_their_records`） | 這幾項測試用的證據是簡化的假資料，沒有 `status` 欄位，新的傳輸檢核直接讀它而出錯。實際 Run 的證據一定有這個欄位 | 傳輸檢核把欄位不全的紀錄視為「不傳送」。沒有修改既有測試 |
| 新測試 3 項 | 測試組裝的問題：把建立 Run 的步驟放在模擬防護的範圍內；用「暫停」狀態模擬已結案請求，結果被當成開啟中的請求；復原用的草稿誤用了空輸出上的請求議題 | 修正測試；引擎行為沒有改 |

## 2. 新增測試（`tests/test_g1_recovery.py`，16 項）

| 需求 | 測試 | 驗證內容 |
|---|---|---|
| 傳輸安全預檢 | `test_precheck_reports_the_identifier_and_where_it_is` | 預檢無效，指出命中字串 `86300727` 與位置（`needs[…].rationale`）、附建議寫法；改成代碼＋對象後通過；預檢前後執行紀錄逐字相同 |
| 保留防護 | `test_the_guard_itself_is_not_relaxed` | 8 位數字仍被防護擋下；檢核呼叫防護的函式，防護變嚴時檢核同步變嚴 |
| 送出時檢核 | `test_submission_refuses_what_the_guard_would_block_and_records_nothing` | 被拒絕、請求與資料版本都沒有變動、請求維持開啟；改正後可以再送 |
| 被擋傳輸 | `test_blocked_revision_is_an_execution_failure_not_an_output` | Run 進入 `execution_failed`；`stage1/needs`、G1 報告、裁決紀錄版本都沒增加；沒有人工請求；事件寫明沒有輸出、沒有 Gate、沒有請求；`next-actions` 只顯示 `execution_failed`；紀錄鏈驗證通過 |
| 空輸出 | `test_an_empty_answer_is_an_execution_failure` | 代理回傳 `needs: []` 同樣是執行失敗 |
| 重複失敗 | `test_repeated_failures_never_write_an_output_or_open_a_request` | 連續 4 次：次數遞增，仍然沒有輸出和請求，重試事件 3 次，紀錄鏈驗證通過 |
| 失敗後重試 | `test_a_failed_call_is_retried_and_the_failure_cleared_on_success` | 無效 JSON → 失敗；再執行得到新任務包；成功後失敗紀錄清除，G1 沒有 NO_NEEDS |
| 復原完整性 | `test_recovery_restores_the_last_non_empty_snapshot_and_keeps_history` | 重現事故狀態；預檢顯示基準 v1 與復原資訊；新請求建在 v1 上、議題與失敗請求相同；失敗裁決的排除被取代（新決定可保留 UR）；所有原 UR 都送到代理；歷史逐筆比對沒有變動 |
| G1 重檢 | 同上 | 復原後修訂成功，G1 重檢沒有 NO_NEEDS、ADJUDICATION_NOT_APPLIED、UNADJUDICATED_UR_REMOVED、CANDIDATE_TRACE_MISSING、ADJUDICATION_FIDELITY_V0107 |
| 復原條件 | `test_an_empty_output_not_from_the_latest_adjudication_is_not_restored`、`test_nothing_is_restored_when_the_output_is_not_empty` | 空輸出不是來自最新的已結案裁決時拒絕復原；輸出不是空的時，什麼都不改 |

## 3. 對實際 Run 的非破壞檢查

預檢在 Run 的副本上執行；原 Run 的 14 個檔案 SHA-256 前後相同，`memory.sqlite` 沒有被寫入。

| 項目 | v4（0.9.2 引擎預檢） | v5 |
|---|---|---|
| 格式與議題覆蓋 | 有效格式，32 項都有決定 | 有效，32 項都有決定 |
| 傳輸檢核 | **不通過**：`needs[8].rationale`（UR13）命中 `86300727` | **通過**，沒有命中 |
| 復原的基準 | `stage1/needs@v1`，25 筆 UR | 同左 |
| 空輸出版本 | v2、v3、v4 | 同左 |
| 預計 UR 數 | 25 | 25（UR22 暫時處於已排除狀態，所以預覽顯示 24 → 25） |
| 數量級距 | review（21–25） | review（21–25） |
| 預覽發現 | — | UR 數量；UR09、UR11 各有推論子面向；UR24、UR26 為推論型（資訊） |
| v4 與 v5 的差異 | — | 只有 UR13 理由中的 QC 引用格式（逐欄比對） |

## 4. 其他檢查

- `python -m smpf_mas validate-spec`：`engine_version` 為 0.9.2，`scoring_sha256_ok` 為 true（計算模組未變動）。
- v0.10 資料包逐位元組比對：72／72 相同。
- 原 Run `RUN-20261119T014433-72601b`：沒有被修改，也沒有重跑 Stage 1。

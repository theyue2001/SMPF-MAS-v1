# G1 修訂回復機制修復（引擎 0.9.2，開發試行）

日期：2026-11-19｜Run：`RUN-20261119T014433-72601b`｜規則尚未核准｜所有變更都未 commit

## 1. 事故經過與原因

| 時間（UTC） | 事件 |
|---|---|
| 03:39:21 | 研究者以 `1119test` 送出 `request_revision`，引擎開出逐項裁決請求 `REQ-G1ADJ-20261119T033921-438568` |
| 03:40:16 | 研究者送出 v4 草稿；引擎進入 Stage 1 局部修訂，準備傳給需求結構化代理 |
| 03:40:16–17 | 傳輸防護擋下任務，**沒有產生任務包，代理一次都沒被派出**；引擎把「被擋」當成代理棄權，寫入 3 份空的 `stage1/needs`（v2、v3、v4），並重試 3 次 |
| 03:40:17 | G1 對空輸出檢核，開出 `REQ-G1-20261119T034017-87fddb`（議題：NO_NEEDS、UNADJUDICATED_UR_REMOVED 等，都是空輸出造成的） |

**原因（已用執行紀錄與送出內容驗證）：**
- 執行紀錄第 26、32、39 筆（`backend_call`）的錯誤都是 `external transfer blocked: possible identifiers in task inputs: ['long_digit_sequence']`。
- 防護規則 `long_digit_sequence` 會擋下連續 8 位以上的數字（可能是身分證號或學號）。
- 在實際送給代理的內容中只有一處命中：UR13 決定理由中的「語意 QC 86300727」，位置 `human_adjudication.needs[8].rationale`，命中字串 `86300727`。
- 這串數字是語意 QC 議題編號的前 8 碼，剛好全是數字。同一個編號出現在 `advisory_responses` 中，但那一部分不會送給代理。
- 證據文字與原 Stage 1 輸出都沒有命中，所以防護規則本身沒有誤判，也沒有放寬。

**引擎的缺口：**
1. 送出前的預檢沒有跑這道防護，事前抓不到。
2. 送出決定時也沒有檢查，所以這份決定被收下、之後才被擋。
3. 被擋或失敗的代理呼叫被當成「棄權的 Stage 1 輸出」寫入，之後還觸發 G1 檢核與人工請求。
4. G2 已有「空輸出時退回最後一份非空輸出」的處理，G1 沒有。

## 2. 修復內容（引擎 0.9.2）

| 需求 | 修復 | 位置 |
|---|---|---|
| 1 預檢加入傳輸安全檢核 | `adjudication.transfer_check()` 用與代理執行**同一個函式**建構任務輸入（`revision_inputs()`），再呼叫防護本身的檢核（`transfer_problems()`）。預檢結果多一個 `transfer_check`（是否通過、原因、命中位置、建議寫法）；不通過時預檢無效 | `smpf_mas/adjudication.py`、`smpf_mas/agents/backends.py` |
| 1 送出時同樣檢核 | 決定送出前（含部分決定、UR 移除）執行同一個檢核；不通過就拒絕，**什麼都不記錄**，請求維持開啟，可以改了再送 | `smpf_mas/workflow.py` |
| 2 保留防護 | 防護規則與其函式不變；檢核直接呼叫防護的函式，所以防護日後變嚴，檢核也同步變嚴（有測試）。內部 QC 編號改用「代碼＋對象」的引用格式（例如 `SEMANTIC_QC_SOLUTION_AS_NEED@UR13`），編號本身留在結構化欄位 `advisory_responses` | 同上 |
| 3 失敗是執行失敗 | 需求結構化代理的局部修訂若被擋、失敗或輸出為空，拋出 `AgentExecutionFailed`：**不寫入 `stage1/needs`**，不跑 G1 檢核。Run 進入 `execution_failed` 狀態並記錄失敗（事件 `agent_execution_failed`） | `smpf_mas/agents/domain.py`、`smpf_mas/workflow.py` |
| 4 空輸出不觸發請求 | `execution_failed` 狀態下沒有開出任何人工請求；`next-actions` 顯示 `execution_failed` 動作（原因、次數），不要求任何人決定。再執行一次 `advance` 才會重試，重試用新的嘗試編號和新的任務包 | `smpf_mas/runs.py`、`smpf_mas/workflow.py` |
| 5 從最後一份非空快照復原 | 研究者對 G1 請求再次選局部修訂時，如果該請求檢核的是空輸出，沿 `targeted_revision.base_ref` 退回最後一份非空的提案，並採用導致空輸出的那個逐項裁決請求的**原始 32 項議題**。新請求記錄 `recovered_from`（空輸出版本、失敗的請求、復原的基準）。預檢也會顯示同樣的復原結果 | `smpf_mas/workflow.py`、`smpf_mas/schemas/human_request.schema.json` |
| 5 失敗裁決的副作用 | 失敗那次裁決寫入的 UR 排除（本案 UR22）在新裁決送出時被取代，所以新決定可以改變主意；沒有這一步，已寫入的排除會殘留 | `smpf_mas/workflow.py` |
| 6 歷史不可變 | 空輸出（v2–v4）、G1 報告、失敗的請求、舊裁決紀錄全部保留；復原不改寫任何一筆（測試逐筆比對）。復原還要核對：空輸出必須來自本 Run 最新的、已結案的 G1 裁決請求，否則拒絕 | 同上 |

**不變：**
- 公式與計算模組、七代理、四個 Gate；
- 傳輸防護規則；
- G2 既有的空輸出處理；
- 不自動核准任何決定，也不核准數量例外。

## 3. 限制

- `AgentExecutionFailed` 只用在 Stage 1 的局部修訂。第一次 Stage 1 執行與其他階段的被擋行為維持 0.4.6 的舊處理（寫入棄權輸出、由 Gate 退回或升級），因為有既有測試依賴它，而且那些情況沒有「可復原的非空快照」。
- 如果裁決紀錄本身有問題、卻已經在 0.9.2 之前被收下（就是本 Run 的情形），只能走上面的復原路徑（再開一次局部修訂）。0.9.2 之後，送出時就會被擋下。
- 預檢檢查的是代理看得到的部分（需求決定、衝突理由、候選更新、原輸出與證據）。其他議題的回應（`other_issues`、`advisory_responses`）不傳給代理，所以不在檢查範圍。
- 重試沒有次數上限：每次 `advance` 只重試一次，再失敗就停止；失敗次數記在 `execution_failure.count`。

## 4. 測試

新增 `tests/test_g1_recovery.py`（16 項）：

| 類別 | 測試 |
|---|---|
| 被擋傳輸 | 預檢指出識別碼與位置（`needs[…].rationale`、`86300727`）且不寫入；防護沒有放寬（防護變嚴時檢核同步變嚴）；送出時拒絕、什麼都不記錄、請求維持開啟，改正後可再送 |
| 空輸出 | 被擋的修訂是執行失敗：Stage 1 輸出與 G1 報告版本都沒增加、沒有人工請求、事件寫明沒有輸出也沒有 Gate；空答案（`needs: []`）同樣是執行失敗 |
| 重複失敗 | 連續 4 次 `advance`：次數遞增、仍然沒有輸出和請求、紀錄鏈驗證通過；失敗的 subagent 答案（非 JSON）重試後得到新任務包，成功後失敗紀錄清除 |
| 復原完整性 | 重現 0.9.2 之前的事故狀態（空輸出 v2–v4、G1 對它檢核、空輸出上的 G1 請求）：預檢顯示基準 v1；新請求建在 v1 上、議題與原請求相同；失敗裁決的排除被取代；所有原 UR 都送到代理；歷史逐筆比對沒有變動；空輸出不是來自最新裁決時拒絕復原 |
| G1 重檢 | 復原後修訂成功，G1 重檢沒有 NO_NEEDS、ADJUDICATION_NOT_APPLIED、UNADJUDICATED_UR_REMOVED 等議題 |

另外：
- 全套測試結果見 `docs/QF_G1_RECOVERY_TEST_RESULTS_20261119.md`。
- 針對 v5 草稿的預檢在 Run 的副本上執行，原 Run 的 14 個檔案雜湊前後相同。

# G2 人工審查報告（唯讀）與逐項裁決提案 E-1

狀態（2026-11-09）：**報告器已實作（唯讀）；E-1 逐項裁決未實作，待研究者另行授權。**
研究者指示原文："Do not modify research methodology or implement E-1 without separate authorization."

## 1. 報告器（已實作）
`smpf_mas/g2_adjudication.py` 的 `render_report(run, request) -> (markdown, worksheet)`：任何開啟中的 G2 請求（`gate_issues`）都可用。

- **唯讀**：透過 `human` 記憶視圖讀取。跟其他 SharedMemory 讀取一樣，只在 `memory.sqlite` 的 `access` 表新增 `op=read` 列；不寫 `run.json`、執行日誌或其他表（`tests/test_g2_report.py` 驗證）。
- **只複製、不提議**：證據原文、代理提案、檢核結果都照原文列出；不提議 k_i、關係強度、屋頂相關、DR 或文字。
- **null 顯示為「未評估（null）」**，絕不顯示成 0；0 表示代理確認無關。
- **依主體歸併**，每項只決定一次：
  1. 每個 UR：文字、雙層分類、證據原文、k_i 狀態。另列證據 ID 與該 UR 重疊的匯入重要度紀錄（需求線索 CL），並寫出重疊的 ID，標示「OD-5 未決：不自動對映，僅供參考」。
  2. 有議題的 DR：文字、議題原文、連結 UR、證據、完整關係列、必備覆核標記、相關屋頂。
  3. 每個關係格議題（如 `RELATION_NOT_EVALUATED`）：UR 文字、DR 文字、兩邊的證據。
  4. 屋頂、代理回報的衝突、語意 QC 建議（advisory，原文）、其他議題。
- **可選裁決只列引擎現有的**（依該請求的 `allowed_decisions` 與 `submit_decision` 規則），並附後果：

| 裁決 | 後果 |
|---|---|
| `provide_input`（`importance_records`） | k_i 寫入 `human/importance`（`human_entry`），回同一 G2 重算 h_j；系統不產生 k_i |
| `accept`（issue_ids） | 只豁免「可接受」的議題並留紀錄，內容不變；`RELATION_NOT_EVALUATED`、`IMPORTANCE_MISSING` 不可接受 |
| `explicitly_not_evaluate`（DR） | DR 離開 Min–Max 有效集合，其餘 Q 重新正規化；G3 不評 SOC（OD-4）；屋頂不再顯示 |
| `request_revision`（stage2） | QFD 轉譯代理重產**全部** DR 與矩陣，不保留逐項裁決 |
| `pause` | 不改內容 |

- 每個裁決都會結案目前的請求，再於同一 G2 重驗。內容沒變的項目 issue_id 不變，所以 worksheet 上的 ID 可沿用到下一個請求。
- UR 不可在 G2 排除（OD-19，待研究者決定）。負向影響不得以負數進主矩陣（OD-6）。

**Worksheet（JSON）**：`provide_input_payload` 可直接當成 `decide --decision provide_input --payload` 的檔案（`score: null` 需由人填 1–5 整數，`source_or_protocol` 寫來源）。`item_decisions` 只是逐項記錄表，引擎不讀取；`relations[].strength: null` 只留給研究者記錄，引擎目前無法逐格套用。

**CLI**：尚未掛載，由整合者把 `adjudication-report` 接到 G2（輸出到 `<run_dir>/reports/G2_review_<REQ>.md` 與 `_worksheet.json`）。

## 2. 提案 E-1：G2 逐項裁決與定向修訂（未實作，待授權）
比照 G1 0.3.2–0.3.7 與 05/02 步驟 4–5。以下只是設計，程式碼沒有任何一部分存在。

- **開啟**：G2 `gate_issues` 請求上 `request_revision` 帶 `{"revision_scope":"targeted"}` → 開 G2 裁決請求，不重跑任何代理。
- **裁決內容** `provide_input {"g2_adjudication": …}`：
  - `relations[{requirement_id, need_id, action: set|reassess|keep, strength}]`：`set` 只收 0/1/3/5/7/9；`keep` 不能用在 null 格。
  - `requirements[{requirement_id, action: keep|revise|exclude, requirement_text 或 instruction}]`。
  - `roof[{requirement_a, requirement_b, action: keep|set|reassess, correlation}]`。
  - `conflicts`、`other_issues`，以及選填的 `importance_records`（寫入同一個 `human/importance`）。
  - 可分多次（partial）；全部議題都有裁決後才啟動修訂。
- **套用**：QFD 轉譯代理收 `revise_requirements` 封包，只含被裁決的項目與已核准輸入，也只回這些項目；其餘 DR、格、屋頂、標記、衝突由引擎原樣保留。
- **確定性核對**：`set` 格等於裁決值；`reassess` 只能改該格；DR 文字只在 `revise` 改變（照原文或必須與原文不同）；不得新增 DR；沒有裁決的項目一律不變。不符時退回代理，上限同 G1；通過後回同一 G2 重驗。記憶體保留原提議與裁決差異。
- **拒絕**：強度不在 {0,1,3,5,7,9}、負值（OD-6）、k_i 不是 1–5 整數、請求外的主體、最終紀錄仍有未決議題、改動 G1 已核准 UR。紀錄來源規則不變（`claude_code_transcription` 須引用原話）。
- **前提（非 A 工作流檔案）**：
  - `memory.py` ACL：`qfd_translator` 讀 `stage2/requirements` 與 `human/G2/adjudication`；`human` 寫 `human/G2/adjudication`。這屬代理權限變更，需研究者核准。
  - 修訂紀錄放在 `stage2/requirements/targeted_revision`，或在 `stage2_output.schema.json` 加 `targeted_revision`。
- **研究者合成驗收案例**（授權後才實作）：
  - 把既有非 null 格改成另一個裁決值（如 C DR01×UR05）。
  - 設定 null 格（如 C DR10×UR05）。
  - 依指示改寫單一 DR 文字（如 C DR10「刪除責備」、D DR09「定義進步」），其他 DR、格、屋頂皆不變。

## 3. E-1 已實作（0.4.0，範圍受限；本節由 smpf-mas-86 維護）
研究者 2026-11-09 授權原文："E-1: APPROVED with restrictions. Implement targeted G2 revision for explicitly authorized DR wording and relationship values only." 以及 "Do not regenerate the entire QFD analysis. Do not change unrelated DRs, URs, or matrix entries."
第 2 節的提案範圍較大（屋頂、DR keep/exclude、k_i、reassess），**都不在已實作範圍內**。

**一步完成**：在 G2 `gate_issues` 請求上執行 `decide --decision request_revision --target-stage stage2 --payload g2_revision.json`。

```json
{"revision_scope": "targeted",
 "g2_revision": {
   "relations":    [{"requirement_id": "DR10", "need_id": "UR05", "strength": 0,
                     "human_assessed": true, "rationale": "…"}],
   "requirements": [{"requirement_id": "DR09", "instruction": "要改的措辭", "rationale": "…"}]}}
```

- `relations`：`strength` 只收 0、1、3、5、7、9（null 不是決定）。0 是人的評估，`human_assessed` 寫入紀錄；同一格不可重複，也不可設成原值。
- `requirements`：只改該 DR 的 `requirement_text`，依人給的指示由 QFD 轉譯代理改寫。不可帶其他欄位。
- **涵蓋**：請求中每個開啟議題都必須由某個決定回答。`DRxx|URyy` 議題要有該格的決定；DR 層級議題要有對該 DR 的決定。其他議題（屋頂、衝突、k_i）要先用 `accept`、`provide_input` 處理，否則整個決定被拒，不寫任何東西。
- **流程**：決定存入 `human/G2/revision` → 只派 QFD 轉譯代理任務 `revise_requirements`（一個封包，不重跑 translate_qfd）→ `stage2/requirements` 新版本帶 `targeted_revision{base_ref, revision_ref, request_id, revision_log}` → 同一 G2 重算 h_j、做語意 QC（封包附人的決定，不附引擎簿記）與 G2 檢核。
- **確定性檢查**（`smpf_mas/g2_targeted.py: check_fidelity`，任何一項回報都退回 QFD 轉譯代理）：
  - 決定的格子值與方向（0→none，>0→positive）必須正確。
  - 該 DR 的 `linked_need_ids` 只能依該格增減。
  - 證據只能刪除「已無任何仍連結的 UR 引用」者，不能新增。
  - 有文字決定的 DR，文字必須改變。
  - 其他 DR 的文字、狀態與所有格子、屋頂、必備覆核標記、衝突都必須不變；不可新增或刪除 DR。
- **權限**：QFD 轉譯代理多了讀取自己的 `stage2/requirements` 與 `human/G2/revision` 的權限，`human` 角色多了寫入 `human/G2/revision` 的權限，比照 G1 的 0.3.2。
- **測試**：`tests/test_g2_targeted.py`。

### 3.1 0.4.1：屋頂理由更正（研究者決定 C-6=B，2026-11-09）
研究者原文："C-6: B — Correct unsupported roof rationale only."

- payload 多一個 `roof` 清單：`[{"requirement_a": "DR03", "requirement_b": "DR13", "instruction": "…", "rationale": "…"}]`。DR 配對不分順序，必須正好對應提案中的一個屋頂項目。只接受這四個欄位；帶 `correlation`、`evidence_ids` 或 `status` 會被拒。
- **只改 `rationale` 文字**。該項的相關強度、證據、狀態與 DR 排列順序都凍結。其他屋頂項目必須逐字保留，也不可新增或刪除屋頂項目。違反時回報 `ROOF_CHANGED`；理由沒改則回報 `ADJUDICATION_NOT_APPLIED`。subject 格式為 `roof:DRa~DRb`，與 G2 屋頂議題相同。
- **涵蓋**：屋頂理由的決定算作對該配對兩個 DR 的決定。DR 層級議題因此可以由它回答。`DRxx|URyy` 議題仍要另外處理。
- **0.4.2**：`roof:DRa~DRb` 議題由同一配對（不分順序）的屋頂理由決定回答。提案中沒有的配對無法被決定，也就無法新增；這類議題要用 `accept` 處理。
- **整合語意 QC**：G2 語意 QC 封包的 `human_adjudication` 加入兩項，並仍不附請求 ID 與時間。
  - `earlier_decisions`：先前各輪 G2 的決定。
  - `accepted_findings`：本 Gate 人已明確 accept 的議題，只附 code、subject 與 message。
- 屋頂不進 h_j，所以這項更正不影響任何計算。

## 4. OD-19 退回 G1 與 Stage 2 欄位沿用（0.4.3）
依據：RD-OD19-20261109、RD-OD19a-20261109（研究者原文「照建議」「附錄照建議」）。G1 不重產；UR 只在 G1 移除。

**拒絕**：G2、G3、G4 的 `explicitly_not_evaluate` 只要有 UR 主體（如 `UR03`）就丟出 `DecisionError`，訊息指向 RD-OD19 與退回 G1，不寫任何紀錄。G1 行為、DR 主體與 `DRxx|URyy` 主體不變。

**步驟 1：退回**。在 G2／G3／G4 的 `gate_issues` 請求上：
```
decide --decision request_revision --target-stage stage1 --payload return.json
{"revision_scope": "targeted"}
```
- payload 只能有 `revision_scope`。必須有現行的 G1 核准。
- 結案原請求，開一個 G1 `adjudication` 請求：`scope: "ur_removal"`、`issues: []`、`base_ref` 為目前 G1 核准的 `stage1/needs` 版本、`returned_from`、`stage2_base_ref`。不跑任何代理。
- G1 起的所有核准以 superseded 標記取代（現行機制），舊版保留。
- 可選裁決只有 `provide_input`、`pause`；開啟後只能以移除至少一個 UR 完成。

**步驟 2：裁決**（`provide_input`，沿用 `g1_adjudication` 格式）：
```json
{"g1_adjudication": {"needs": [{"need_id": "UR03", "action": "exclude", "rationale": "…"}]}}
```
- 只收 `exclude`，至少一項，且必須是該次 G1 核准的 UR。`keep`、`revise`、`split`（及合併）超出 RD-OD19a，拒絕。
- 不收 `conflicts`、`other_issues`、`advisory_responses`、`partial`（沒有 G1 議題要涵蓋）。其他 UR 一律不變。

**流程**
1. 決定存入 `human/G1/adjudication`（帶 `scope`、`returned_from`），被移除的 UR 列入 G1 排除。
2. 需求結構化代理收 `revise_needs`（既有路徑）→ 既有 fidelity 檢查 → G1 重檢（設定時含語意 QC）。
3. G1 重新核准後，若退回前已有 Stage 2 提案，Stage 2 **不跑** `translate_qfd`。QFD 轉譯代理收一個 `revise_requirements` 封包：`human_revision.drop_need_columns` 列出被移除的 UR，`droppable_evidence_ids` 列出可刪的證據。
   - 基準提案：從 G2 退回時是 G2 報告檢核的版本；從 G3／G4 退回時是 G2 核准的版本。
   - 被移除的 UR＝原 G1 核准集合－新 G1 核准集合（含 G1 重檢時人另外排除的 UR）。
   - G1 重檢期間若改做逐項裁決或整段修訂，沿用取消，Stage 2 整段重跑（現行做法）。退回前沒有 Stage 2 提案時也整段重跑。
4. 新的 `stage2/requirements` 版本帶 `targeted_revision{source: "ur_removal", base_ref, revision_ref（human/G1/adjudication）, approved_G1_ref, removed_need_ids, request_id, revision_log}`，再做一般 G2 檢核：重算 h_j、語意 QC（封包多 `drop_need_columns`）、G2。
5. 從 G3／G4 退回時，G2 通過後 Stage 3 起依現行行為：SOC 評估整段重跑，G3、G4 重檢。已記錄的權重與方法決策沿用；G4 仍要人確認必要覆核清單。

**確定性檢查**（`g2_targeted.check_column_drop`；任何一項都退回 QFD 轉譯代理，次數上限同其他退回）
- 被移除 UR 的關係列必須刪除；`linked_need_ids` 只能少掉被移除的 UR（`ADJUDICATION_NOT_APPLIED`）。
- 證據只能刪除「屬於被移除 UR、且不屬於任何剩餘 UR」者，不能新增（`UNADJUDICATED_DR_CHANGED`）。
- 其他關係列與格子、DR 文字、狀態與其他欄位、屋頂、必備覆核標記都不變；衝突不能刪也不能加；不可新增或刪除 DR。

**不再連結任何 UR 的 DR**：不刪除。G2 開 `REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL`（escalate，可 accept），由人決定：`accept`（保留，h_j＝0）、`explicitly_not_evaluate`（移出 Min–Max 集合）或 `request_revision`。06 schema 對 `linked_need_ids` 要求至少一項；只對這種 DR，該錯誤改以此議題呈現，不報 `SCHEMA_INVALID`。之後各輪 E-1 修訂仍沿用此判定。

**權限**：ACL 不變。QFD 轉譯代理只讀它原本可讀的 `stage2/requirements`、`approved/G1`、`stage1/needs`；被移除的 UR 由協調代理在任務參數中帶入。

**限制**
- 只處理移除；合併、拆分要另立決議。
- 只能從 `gate_issues` 請求退回；G4 `method_selection` 請求不行。
- 開啟後沒有撤回選項。
- `adjudication-report` 與 G2 審查報告尚未列出這條路徑。

**測試**：`tests/test_od19_od21.py`。

### 3.2 0.4.6：屋頂相關強度（研究者決定 C-25=B，2026-11-10；RD-E1R-20261110）

**範圍**：`g2_revision.roof[]` 的項目可帶 `correlation`，設定既有配對的相關強度。

```json
{"revision_scope": "targeted",
 "g2_revision": {"roof": [{"requirement_a": "DR02", "requirement_b": "DR12",
                           "correlation": "weak_positive", "rationale": "為什麼"}]}}
```

**規則**（`smpf_mas/g2_targeted.py`）
- 值限 `strong_positive`、`weak_positive`、`strong_negative`、`weak_negative`、`none`；`null` 不是決定；與原值相同時拒絕。
- 帶 `correlation` 的項目不能同時帶 `instruction`。要改理由，另開一筆修訂。
- 強度決定單獨成一筆修訂，不能和關係值、DR 文字或屋頂理由更正放在一起。這樣它不經過轉譯代理，轉譯代理的提示仍要求保留強度。
- 不能新增或刪除配對。

**套用方式**（`QFDTranslator.run_targeted`）
- 引擎複製使用者審查的版本，只改決定的強度，不執行模型或提示。
- 新版本仍由 QFD 轉譯代理的記憶區寫入。`agent_run` 紀錄的 provenance 是 `engine_applied_human_decision`，model／prompt 版本是 `n/a (engine)`。
- `uncertainties` 附加一則固定格式的 `[engine]` 註記，說明強度依哪個決定改動，先前關於此配對等級的待決說明以此決定為準。
- `targeted_revision.revision_log` 的項目帶 `applied_by: engine`。
- 事件 `human_input_recorded` 另列 `roof_correlation`；`targeted_revision_requested` 另列 `applied_by`。

**之後的檢查**
- 確定性忠實度檢查：強度須等於決定值（否則 `ADJUDICATION_NOT_APPLIED`），理由與其他欄位、其他配對、DR、關係格都不得變動（否則 `ROOF_CHANGED` 等）。
- 語意 QC：先做變更影響審查（該配對與兩個 DR），沒有發現再做放行前完整審查（RD-Q3）。

**測試**：`tests/test_g2_targeted.py` 的 `test_roof_correlation_applied_by_engine`、`test_roof_correlation_validation`、`test_roof_correlation_fidelity`。

**3.2 補充（2026-11-10，live C 第一次套用時發現）**
- 問題：第一版引擎註記寫入了請求 ID（`REQ-G2-<日期>T<時間>-<hex>`）。日期加時間的長串數字觸發 PII 防護的 `long_digit_sequence`，C 的變更影響 QC 被擋下（`SEMANTIC_QC_NOT_PERFORMED`，不可接受）。
- 修正（同為 0.4.6）：
  - 註記改寫決定紀錄的位置 `human/G2/revision@vN`，不寫請求 ID。
  - 語意 QC 封包中，`[engine]` 開頭的 uncertainties 行若含引擎請求 ID，以 `REQ-(engine id)` 取代後再交給審查者。這延伸 0.3.5 的原則：引擎紀錄不是審查內容。
  - 儲存的輸出不改（C 的 `stage2/requirements` v9 保持原文）；逐項清單與覆蓋帳不讀 uncertainties，不受影響。
  - PII 防護本身不變：代理撰寫的行，以及 `[engine]` 行中其他長串數字，仍會被擋下。
- 測試：`test_engine_note_request_id_is_not_review_content`；`test_roof_correlation_validation` 檢查註記本身不觸發防護。

**3.2 補充二（2026-11-10，C-26 套用時發現）**
- 問題：補充一只清理了 QC 封包。translator 的封包（`previous_output.uncertainties`）仍帶 v9 的舊註記，又被 PII 防護擋下；引擎因此寫入空的棄權版本 `stage2/requirements` v10，還替它排了一個 QC 任務（a10）。
- 修正（同為 0.4.6）：
  - `Agent.invoke` 對每個代理封包中以 `[engine]` 開頭的字串套用 `review_safe`，涵蓋 translator、QC、SOC 評估等所有代理。
  - translator 修訂後，基準版的 `[engine]` 註記逐字保留（`restore_engine_notes`）。代理看到的是遮蔽後的版本，可以照抄或省略，但不能自己寫 `[engine]` 註記。
  - 空的棄權輸出（status abstain、沒有任何項目）不送 QC。引擎寫一筆 `not_performed` 紀錄（writer quality_checker、provenance engine、trigger `empty_stage_output`），這筆紀錄不合格、不可接受。Gate 依確定性檢查把輸出退回代理，代理以原審查版本重做。
  - 先前已為空輸出排定的 QC 任務：沒有輸出、封包的檢核對象正是空的棄權版本時，引擎在 `advance` 撤回該任務，並記錄事件 `agent_task_withdrawn`（kind engine、subject_ref、reason）。封包資料夾留在原處作為稽核紀錄；之後就算出現輸出，也不讀入。
  - 其他等待中的任務（包括非空輸出的 QC）照常等待。
- 測試：`test_translator_packet_with_old_engine_note`、`test_empty_output_gets_no_qc_and_orphan_is_withdrawn`、`test_pending_qc_on_nonempty_output_still_blocks`、`test_restore_engine_notes`。

**3.2 補充三（2026-11-10，C-27 套用時發現）**
- 問題：登錄者（Claude 轉錄）在決定理由中引用了 QC 議題編號，其中含連續 10 位數字。translator 封包因此被 PII 防護擋下，重試用完後，G2 對空輸出開出請求。這時既有的定向修訂只能以空輸出為基準驗證，無法復原。
- 修正（同為 0.4.6）：
  - **預防**：`g2_targeted.validate` 檢查決定 payload 裡每個會進入代理封包的字串，用的是與封包相同的 PII 檢查；有任何旗標就在登錄前拒絕，不寫入任何東西。
  - **復原**：G2 報告檢查的若是空的棄權輸出，`_validate_g2_revision` 沿 `targeted_revision.base_ref` 往回找，直到第一個非空版本，以它作為要修訂的提案。
    - 必須回應的議題，來自產生空輸出的那個請求；該請求必須是本 run 最新一筆 G2 修訂決定所針對的請求，否則拒絕，所以舊請求不能被重複使用。
    - 對空輸出開出的議題不必回應，因為下一個輸出會取代它。
  - 一般（非空）報告的行為不變。
- 測試：`test_revision_text_the_pii_guard_would_block_is_refused`、`test_revision_after_blocked_outputs_revises_last_nonempty_base`、`test_empty_base_chain_refuses_an_old_request`。

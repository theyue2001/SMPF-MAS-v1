# 規則決議增補（DECISION_REGISTER 之後的研究者決議）

v0.10 資料包是不可修改的鐵則（研究者 2026-11-09 指示：「這個裡面是鐵則，不能修改」），根目錄的 `DECISION_REGISTER.md` 也是資料包檔案之一。
因此，資料包之後的研究者決議一律登錄在本檔，不附加到資料包檔案。

- 本檔只增不改：新決議加在檔尾，已登錄的內容不改寫。
- 本檔只收規則層級的決議。各 run 的 Gate 決定（例如 k_i、關係值、權重）記錄在該 run 的 Shared Memory 與 Execution Log 中。

---

## 1. 自 `DECISION_REGISTER.md` 移入的登錄（原文照錄）

這一節原本是工程端（smpf-mas-0d）在 2026-11-09 附加在根目錄 `DECISION_REGISTER.md` 檔尾的內容。
研究者依 R-1（見第 2 節）決定還原資料包原檔，所以逐字移到這裡，內容沒有改動。
移動前的完整副本另存在工作階段 scratchpad：`DECISION_REGISTER.project_copy_before_R1.md`。

## 2026-11-09 研究者核准（由工程端依研究者指示登錄）
研究者指示原文：「照建議」。核准範圍：`docs/PROPOSED_RULES_OD19-23.md` 各條的提案條文；各條「仍待決的子項」不在核准範圍內。

| 決議 | 內容摘要 |
|---|---|
| RD-OD19-20261109 | G1 核准後，UR 的移除、合併或不評估只能退回 G1 處理；G2–G4 不接受以 UR 為主體的「不評估」；缺 k_i 不視為 0，也不視為已排除 |
| RD-OD20-20261109 | 名次採競賽名次，並列保留不打破；顯示順序依分數，同分時依 DR 編號；兩份正式交付都標示並列；不以其他分數打破並列 |
| RD-OD21-20261109 | 正式評估前凍結 SOC 權重、α/β 與最終方法決策（`frozen: true`，以 `formal_evaluation: true` 標記），凍結後不得補登或更改；敏感度分析只做描述 |
| RD-OD22-20261109 | 依資料性質選用指標：分類用 κ（含百分比一致率）、SOC 用 ICC(2,1)（附 ICC(3,1)）、排序用 Kendall τ-b（附 Spearman ρ、Top-k）、可追溯性以嚴格版為主；跨 run 一律依人工對齊；門檻在試行前標 not_calibrated |
| RD-OD23-20261109 | 資料包送入 Stage 1 前，驗證必要欄位、同意與去識別化；真實資料必須提供身分對照表且無例外；問卷須明列題目欄；未知情境 ID 的附件不處理；這不是資料充分性閘門 |

研究者指示原文：「附錄照建議」。核准範圍：`docs/PROPOSED_RULES_OD19-23.md` 附錄的子項建議。

| 決議 | 內容摘要 |
|---|---|
| RD-OD19a-20261109 | G1 移除 UR 後，Stage 2 擴充 E-1：只刪除被移除 UR 的關係欄，其餘 DR 與格子不動，並以確定性檢查確認；DR 若因此不再連結任何 UR，標為待人工覆核，不自動刪除（E-1 授權範圍擴充） |
| RD-OD20a-20261109 | 並列組內（含差距小於 1e-12 者）一律依 DR 編號顯示；只改匯出的顯示順序，計算模組與已存的 final_selection 不動 |
| RD-OD21a-20261109 | 敏感度分析可在 G4 三種排序算出後、設計團隊決策前顯示，須標示「尚未決策、僅供描述」 |
| RD-OD21b-20261109 | 敏感度分析暫時只變動 α；若要變動 SOC 權重，需另立決議 |
| RD-OD22a-20261109 | 工程端不預設數值；主要結果、k、重複次數、對齊程序與盲評隨機化，在兩個試行案例完成後、正式案例凍結前，由研究者一次決定並寫入預註冊 |

---

## 2. 2026-11-09 之後的研究者決議

| 決議 | 研究者指示原文 | 內容與範圍 |
|---|---|---|
| RD-R1-20261109 | 「R-1: A — Restore the immutable v0.10 source file. Record subsequent decisions in supplemental documents.」 | 根目錄 `DECISION_REGISTER.md` 已還原成與 v0.10 資料包逐位元組相同。此後的研究者決議登錄在本檔或其他非資料包的增補文件。 |
| RD-P1-20261109 | 「D-11: P1 — Implement human SOC rating review, but do not automatically fill missing scores.」（出現在研究者標示為 Synthetic-case decisions 的指示中） | 依 SOC SOP 評估程序第 4 步「不足以評估時合法 abstain，保留問題供人工補充」，提供人工 SOC 評分審查的輸入途徑。<br>• 人逐項給 DR × 構面的 1–7 分、理由與 Evidence ID。<br>• 引擎不自動補任何缺分；缺分不得當 0、1 或 4。<br>• SOC 公式與正規化 (x−1)/6 不變。<br>• 核准語境是合成案例驗收。用於正式案例時是否沿用，以及與 D3（OD-3）人工核准政策的關係，仍待決。 |
| RD-Q1-20261109 | 「I approve Q-1, Q-2, and Q-3.」「Q-1: Group related findings by DR, UR, and shared evidence. Preserve individual issue IDs and decision history.」 | 依 [QC_EFFICIENCY_PROPOSAL.md](QC_EFFICIENCY_PROPOSAL.md) Q-1：人工審查報告把相關議題依 DR、UR 與共同 Evidence ID 分組。<br>• 每個議題保留原 issue ID 與歷次決定紀錄。<br>• 只改報告（唯讀），不改 Gate 規則、不自動豁免或核准。 |
| RD-Q2-20261109 | 「Q-2: Strengthen first-pass QC with a comprehensive stage-specific checklist. Version and test the QC prompt.」 | 語意 QC 首輪改為各階段專屬的逐項檢查清單，每項須回報結論；QC prompt 升新版本並加測試。<br>• 覆蓋不完整視同 QC 未完成，不放行；只會更嚴，不放寬任何 Gate。 |
| RD-Q3-20261109 | 「Q-3: Use change-impact QC between revisions. Before every Gate approval, perform one complete independent QC check.」 | 修訂之間的 QC 只審變更項目與受影響項目；每次 Gate 核准前，對當時版本做一次完整、獨立的 QC。<br>• 同一指示的共同要求：「Do not change Stage Gate thresholds.」「Never automatically waive or approve findings.」「Preserve QC independence and agent permissions.」「Track new, repeated, reopened, resolved, blocking, and advisory findings per review round.」「Evaluate first-pass coverage and human-review workload.」 |
| RD-QC4-20261110 | 「Human approval cannot bypass required QC. Reissuing G3 needs no redundant agent execution, but new SOC ratings must be checked before Gate approval.」 | 引擎 0.4.5：<br>• `SEMANTIC_QC_NOT_PERFORMED`（QC 未執行、逐項清單不完整、放行前完整審查未做）不可被人工接受；只能 `retry-semantic-qc` 或修改內容。<br>• G3 的語意 QC 審查對象包含綁定該 SOC 版本的人工評分（P1）；新的人工評分會在 G3 放行前經 QC。重發請求本身不重跑任何代理。 |
| RD-OWN-20261110 | 「smpf-mas-86 owns Case D exclusively. Keep Case C with its existing live-run owner. Avoid concurrent modifications to shared files.」 | C（`RUN-20261109T053145-8314ab`）與 D（`RUN-20261109T053147-06b20b`）只由 smpf-mas-86 寫入；其他 session 只做唯讀備份與稽核。CLI 的寫入指令（advance、decide、retry-semantic-qc、reissue-request、export）都持有該執行的鎖。 |
| RD-E1R-20261110 | 「C-25: Authorize option B.」「Change DR02–DR12 roof correlation from strong_positive to weak_positive.」「Apply only this authorized correction.」「Preserve the original relationship, rationale, decision history, and audit logs.」（選項 B 呈現為：把定向修訂的範圍擴大到屋頂相關強度，改引擎並補測試） | 引擎 0.4.6：G2 定向修訂（E-1）可設定既有屋頂配對的相關強度。<br>• 值限 strong_positive／weak_positive／strong_negative／weak_negative／none；null 不是決定；須與原值不同；須附理由。<br>• 強度決定單獨成一筆修訂：同一筆不可再有關係值、DR 文字或屋頂理由更正。<br>• 由引擎依決定直接套用，不執行模型或提示；寫入者仍是 QFD 轉譯代理的記憶區，紀錄標 `engine_applied_human_decision`。rationale、evidence_ids、status、配對順序逐字不變；uncertainties 只附加一則固定格式的引擎註記。<br>• 確定性忠實度檢查：強度須等於決定值，其他欄位與其他配對不得變動。之後照常做變更影響 QC，再做放行前完整 QC。<br>• 不能新增或刪除屋頂配對；屋頂是定性資訊，不進 h_j。 |
| RD-RG-20261110 | 「Workstream C — Engineering (smpf-mas-82): Implement sandbox and run-ownership protection. Analyze QC consistency and first-pass detection. Add isolated regression tests. Do not modify active C/D runs. Coordinate before editing shared engine files.」「2. Never allow two writers to modify the same run.」「3. Engineering changes must not interrupt live case execution.」（第 14 輪；原文在 smpf-mas-60 工作階段的 `instr_round14.txt`） | 引擎 0.4.7。<br>• 沙箱：複製或還原的 run 目錄，任務封包改綁到副本自己的 `agent_tasks`（只在記憶體中，run.json 不改寫）；指向其他 run 的外部目錄拒絕開啟。現有 run 不受影響。<br>• run 擁有權（選用）：`claim-run` 寫入 `run_owner.json`（擁有者的 Claude Code 工作階段 ID）。之後其他 Claude Code 工作階段的寫入指令，在取得 run_lock 前就被拒絕；研究者自己的終端機與本機 UI 不受限；副本不受限。轉移須附理由，只能由擁有者或研究者在自己的終端機進行。未認領的 run 行為不變。<br>• QC 一致性分析：`qc-consistency`（唯讀），結果見 `docs/QC_CONSISTENCY_20261111.md`。<br>• 不改 Gate 門檻、公式、紀錄或代理權限。 |
| RD-QCA-20261111 | 「QC 改進項目 A：同意。」「第一輪 QC 加入完整的證據與設計假設檢查。」「檢查無證據支持的介面細節、操作入口及狀態。」「保留既定 Gate 規則與人工決策權限。」「先完成測試，再整合正式引擎。」 | 引擎 0.4.8：語意 QC prompt v5／`qc-checklist-2`。<br>• 每次審查都檢查：DR 條文、屋頂理由、UR 文字、SOC 理由中點名的介面元素、入口、狀態，須有證據、標為暫定設計假設並可驗證，或取自已聲明依賴的 DR；否則以既有代碼回報。<br>• 逐項清單加上引擎的確定性提示（`attention`），只供定位，不是 finding。<br>• 項目、代碼、輸出結構、Gate 規則與人工決定權限都不變；先前的 v4 紀錄照樣算數。<br>• 測試：開發副本完整測試，加上 C 的 v1 沙箱首輪評估（v4 2/16 → v5 7/16；見 `docs/QC_CONSISTENCY_20261111.md` §7），之後才整合。 |
| RD-GIT-20261111 | 「同意建立本機 commit，但須先核對所有差異。」「將 DECISION_REGISTER.md 還原為 v0.10 原始內容。」「新增研究決策保存在獨立補充文件。」「加入適當的 .gitattributes，避免資料檔換行變動。」「不得修改或重新產生 v0.10 原始資料。」「暫時不要 push 至 GitHub。」「確認敏感資料、案例執行紀錄與備份不會被提交。」 | 本機 commit：<br>• 7e587f3：根目錄 `DECISION_REGISTER.md` 還原為與 v0.10 逐位元組相同；先前附加的登錄原文移入本檔；新增 `.gitattributes`，資料包路徑設為 `-text`。<br>• 81540bd：引擎 0.4.4–0.4.8 的程式、測試與文件。<br>• 提交前逐檔核對：工作區檔案位元組不變；資料包 72 檔與 v0.10 相同、0 檔不同；重新複製 HEAD 可重現資料包。<br>• `.gitignore` 排除 `backups/`、`runs/`、`data/restricted/`、`__pycache__`；提交內容不含 run、備份、sqlite 或 `run_owner.json`。<br>• 未 push；GitHub main 仍是 665e0d3。 |
| RD-QC6-20261111 | 「同意在隔離測試環境開發。」「加入屋頂理由與設計要求、證據及相關強度之間的一致性檢查。」「使用 D 案及其他合成案例測試。」「比較 v5 與 v6 的首次發現率、誤報率、跨輪一致性與人工審核負擔。」「不修改 Stage Gate 放行規則。」「測試結果確認前，不整合到正式案例。」 | 屋頂 QC v6 候選（引擎 0.4.9 候選、prompt v6、`qc-checklist-3`），只在開發副本開發與測試。<br>• 評估見 `docs/QC_CONSISTENCY_20261111.md` §8。<br>• 候選檔保存在 `backups/candidates/qc_v6_0.4.9_20261111/`，本機保存、不提交。<br>• 專案引擎維持 0.4.8，C、D 未使用 v6；整合待研究者確認。 |
| RD-QCP1-20261111 | 「在隔離環境實作 P1。」「影響範圍 QC 發現問題後，同輪仍執行完整 QC。」「合併相同原因的問題，保留個別證據與 Issue ID。」「比較原版與新版首次發現率、跨輪一致性、LLM 執行次數及人工裁決量。」「完整 QC 未通過時仍須阻擋 Gate。」「確認測試結果後才提出正式整合建議。」 | P1 候選（實驗設定 `qc_same_round_full`，預設關閉），只在隔離開發副本實作與測試。<br>• 影響範圍審查有 finding 時，同輪補跑完整審查；兩者 finding 一起列為待決議題。完整審查仍不看先前 QC 輸出；有 finding 仍阻擋 Gate。<br>• 相同代碼、相同主體的議題只在呈現上合併，引擎不合併、不豁免；各自保留 Issue ID 與 Evidence ID。<br>• 評估（重播 C 的 5 個需求版本）見 `docs/QC_P1_EVALUATION_20261111.md`。<br>• 專案引擎維持 0.4.8，C、D、E 未使用 P1；整合待研究者確認。 |
| RD-G2IMP-20261113 | 「取消獨立 G0…」「調整 G2 使用者需求重要度（1–5 分）的評分責任，由 QFD 需求轉譯代理進行證據導向初評，並透過品質檢核與必要的人工覆核完成評估。」「最高修改原則：以現有專案為基準，只修改上述兩項及其直接影響的內容。」「未核定的評分錨點、人工覆核規則必須先提出候選規則供研究者確認；不得宣稱已具實證效度。」（2026-11-13 研究者修改指令） | G0 已於 v0.9 移除，無需再改。引擎 0.5.0：QFD 代理對無使用者評分的 UR 提出 1–5 候選分數（`ai_estimate`，綁證據），確定性檢核；使用者原始評分優先；候選預設需人工逐筆接受（政策 `all_candidates`），`flagged_only` 需另有研究者決議編號；無效／棄權不產生分數；A、B 共用輸入與規準。評分錨點與覆核觸發規則為**未核定候選**（OD-24～OD-28）。公式、四階段 13 步驟、G1–G4、七代理、三種排序與最終方法決策權不變。詳見 `docs/G2_IMPORTANCE_AI_CANDIDATE_20261113.md`。 |
| RD-DEVW-20261113 | 「目前尚處於系統開發階段，沒有實際設計團隊參與。請暫時由研究者指定以下兩組開發測試權重：G3 SOC 三構面 1/3、1/3、1/3（以 1:1:1 正規化，不截斷成 0.33）；G4 α=0.50、β=0.50。」「所有權重均標記為開發測試參數，不得視為正式案例權重。」「未來實際導入研究案例時，再由設計團隊設定及確認。」（2026-11-13 研究者指示） | 新增 `smpf_mas/dev_weights.py`（比例 1:1:1 正規化為完整精度 1/3，總和以既有 `math.isclose abs_tol 1e-9` 驗證）與範本 `configs/examples/dev_test_weights.payload.json`。核准紀錄新增選填欄位 `parameter_status=development_test`、`weights_version=dev-test-v1`、`source_ratio`；預先登錄事件、XLSX、PDF 的核准紀錄標示「開發測試參數」。兩組權重各自驗證。公式、計算程式雜湊、三種排序皆不變。僅限開發測試；正式案例與正式 A/B 比較仍需各自預先核准的權重（OD-2 維持）。測試：`tests/test_dev_weights.py`（合成案例）。 |
| RD-G3EXCL-20261113 | 「我授權你針對 G3 的 `explicitly_not_evaluate` 排除邏輯進行修復」「修復範圍限於 G3 排除與有效集合判定，不得自行修改 SMPF 的評分公式、權重、排序方法或其他既定規則。」「確保已標記排除的 DR 不會再進入有效設計要求集合、SOC 評估或最終排序。」（2026-11-13 研究者指示；主要排序方法維持 `multiplicative_step12`） | 引擎 0.5.1（OD-4 的引擎做法改變）：G3 對 DR 的 `explicitly_not_evaluate` 會同時記入 G2 排除集合、作廢 G2 核准並在同一 Gate 重檢 G2（Min–Max 只算剩餘 DR，Q 重新正規化），不重跑任何代理；G2 重新通過後直接回 G3，沿用同一份 SOC 輸出（人工 SOC 評分仍綁在該版本上，不作廢）。被排除 DR 不再產生 SOC 檢核議題（如 `SOC_ABSTAIN`），也不進 G4 排序、匯出的有效集合。主體須為 G2 有效集合內的 DR。`SOC_EXCLUDED_REQUIRES_G2_REVISION` 只留作防護：DR 仍在 G2 有效集合時才觸發，且不再在 G2 修訂後永久殘留。公式、權重、三種排序、最終方法決策權不變；G3 的排除決定保留在 `workflow/exclusions`（G3）與 Execution Log。詳見 `docs/G3_EXCLUSION_FIX_20261113.md`。 |

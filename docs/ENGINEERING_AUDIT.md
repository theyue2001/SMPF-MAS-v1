# SMPF–MAS v0.10 工程稽核（Phase 1）

稽核日期：2026-11-09｜引擎版本：`smpf_mas 0.1.0`｜方法版本：`SMPF-MAS spec v0.10 / formula 0.7`

範圍：根目錄 `CLAUDE.md`、`README.md`、`DECISION_REGISTER.md`、`CHANGELOG_v09/v010.md`、`PACKAGE_COMPLETENESS.json`、資料夾 00–08 全部檔案、`SMPF-MAS八類準則手冊_v0.10.docx`（逐段比對：除 v0.10 輸出版型段落外，內容與資料夾檔案一致）、`SMPF_Quality_House_reference.png`。

處理原則：**原始規格檔一律不改**。工程修補放在 `smpf_mas/`（含 `smpf_mas/schemas/` 擴充 Schema）；研究規則上的矛盾不由工程端裁決，列入 [OPEN_DECISIONS.md](OPEN_DECISIONS.md)。

---

## 1. 三種排序與最終方法選擇的不一致（→ OD-1）

| 來源 | 內容 | 問題 |
|---|---|---|
| `CLAUDE.md`、`README.md`、`DECISION_REGISTER.md` | 「三種排序全保留；由設計團隊選擇最終排序方法」 | 未說明 QFD-only 是否可被選為最終方法 |
| `03_QFD_SOC_Scoring/01_計算公式與資料條件.md` §13 | 「從乘法式或加權加法式中選擇」 | 可選方法只有 M、P |
| `smpf_scoring.select_final_order`、`prioritization_output.schema.json` `final_method` | 只接受 `multiplicative_step12`／`weighted_additive_step13` | 與上一列一致 |
| `method_rules_v07.json` | `step13_is_final_ranking: false`；三種排序必須保留 | 與 v0.7 一致 |
| `05_Workflow_and_Stage_Gates/stage_gates_v06_draft.json` G4 | 「Python program computes step13 P **final ranking**」 | v0.6 舊規則（P 即最終），與 v0.7 衝突 |
| `SMPF_Quality_House_reference.png` | 「Final Design Requirement Ranking (by P_j)」、「QFD-Only Ranking (comparison)」 | 版型把 P 寫死為最終排序 |
| 決策紀錄欄位：README 要求選擇人、目標、理由、方法、權重；03/01 要求決策編號、核准角色、理由、方法、權重、版本 | `select_final_order` 只檢查 4 欄 | 程式檢查少於規格要求 |

**工程處置（未改規則）**
- 三種分數與各自獨立名次全部計算、保留（`calc.compute_prioritization` 直接呼叫原 `integrate`）。
- 可選最終方法依最具體的公式文件＋原程式＋原 Schema：僅 M、P；QFD-only 保留為比較排序。
- G4 依 v0.7 規則檢核，不採 v0.6 草稿「P 即最終」的字句。
- 系統輸出的 `final_method` 一律為 `null`，直到人類決策紀錄寫入；決策紀錄改用完整欄位 Schema `method_selection_decision.schema.json`（決策編號、版本、方法、核准角色與人員、設計目標、理由、方法版本、SOC 權重、α/β、時間、是否預註冊），再呼叫原 `select_final_order`。
- 決策中的權重必須與實際計算用的核准權重相同，否則 G4 阻擋。
- Phase 3 PDF：最終排序列標示「團隊選定方法」，不沿用參考圖的固定「by P_j」。

## 2. 工程不一致與修補

| ID | 發現 | 處置 |
|---|---|---|
| E-01 | `07_Pilot_Cases/run_synthetic_cases.py` 每次執行都覆寫自己的 `expected_calculation_output.json`，golden 檔失去檢驗意義 | 原檔不動；`tests/test_spec_integrity.py` 以不覆寫方式重算並比對 golden（兩案皆一致） |
| E-02 | 兩套證據格式：06 `evidence_record`（`deidentified_excerpt`、`status`）與 00 bundle `original_evidence`（`text`、`evidence_type`、`source_id`、`participant_id`） | 內部統一為 `evidence_item.schema.json`（超集合，保留 `evidence_type`），可無損投影回 `evidence_record` |
| E-03 | `agent_run.schema.json` 無 `blocked` 狀態（05/01、02/04 有）、無 `single_llm`（A 條件）、無 condition/時間欄位 | `agent_run_ext.schema.json` 超集合；凡原 Schema 可表達的紀錄仍同時以原 Schema 驗證 |
| E-04 | 階段命名不一：`agent_run` 用 `joint_prioritization`，閘門 JSON 用 `final_prioritization` | 引擎採 `agent_run` 命名，對照表在 `agents/domain.py` `STAGE_NAME` |
| E-05 | 06/02 列出 Execution Log 欄位但無 Schema | `execution_log_event.schema.json`；JSONL＋雜湊鏈，可偵測竄改 |
| E-06 | 品質屋需要屋頂（DR×DR），但無屋頂資料結構 | `roof_correlation.schema.json`；`null`＝未評估，不計入 h_j |
| E-07 | `structured_need` 無合併／拆分紀錄（G1 必要輸出） | 第一階段輸出封套 `stage1_output.schema.json` 的 `dedup_review`；來源定位由 Evidence ID 回查 |
| E-08 | 02/02 要求保留重要度評分者與日期，Schema 無處存放 | `importance_record.schema.json`（含 provenance） |
| E-09 | 權重核准紀錄格式未定義 | `weight_approval.schema.json` |
| E-10 | 無 Gate 報告、人工請求、人工決策 Schema | `gate_report`、`human_request`、`human_decision` Schema |
| E-11 | `normalize_intake.py`：CLI 從不傳入 evidence；未檢查案例層授權旗標 | 原檔不動；引擎讀 bundle 時在分析與外送前各檢一次授權 |
| E-12 | `00_Data_Intake/examples/synthetic_*.json` 名為 intake，實為八模組 bundle，且含 v0.8 `quality_review` 充分性欄位（G0 殘留） | 載入時忽略並記錄 load note；不設任何前置閘門 |
| E-13 | `synthetic_intake_incomplete.json` 的需求線索引用不存在的 E004、E005 | 載入時回報；保留作為負向測試資料 |
| E-14 | 合成案例的代理輸出 fixture 狀態為 `approved` | FileBackend 以 `proposed` 提供（代理不得自我核准）；非合成 fixture 若帶 `approved`，G1 退回 |
| E-15 | 合成 `run_config.json` 權重無核准紀錄 | 視為「提案」；G3／G4 要求核准紀錄。合成測試用核准一律標記 `synthetic_test_reviewer` |
| E-16 | bundle 範例的重要度以需求線索 ID（CL001）登錄，而非 UR ID | 不自動對映；G2 回報 `IMPORTANCE_MISSING`（→ OD-5） |
| E-17 | `qfd_requirement` 允許 `direction: negative` 搭配正數強度，可能把負向關係計入 h_j | G2 升級人工覆核（→ OD-6） |
| E-18 | 版本標籤混雜（CLAUDE.md 標 v0.9 與 v0.7、閘門 JSON 0.5-draft、bundle v0.8/v0.9） | 每次執行記錄 `METHOD_VERSION`、計算模組 SHA-256、Schema 版本、輸入雜湊、設定雜湊 |
| E-19 | `prioritization_output` 無 run_id／method_version／決策版本，v0.10 要求 PDF 與 Excel 以此對照 | 存於 `run.json` 與 `stage4/final_selection`；Phase 3 匯出時帶出 |
| E-20 | HoQ 需各 SOC 構面正規化值，`soc_weighted` 只回傳加權值 | 以原函式搭配 one-hot 權重取得，不重寫 (x−1)/6 |
| E-21 | G2 的 QFD-only 名次需在 SOC 前產生 | 使用原模組 `_ranks`（同一並列規則）；G4 檢查兩者一致 |
| E-22 | `__pycache__` 內含不存在的 `test_smpf_scoring_v04` 編譯檔 | 未複製 |
| E-23 | `00_Data_Intake` 檔案編號跳號（01、03） | 外觀問題，不處理 |

## 3. 公式完整性保證
- 引擎載入 `03_QFD_SOC_Scoring/smpf_scoring.py` 前比對 SHA-256（`c2edfc6a…0212`，CRLF 正規化）；不符即拒絕執行。
- 原 11 項單元測試在新測試套件內再執行一次。
- 引擎不含任何公式實作；`calc.py` 只組裝輸入、記錄使用了哪些輸入，並把計算例外轉為明確狀態（如 `minmax_undefined`），讓 Gate 停止，絕不補 0 或 1。

## 4. 缺漏元件（本階段未建）
| 項目 | 階段 |
|---|---|
| 本機審查介面 | Phase 3 |
| `SMPF_Quality_House.pdf`、`SMPF_Results.xlsx` 匯出 | Phase 3 |
| Google 表單回應匯出（CSV／XLSX）欄位對映匯入器 | Phase 4 |
| 附件登錄（雜湊、格式辨識、可讀性、唯讀保存） | Phase 4 |
| 語意層 QC（證據忠實性、僅形容詞 DR 偵測）——目前 QC 只做確定性硬檢核 | Phase 4 前需決定是否加入 |
| 評估指標計算（κ、ICC、Spearman/Kendall、Top-k）、盲評輸出包 | Phase 4 |
| Claude API 實際連線（尚無帳號、模型、資料保留政策核定；DR #7） | 待研究者設定 |

---

## 5. Phase 3 變更（2026-11-09，引擎 0.2.0）
| 項目 | 內容 |
|---|---|
| 移除 API 整合 | 刪除 Anthropic Messages API 後端與其測試；新增 `claude_code` 任務封包後端。測試檢查引擎內無 `anthropic` 匯入、無 API key、無網路模組。 |
| 子代理交換 | 引擎寫 `task.json`（指示、選擇性輸入、輸出格式），子代理寫 `output.json`；工作流程（B1/B2）與 A 條件都可暫停於 `awaiting_agent` 並續跑。 |
| 授權防護沿用 | 原「外送 API 前檢查」改為「寫封包前檢查」：Claude Code 也是外部 AI 處理。 |
| 無效輸出 | 子代理輸出非 JSON 時退回該代理重做（新封包 attempt+1），不直接升級人工。 |
| 尊重代理 abstain | 情境分析代理自報 abstain／needs_review 時保留其狀態（即時試跑發現原本會被覆蓋）。 |
| 情境分組 | 封包加入確定性 `context_groups`；無 context_id 的證據歸 `UNSPECIFIED`（即時試跑發現子代理因此 abstain）。 |
| 語意 QC | `smpf-quality-checker` 的發現只成為可豁免的升級議題，不能改領域答案；預設關閉（OD-16）。 |
| 匯出 | PDF 主頁依參考圖；**偏離參考圖一處**：最終排序列標示團隊選定方法，Step 13 列改稱「Weighted-Addition Score」，不寫死「Final … by P_j」（OD-1）。Excel 公式改用 Excel 與 pycel 皆可計算的寫法（逐項乘加、`SUMPRODUCT(ISNUMBER()*(…>…))+1` 競賽名次），pycel 重算結果與系統值一致。 |
| 本機介面 | 標準函式庫 HTTP 伺服器，只綁 127.0.0.1、檢查 Host、POST 需權杖；決策記錄管道 `ui`。 |
| 權限設定 | 建議的 `.claude/settings.json` 因 Claude Code 自動模式禁止自我修改權限而未寫入，改列於 `docs/CLAUDE_CODE_WORKFLOW.md` §3 由使用者決定。 |

---

## 6. 引擎 0.3.0 驗收修補（2026-11-09）
來源：同日端對端驗收發現的四項問題。研究規則、公式與代理權限未改。

| 問題 | 修補 | 驗證 |
|---|---|---|
| 退回修正後，舊的 Gate 核准仍顯示為現行（UI、追溯讀得到） | 退回時協調代理為該 Gate 及之後的核准追加 `superseded` 版本（舊版本保留），並記 `approval_superseded` 日誌事件；所有讀取改經 `current_approval()`。`advance` 會自動修補 0.3.0 前的執行（run A 已修補並留痕） | `tests/test_acceptance_fixes.py` TestSupersededApprovals |
| 代理把「沒有矛盾」寫進 conflicts，造成假的衝突議題 | conflicts 改為結構化物件 `{kind, description, evidence_ids, subjects}`；`evidence_contradiction` 至少引用兩筆證據；陳述「無衝突」的條目退回代理重做（不刪除、不升級）。提示詞 v2 明訂無衝突時回 `[]`。預先撰寫的 fixture 檔仍接受舊字串 | TestStructuredConflicts |
| 人工決策缺少「由誰、依何指示紀錄」 | 決策必填 `channel` 與 `provenance`；Claude Code 轉錄必附指示原文與 SHA-256；CLI 偵測 `CLAUDECODE` 後拒絕以 `cli` 管道記錄；`synthetic_test_reviewer` 不得用於真實案例；Excel 決策表與 PDF 附頁顯示紀錄方式 | TestDecisionProvenance、test_cli |
| 相同輸入下代理分類不一致 | 無法消除（訂閱子代理不能設 temperature／seed）。改為偵測並交人：①代理列出其他可能主分類 → 強制 needs_review；②選用的獨立重複作答比對（OD-18） | TestClassificationStability |

其他：提示詞版本 v1 → v2（`prompt_version` 雜湊隨之改變）；`SCHEMA_VERSION` → `spec-v0.10+eng-0.2`；新增兩個證據完整的合成驗收案例 `data/cases/SYN_C_SLEEP_COMPLETE.json`、`SYN_D_ACTIVITY_COMPLETE.json`（全為虛構，由 `tools/make_synthetic_acceptance_cases.py` 產生）；設定 `configs/acceptance_complete_synthetic.json`。
`.claude/skills/smpf-step/SKILL.md` 的對應文字更新被自動模式擋下，建議內容見 `docs/CLAUDE_CODE_WORKFLOW.md` §4。

---

## 7. 引擎 0.3.1：G1 退回修正後（2026-11-09）
來源：使用者對 SYN_C／SYN_D 確認 G1 REQUEST_REVISION。研究規則、公式、Gate 與代理權限未改；SOP 原文未改。

| 項目 | 變更 | 驗證 |
|---|---|---|
| 修正版 fixture | `SYN_*_COMPLETE_V2.json`（bundle `v0.10-synthetic-acceptance-2`）修正證據來源、情境歸屬與線索→證據連結；v1 檔與產生器不動，作為負向測試。逐項變更見 `data/cases/SYNTHETIC_ACCEPTANCE_V2_CHANGELOG.md` | `tests/test_acceptance_fixtures_v2.py`（v1 位元組不變、v2 可重現、焦點團體逐人登錄、主持人摘要＝researcher_inference、問卷附題目、線索只引可用使用者證據、保留預埋衝突） |
| 提示詞 v3 | `structure_needs` 依 SOP 01 示例與 SOP 02「UR＝WHATs、DR＝HOWs」：UR 寫使用者需求，不寫具體介面元件／機制／參數；參與者提出的解法留在 `ambiguity_note`「solution idea for Stage 2」；不同情境的相反偏好不合併、不刪除。新增 `semantic_qc` 任務說明 | TestPromptV3 |
| 語意 QC 代碼 | 新增可豁免升級代碼 `SOLUTION_AS_NEED`（G1：UR 寫成設計要求） | TestPromptV3 |
| Windows 路徑長度 | 即時執行時 runs 目錄過深，寫第一個任務封包時 `WinError 206` 中斷（兩個中斷的執行保留於 scratchpad，日誌鏈完整）。`init_run` 先檢查路徑預算，過深即在寫入前拒絕 | TestRunPathBudget |

原 C／D 執行：G1 記錄 `request_revision`（target stage1，轉錄來源含指示原文與 SHA-256），以 `--no-advance` 保留不續跑，作為 v1 fixture 的負向測試；修正在新執行（v2 fixture、設定 `configs/acceptance_complete_synthetic_v2.json`）完成。

---

## 8. 引擎 0.3.2：G1 逐項人工裁決（targeted revision，2026-11-09）
依據：05/02 第 4–5 步。核准人可以接受、要求修訂、明確不評估或暫停，系統要保留原提議與裁決之間的差異；修改由原負責代理處理，完成後回同一 Gate 重驗。使用者要求不要重跑整個 Stage 1。研究規則、公式、OD-18 都未修改。

| 步驟 | 機制 |
|---|---|
| 1. 要求修訂 | 在 G1 選 `request_revision`，並附 `payload.revision_scope = "targeted"`。協調代理會開一張 `adjudication` 請求，內容是同樣的待決議題，並引用受審提案的版本（`base_ref`）。這一步不改變任何資料。 |
| 2. 人工逐項裁決 | 用 `provide_input` 送出 `g1_adjudication`，分三類：<br>• **UR**：每個 UR 選 `keep`、`revise`、`split` 或 `exclude`，且一律要寫理由。`revise` 可改的欄位只有文字、主／次分類、移除證據、新增可用的使用者證據。`split` 只能分配原 UR 的證據。<br>• **衝突**：選 `real_conflict_keep_both`、`context_dependent_difference`、`participant_difference`、`insufficient_evidence` 或 `not_a_conflict`。<br>• **其他議題**：只能 `accept` 可豁免的議題。<br>引擎會檢查覆蓋：只要有一項待決議題沒有對應的人工裁決，整份裁決就被拒收；捏造或不可用的證據 ID 也會被拒收。 |
| 3. 代理只套用裁決 | 由需求結構化代理執行 `revise_needs` 任務：只發一個封包，不做重複作答，也不重跑情境分析。封包只帶受裁決 UR 所引用的證據。 |
| 4. 確定性忠實度檢查 | G1 依「原提案＋人工裁決」逐欄比對修訂結果。以下情形會以 `return` 退回代理：<br>• 有 UR 未依裁決修改（ADJUDICATION_NOT_APPLIED）；<br>• 未受裁決的 UR 被改動、新增或刪除（UNADJUDICATED_UR_CHANGED／ADDED／REMOVED）；<br>• 原本回報的衝突被刪除（CONFLICT_DROPPED）。<br>已經人工裁決的衝突改記為資訊（CONFLICT_ADJUDICATED），以衝突種類加證據集合比對，所以換句話說的同一衝突也能對上。 |
| 5. 同一 Gate 重驗 | 語意 QC 只重審修訂後的版本。它的封包會附上人工裁決，並要求它不要重新爭論已裁決的點。G1 通過後才進入 Stage 2。 |

紀錄位置：
- 原提案仍保存在 `stage1/needs` 的舊版本。
- 裁決存在 `human/G1/adjudication`，內含請求、基準版本、裁決者、指示 SHA-256 與逐項裁決。
- 日誌事件：`adjudication_requested`、`human_input_recorded`、`targeted_revision_requested`、`gate_revalidation`。

報告：`python -m smpf_mas adjudication-report <run_dir>` 會輸出 Markdown 報告和 JSON 決策範本。報告只複製執行內已存的證據原文與代理輸出；衝突類型依證據的情境／參與者標記自動歸類，並註明僅供參考。

權限：`need_structurer` 增加讀取自身先前輸出與 `human/G1/adjudication` 的權限，`human` 增加寫入 `human/G1/adjudication` 的權限。協調代理只讀版本參照，不讀領域內容。

測試：`tests/test_g1_adjudication.py`。

**0.3.3 部分裁決**：人可以分多次訊息裁決。每一次的裁決都以 `provide_input` 送出，內容是 `{"g1_adjudication": {...}, "partial": true}`。

- 部分裁決會逐項驗證，並寫入決策紀錄與日誌（`human_input_recorded`，partial=true，附仍待裁決的議題清單）。
- 部分裁決不會改動任何領域資料、不會豁免任何議題，也不會啟動任何代理；裁決請求維持開啟。
- 最後一次不帶 `partial` 的送出，會和先前的部分裁決合併（同一個 UR 或議題以較晚的決定為準，較早的決定仍保留在紀錄中），並且必須涵蓋所有待決議題，之後才會啟動 targeted revision。
- 測試：`TestPartialAdjudication`。

**0.3.4 拆分部分的次分類**：fidelity 檢查原本只比對拆分後各部分的文字、證據與主分類；現在也比對次層次與次面向（裁決未給即應為空）。若代理漏掉或自行加上次分類，會回報 `ADJUDICATION_NOT_APPLIED`。測試：`test_split_part_secondary_tags_are_checked`。

**0.3.5 G1 重檢的語意 QC**：驗收時 C、D 兩案在 targeted revision 後的 G1 重檢中，語意 QC 封包被識別碼防護擋下（`long_digit_sequence`）。觸發的是 `stage_output.targeted_revision.request_id` 內的引擎請求編號（`REQ-G1ADJ-20261109T…`，日期被視為 8 位數字），不是個案資料。測試因為 `semantic_qc` 關閉而沒有覆蓋到這條路徑。

- 修正：語意 QC 封包的 `stage_output` 不再包含引擎的 `targeted_revision` 簿記；人工裁決內容仍以 `human_adjudication` 提供。識別碼防護本身不變。
- 新增 `retry-semantic-qc <run_dir> --request <id> --reason …`：只適用於唯一議題是 `SEMANTIC_QC_NOT_PERFORMED` 的 Gate 請求。引擎撤回該請求（狀態 `withdrawn`，不是人工 resolved）、在同一個 Gate 重做語意 QC 與檢核，並記錄 `semantic_qc_retry` 事件。這個操作不豁免任何議題，也不代替任何人決定；有其他議題的請求會被拒絕。
- 測試：`TestSemanticQCAfterAdjudication`、`TestSemanticQCRetry`。

**0.3.6 更正過時註記**：targeted revision 只改裁決點名的欄位，`ambiguity_note` 原樣保留，所以裁決後註記可能與裁決矛盾。驗收時 D UR05 的註記仍稱已移除的 E18 是證據，D UR10 的註記仍引用已刪除的措辭。

- `revise` 裁決新增 `correct_note`：由人說明註記哪裡過時。需求結構化代理只改寫那些句子，其餘逐字保留，不得加入新的詮釋或證據。
- fidelity 檢查：有 `correct_note` 時註記必須改變，否則回報 `ADJUDICATION_NOT_APPLIED`。文字、分類與證據仍逐欄鎖定。註記內容本身由 G1 語意 QC 複查。
- 沒有 `correct_note` 的 UR，註記照舊不改。
- 測試：`test_correct_note_is_validated_and_checked`。

**0.3.7 多輪裁決的衝突判定**：G1 重檢原本只讀最近一輪的裁決。前一輪由人判定的衝突（例如 `participant_difference`），在下一輪只靠 `workflow/waivers` 擋下，報告顯示成 `AGENT_REPORTED_CONFLICT … waived_by_human`，判定類型因此遺失；語意 QC 也看不到前一輪的判定。驗收時 D 的 G1 第 4 次檢核就是這種情況：結果正確（依據使用者第 1 輪的明確判定），但標示不正確。

- 修正：沿 targeted revision 鏈收集每一輪裁決，最新一輪在前。衝突以人的判定呈現為 `CONFLICT_ADJUDICATED`。語意 QC 封包附上所有輪次的衝突判定，並以 `earlier_need_decisions` 附上前幾輪的 UR 裁決。
- D 的第 4 次報告保留原樣（不可變紀錄），其 waiver 紀錄指向第 1 輪裁決請求（`via: g1_adjudication`）。
- 測試：`TestRulingsAcrossRounds`。

## 9. 平行工作流整合（2026-11-09，引擎 0.3.7＋）
分工與檔案所有權見 [PARALLEL_WORKSTREAMS.md](PARALLEL_WORKSTREAMS.md)。以下只新增模組、測試，以及幾處修正；公式、閘門規則與代理權限都沒有改。

| 項目 | 內容 |
|---|---|
| G2 審查報告 | `g2_adjudication.py`（唯讀）；`adjudication-report` 也能處理 G2 |
| E-1 G2 逐項修訂（引擎 0.4.0） | 研究者另行授權、範圍受限（只限人指定的關係值與 DR 文字），在 session smpf-mas-86 實作：`g2_targeted.py`、`workflow.py`、`agents/*`、`prompts/tasks.md`、`stage2_output.schema.json`、`tests/test_g2_targeted.py`。權限變更：`memory.py` ACL 讓 QFD 轉譯代理讀自己的 `stage2/requirements` 與 `human/G2/revision`，human 可寫 `human/G2/revision`（同 G1 0.3.2 模式）。格式與檢查見 [G2_ADJUDICATION.md](G2_ADJUDICATION.md) §3 |
| G3/G4 與匯出測試 | 兩組獨立合成 fixture（`tests/fixtures/g34/`），期望值以分數直接寫在測試裡；14、36、100 個 DR 的版面測試 |
| 敏感度 | `sensitivity.py`：只變動 α，呼叫鎖定版本的 `integrate`；描述性，不進正式交付（OD-21） |
| Phase 4 匯入 | `intake/`：Google 表單 CSV／XLSX、附件登錄、同意篩選、去識別、依宣告類型擷取、資料包＋manifest、追溯檢查（OD-23） |
| Phase 4 評估 | `evaluation/`：公平性、消融完整性、客觀指標（κ、ICC(2,1)/(3,1)、ρ、τ-b、Top-k）、盲評匯出＋洩漏掃描、評分匯入（OD-22） |

整合修正（由 B 的測試找到）：
- **B-1**：XLSX 名次公式原本用嚴格 `>`，計算模組則把差距 1e-12 內的值視為並列。重算結果因此可能不同，一致性欄卻仍顯示「一致」。修正為加 `+1E-12`，一致性欄也比對名次。
- **B-2**：團隊選定方法下的並列沒有標示（03/01 要求標示）。修正為 PDF 顯示共同名次加「（並列）」，XLSX 新增「團隊選定方法並列標示」欄（OD-20）。
- **B-3**：PDF Output 框在約 70 個 DR 以上時畫出頁面。修正為把框限制在頁內，放不下時指向附頁 A。測試檢查頁外沒有任何文字。
- **B-4**：最終方法決策的權重和不為 1 時丟出 `ValueError`，`decide` 因此中止並顯示 traceback。修正為改丟 `DecisionError`（`workflow._validate_method_decision`）。

尚未處理：G2 的 `explicitly_not_evaluate` 接受 UR，但 `compute_qfd` 不讀 UR，決策實際無效果（OD-19）。
- **B-5**（2026-11-09 目視檢查發現）：DR 少、屋頂矮時，PDF 屋頂圖例（Strong／Weak 符號、「空白＝未評估」）會被 WHATs 表頭蓋住；文字抽取得到，所以文字測試沒抓到。修正為圖例改兩欄、從屋頂頂端往下排，屋頂最小高度設為 6 行。測試：`tests/test_integration_fixes.py::TestRoofLegendLayout`。

**執行備份**：`tools/backup_runs.py` 產生 zip，附逐檔 SHA-256 manifest，存放於 `backups/runs/`（已列入 `.gitignore`）。打包時確認來源靜止，打包完重算雜湊。還原驗證項目：逐檔雜湊、SQLite integrity_check、日誌雜湊鏈、引擎能重新開啟。測試：`tests/test_backup_runs.py`。C/D 兩個執行在 G2 第 4 次檢核時的備份已驗證通過。

## 10. 研究者核准規則的實作（2026-11-09，引擎 0.4.2–0.4.3）
| 版本 | 內容 | 實作者 |
|---|---|---|
| 0.4.1 | E-1 加上屋頂理由更正（只改 rationale） | smpf-mas-86 |
| 0.4.2 | `g2_targeted.covered()`：`roof:a~b` 議題可由同一配對的理由決定回答 | smpf-mas-86 |
| 0.4.3 | RD-OD19：G2–G4 拒絕對 UR 標不評估，改為從 G1 逐項移除；RD-OD19a：Stage 2 欄位沿用＋`check_column_drop`；RD-OD21：`formal_evaluation` 凍結檢查 | 本 session 子代理 |
| 整合 | G2 報告加入退回 G1 選項；`adjudication-report` 支援 `ur_removal` 請求；UI 在 G2–G4 只列 DR 排除；RD-OD20a 顯示順序；RD-OD23 匯入驗證 | 本 session |

**資料包完整性（2026-11-09，RD-R1-20261109）**：v0.10 資料包為不可修改的鐵則（含專案根目錄副本、換行字元）。逐位元組比對 74 個資料包檔案，發現並處理三項偏差：
- 本 session 曾直接執行 `07_Pilot_Cases/run_synthetic_cases.py`，覆寫兩個 `expected_calculation_output.json`（只改換行字元）。smpf-mas-86 已還原成資料包原檔。之後只 import `run()`。
- OD-19～23 的決議附加在 `DECISION_REGISTER.md` 檔尾，並改了原有行的換行字元。已還原成資料包原檔，附加內容原文移入 [DECISION_REGISTER_SUPPLEMENT.md](DECISION_REGISTER_SUPPLEMENT.md) §1。
- 兩個 `cpython-313.pyc` 未複製（E-22），維持只回報、不補複製。

目前另 72 個資料包檔案與專案副本逐位元組一致。專案內產生的 `__pycache__`（14 個資料夾、92 個 cpython-312 檔）已清除。測試一律以 `python -B` 執行（RUNBOOK §1）。

已知限制：從 G4 `method_selection` 請求不能退回 G1；已開啟的移除請求不能撤回；`qfd_requirement` schema 要求至少一個 `linked_need_ids`，所以移除 UR 後失去所有連結的 DR 由 G2 議題呈現，不報 `SCHEMA_INVALID`。

## 11. 語意 QC 效率（2026-11-09，引擎 0.4.5，RD-Q1/Q2/Q3-20261109）
| 項目 | 實作 | 測試 |
|---|---|---|
| Q-1 分組 | `issue_groups.py`：開啟議題依 DR／UR／Evidence 分組，保留 issue ID 與決定歷程；G2 報告第 1A 節；`issue-groups` 指令 | `tests/test_qc_rounds.py` |
| 逐輪追蹤 | `qc_rounds.py`：新增／延續／重新開啟／重複、解決去向、阻擋／建議性／其他、人工負擔、首輪覆蓋代理指標；`qc-rounds` 指令 | `tests/test_qc_rounds.py` |
| Q-2 逐項清單 | `qc_scope.py` 產生各階段清單；`prompts/tasks.md` semantic_qc 檢查要點；prompt 標籤 `semantic_qc@v4`；輸出加 `checklist_results`；覆蓋不完整＝`incomplete`＝未執行 QC | `tests/test_qc_scope.py`、`tests/test_qc_q2q3.py` |
| Q-3 變更影響 | 有完整基準審查時，修訂後只審變更與受影響項目；放行前對目前版本做一次獨立的全範圍審查（`QualityChecker.qualifies_for_approval`）；0.4.5 前的紀錄不能當放行前審查 | `tests/test_qc_q2q3.py`、`tests/test_g1_adjudication.py::finish_qc` |
| SOC 評分來源 | 匯出：xlsx SOC 工作表第 M 欄「評分來源」、pdf SOC 區「Rating source」列（P1 人工審查 vs 代理候選） | `tests/test_soc_provenance_exports.py` |

不變：Gate 門檻；不自動接受或核准；QC 代理權限。

**2026-11-10 補充**：
- **QC 不可略過**（RD-QC4-20261110）：`SEMANTIC_QC_NOT_PERFORMED` 改為不可接受；G3 審查對象納入人工 SOC 評分（P1），新評分在放行前必經 QC。測試：`tests/test_qc_q2q3.py`（TestQCCannotBeBypassed、TestG3HumanRatingsAreQCed）。
- **D 的 G3 重新發出請求**：`reissue-request` 由 smpf-mas-86 依研究者指示實作與執行（`tests/test_reissue_request.py`）。
- **執行鎖**：`decide`、`retry-semantic-qc`、`reissue-request` 補上執行鎖，並在結束時關閉該執行，原本只有 advance、export 與 UI 持鎖。測試：`tests/test_cli_locks.py`。
- **案例所有權**（RD-OWN-20261110）：C、D 只由 smpf-mas-86 寫入。

## 12. 引擎 0.4.7：沙箱、run 擁有權、QC 一致性（2026-11-11，RD-RG-20261110）

研究者第 14 輪指示 Workstream C（smpf-mas-82）。在隔離的開發副本完成，C、D 都停下時一次置換；live run 沒有被寫入。

| 項目 | 內容 | 測試 |
|---|---|---|
| 沙箱 | `run.json` 的 `tasks_dir` 是絕對路徑，副本推進時會把任務封包寫回原 run（2026-11-10 事件）。`open_context` 改用 `runguard.bound_backend_spec`：目錄在 run 內 → 不變；是本 run 的 `agent_tasks` 但 run 被複製 → 只在記憶體中改綁到副本自己的 `agent_tasks`（不改寫 run.json）；其他外部目錄 → 拒絕開啟 | `tests/test_runguard.py`（TestSandboxBinding） |
| run 擁有權（選用） | run 目錄有 `run_owner.json`（擁有者的 Claude Code 工作階段 ID）時，`run_lock` 在取得鎖前檢查：其他 Claude Code 工作階段一律拒絕；研究者自己的終端機與本機 UI 放行；副本不受限。轉移須附理由，只能由擁有者或研究者的終端機執行，歷程保留。沒有該檔的 run 行為不變 | `tests/test_runguard.py`（TestRunOwnership） |
| QC 一致性分析 | `qc-consistency`：完整審查之間在未變內容上的一致性、部分範圍與完整審查的一致性、finding 延續、首輪偵測；sqlite 唯讀，不新增讀取紀錄。結果見 `docs/QC_CONSISTENCY_20261111.md` | `tests/test_qc_consistency.py` |

整合：`workflow.open_context`、`runlock.run_lock`、`cli.py`（`qc-consistency`、`claim-run`、`release-run`、`run-owner`）、`__init__.py`（0.4.7）；新檔 `runguard.py`、`qc_consistency.py`。完整測試 348 項。

不變：Gate 門檻、公式、紀錄格式、代理權限；`run_owner.json` 不屬於共享記憶，也不進雜湊鏈日誌。

## 13. 引擎 0.4.8：QC 改進 A（2026-11-11，RD-QCA-20261111）

研究者核准：「QC 改進項目 A：同意」，並要求先完成測試再整合。在開發副本完成；C、D 停在人工決定、沒有待處理封包時一次置換。

| 項目 | 內容 | 測試 |
|---|---|---|
| qc-checklist-2 | `qc_scope.design_detail_hints`：逐項清單加上 `attention`，列出點名介面元素、入口、狀態的子句，以及是否已有假設標示。item ID 與順序不變 | `tests/test_qc_checklist2.py` |
| prompt v5 | `prompts/tasks.md` 追加設計細節檢查段落（只追加、CRLF）；`TASK_PROMPT_LABEL` 改為 v5。代碼、輸出結構、Gate 規則不變；v4 紀錄仍符合放行條件 | `tests/test_qc_checklist2.py`、`tests/test_qc_q2q3.py` |
| 首輪評估工具 | `tools/qc_firstpass_eval.py`：以唯讀方式讀取 run，建立沙箱封包並計分；`--out` 不可在 run 內 | `tests/test_qc_firstpass_eval.py` |

評估結果（C 的 v1，各跑一次）：首輪涵蓋 v4 為 2/16，v5 為 7/16。屋頂兩版都是 0/5。詳見 `docs/QC_CONSISTENCY_20261111.md` §7。

不變：Gate 門檻、放行前完整審查、人工決定、finding 代碼與輸出結構、代理權限。

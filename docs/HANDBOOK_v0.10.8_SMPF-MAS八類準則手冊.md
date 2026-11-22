# SMPF–MAS 八類準則手冊 v0.10.8

開發用準則整合版｜2026-11-21｜引擎 0.10.0｜決議編號 RD-V0108-20261121

## 版本與適用

- 本版依研究者 2026-11-21 的指示（11 項）修訂，並經研究者後續指示取消 DR≤25 上限（RD-V0108-DRLIMIT-20261121）；**狀態：開發實作完成，手冊本身尚待研究者核定**。所有門檻、錨點與規則仍屬開發試行，不得宣稱已經實證驗證。
- v0.10.8 是 v0.10.7 的超集合：v0.10.7 的規則全部保留，本冊只列出變更與新增。**v0.10.7 保留為歷史參考**（研究者 2026-11-17 手冊；引擎落實見 `docs/V0107_RULES_IMPLEMENTATION_20261117.md` 與 `smpf_mas/prompts/rules_v0107.md`）。
- 逐 Run 選用：實驗設定 `handbook_rules: "v0.10.8"`，建立 Run 時寫入 `run.json`，執行中不變。v0.10 與 v0.10.7 的 Run 行為逐字不變（可重現）。
- v0.10 資料包（00–08 資料夾、根目錄 CLAUDE.md、README、DECISION_REGISTER、PACKAGE_COMPLETENESS 與 v0.10 docx 手冊）未修改。

## 不變的核心

- 四階段：需求探索與雙層分類 → QFD 需求轉譯 → SOC 心理支持價值評估 → QFD–SOC 整合與排序；13 個原操作步驟；G1–G4。
- 七代理與分層權限：情境分析、需求結構化、QFD 轉譯、SOC 評估、品質檢核、協調治理、優先排序。不新增代理。
- 公式（釘選計算模組，SHA-256 c2edfc6a…，未改）：
  - h_j = Σ_i (k_i × r_ij)
  - Q_j = (h_j − h_min) / (h_max − h_min)（同一案例有效且已評估的 DR 集合）
  - S_j = Σ_d [w_d × (x_jd − 1) / 6]，x 為 1–7 整數，Σw_d = 1
  - M_j = Q_j × S_j：**主要聯合排序**
  - P_j = αQ_j + βS_j，α + β = 1：**補充敏感度分析**
  - QFD-only、M、P 三種排序全部計算；最終方法由設計團隊以決策紀錄核准，Claude 不代選。

## 第一類　研究定位與流程（01_Project_Brief）

- 四階段與 13 步驟不變。新增「跨 Gate 變更傳遞」為貫穿四個 Gate 的治理規則（見第五類）。
- 正式交付仍只有 `SMPF_Quality_House.pdf` 與 `SMPF_Results.xlsx`；系統內部 JSON 與 Execution Log 不屬交付。

## 第二類　方法規則（02_SMPF_Method_Rules）

### G1 證據完整性與需求結構化

| 規則 | 內容 |
|---|---|
| 證據稽核 | 每筆授權證據一筆分析狀態：產生新 UR／支持既有 UR／情境資訊／研究範圍外／需人工判斷；列出對應 UR；未產生 UR 者必須寫明理由；標示是否含心理支持訊號 |
| 一致性 | UR 引用的證據與證據稽核雙向一致；每項 UR 至少有一筆「產生新 UR」的證據 |
| 覆蓋報告 | G1 報告記錄授權證據數、被有效 UR 引用數（描述性，無門檻）、各狀態數量，以及每筆未被引用證據的原因 |
| 低頻心理支持 | 含心理支持訊號卻被列為情境資訊或範圍外的證據，交人工確認（不因只有一位受訪者提到而刪除） |
| UR 紀錄 | 每項 UR：原始 Evidence ID、需求敘述、本能／行為／反思分類、造形／功能／使用／情感分類、兩層分類各自的理由、以證據為本的依據說明 |
| 數量 | **取消正式 UR 不得超過 20 項的上限**（提示詞、Schema、驗證器、Gate 規則、匯出全部移除）；也沒有最低數量 |
| 合併 | 只有核心目的與意義真正重疊（同一核心目的、使用情境、預期結果）且不失資訊時才合併；不得為了任何數字合併或刪除有效需求 |
| 語意檢核 | G1 語意檢核封包附上所有被稽核證據的原文（不只 UR 引用的證據），讓檢核者能對照原文確認每筆稽核狀態 |

### G2 使用者需求重要度 k

- k 為 1–5 整數，可使用完整量尺；沿用 v0.10.7 候選錨點（1 次要偏好 … 5 關鍵需求，須試行校準）。
- 依「需求未被滿足時的後果」評分：功能、操作／流程、心理支持三類後果（`unmet_consequences`），至少一類有證據支持才可給分；提及頻率只作輔助（`frequency_note`），不得作為唯一依據。
- 每個分數記錄支持證據與理由；不人為分散到五個等級，也不人為集中；分布只做描述性報告。
- 人工覆核與核准程序不變（開發與試行：每筆候選由人接受或改分）。

### G2 需求轉譯

- 轉譯鏈：Evidence → 結構化 UR → 功能目標 → 一項主要、可測試的 DR → 可觀察的驗收條件。
- 每項 DR：回應的 UR、功能目標（`functional_objective`）、主要設計要求（`principal_requirement`）、可觀察驗收條件（`verification_criteria`）、支持證據；`evidence_basis` 分開記錄使用者證據、設計推論、未驗證的技術假設。
- 不產生沒有依據的技術能力；未驗證技術假設交設計團隊確認；沒有使用者證據的 DR 交人工決定；部分或未回應的 UR 在覆蓋表列明缺口。

### G2 QFD 關係矩陣

- 只接受 0、1、3、5、7、9。0＝已評估且確認沒有正向關係；null＝未評估，**永不默默轉成 0**，h_j 不計算。
- 保留合理的 0；不設最低非零關係數。DR 與 UR 引用同一證據卻評 0 的格子交人工確認（稀疏矩陣檢視）。
- 每個正向關係記錄：UR 目標、DR 機制、Evidence ID、強度理由。負向影響與 DR–DR 衝突分開記錄（負向影響表與屋頂），不進主矩陣。
- 核准後的關係值變更由引擎重算 QFD（見第五類）。

### G3 SOC 心理支持評估

- 可理解性、可管理性、意義感各 1–7 分；n = (x − 1)/6；核准的 SOC 權重程序不變。
- 每個 DR 三個構面獨立評估；每個評分在系統層級紀錄中說明以證據為本的理由並引用鏈上證據；沒有證據就是棄權，**不得以 4 或任何值取代缺漏證據**。
- 分開記錄：候選分數、核准分數（G3 核准涵蓋）、人工評分、棄權、模擬（開發用）分數。模擬分數只能在試行沙盒中出現，永遠不進入正式 G4 計算；正式 Run 的人工評分要有證據或明示為系統層級判斷。
- 一致性：同一證據經同一類連結支撐兩個 DR 時，意義感應一致處理（都評或都棄權）；不一致交人工，棄權在人工決定前保留。
- 正式完成 G3 前仍需必要的人工核准。

### G4 QFD × SOC 計算

- 公式與主要方法不變：M 為主要聯合排序，P 為敏感度分析。
- 新增（描述性，不自動改變任何已核准的評分、公式或排序）：正規化穩健性（Min–Max 對照最大值縮放與名次百分位）、α/β 情境（依 Run 設定的明確 α 清單）、k／r／SOC 一步擾動的名次變動、top-k 重疊與 Kendall τ-b／Spearman ρ、高 QFD／低 SOC 旗標（本案相對位置）、相對零值說明。
- 以確定性程式獨立驗算所有數值、並列與名次（精確分數運算，不呼叫釘選模組），不一致即阻擋 G4。

## 第三類　計算程式（03_QFD_SOC_Scoring）

- 釘選計算模組與 SHA-256 不變；`smpf_mas/verify_calc.py` 為獨立驗算；`smpf_mas/robustness.py` 為穩健性分析。
- 權重的有理數解讀：0.3 → 3/10、0.3333333333333333 → 1/3（浮點雜訊範圍內），使數學上相等的分數精確並列。

## 第四類　代理角色與權限（04_Agent_Roles_and_Permissions）

- 七代理與權限不變。子代理說明（`.claude/agents/`）與任務封包（`smpf_mas/prompts/rules_v0108.md`）加入 v0.10.8 規則；v0.10.8 封包中改寫 v0.10.7 的 UR 上限句子，代理不會看到任何 UR 數量上限。
- 新增唯讀角色 `dependency_tracker`（共用記憶體權限表）：只讀內容指紋，只寫自己的相依快照，不決定任何事。
- 議題權限分級表（`configs/decision_authority.v1.json`）納入全部 v0.10.8 代碼；分類、SOC 等研究內容不列 L1。

## 第五類　流程與 Stage Gate（05_Workflow_and_Stage_Gates）

### 跨 Gate 變更傳遞

| Gate | 核准所依內容 |
|---|---|
| G1 | 證據、UR（文字與證據）、雙層分類 |
| G2 | G1 的 UR、k、DR（文字與明細）、關係值 r |
| G3 | G2 的 DR 與 Q、SOC 評分（含人工評分）、SOC 權重 |
| G4 | G3 的 S、α/β、設計團隊方法決策 |

- 核准時記錄內容指紋；目前內容改變時該核准變為「過期」，下游為「上游無效」；歷史核准保留為紀錄，不代表目前有效。
- 引擎把受影響的核准標為已取代（歷史保留），重算受影響的數值，回到同一 Gate 重新驗證；只改 k 或 r 而 DR 未變時，SOC 評估不重跑，直接在 G3 重新驗證。
- 相依變更使 G4 重新驗證時，設計團隊須在新排序上重新確認方法（`METHOD_DECISION_STALE`）；歷史決策不自動授權修改後的版本。
- 人工決定一律回到同一 Gate 獨立重檢。
- **FINAL 條件**：四個 Gate 目前皆有效、Run 完成、有設計團隊決策、沒有確認錯誤、沒有缺少的必要證據、沒有待決人工請求、沒有模擬值、不是沙盒。任一不符即不得標示為正式最終結果。

### 新增 Gate 代碼（摘要）

| Gate | 代碼 | 處理 |
|---|---|---|
| G1 | EVIDENCE_AUDIT_MISSING／INCOMPLETE／INVALID／INCONSISTENT、UR_CLASSIFICATION_REASON_MISSING、UR_JUSTIFICATION_MISSING | 退回需求結構化代理 |
| G1 | EVIDENCE_NEEDS_HUMAN_REVIEW、EVIDENCE_OUT_OF_SCOPE、EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED | 交人工（可接受） |
| G1 | EVIDENCE_CONTEXT_ONLY | 紀錄 |
| G2 | DR_CHAIN_INCOMPLETE、DR_USER_EVIDENCE_OFF_CHAIN、DR_TECHNICAL_ASSUMPTION_INVALID、RELATION_NOTE_INCOMPLETE、RELATION_VALUE_INVALID | 退回 QFD 轉譯代理（RELATION_VALUE_INVALID 不可豁免） |
| G2 | DR_USER_EVIDENCE_MISSING、DR_TECHNICAL_ASSUMPTION_UNVERIFIED、RELATION_ZERO_REVIEW | 交人工／設計團隊 |
| G3 | SOC_SCORE_WITHOUT_EVIDENCE、SOC_SIMULATED_VALUE（沙盒外） | 退回或阻擋，不可豁免 |
| G3 | SOC_MEANINGFULNESS_INCONSISTENT | 交人工 |
| G4 | CALC_VERIFICATION_MISMATCH、METHOD_DECISION_STALE | 阻擋 |
| G4 | HIGH_QFD_LOW_SOC_FLAG | 紀錄（供設計團隊參考） |

## 第六類　資料 Schema 與證據（06_Data_Schemas_and_Evidence）

- `stage1_output`：`evidence_audit`；`ur_details` 增 `classification_rationale`、`justification`。
- `stage2_output`：`dr_details` 增 `functional_objective`、`principal_requirement`、`verification_criteria`、`evidence_basis`；`relation_notes` 增 `ur_objective`、`dr_mechanism`、`strength_rationale`。
- `importance_proposal`：增 `unmet_consequences`、`frequency_note`。
- `experiment_config`：`handbook_rules` 增 `v0.10.8`；`ur_limit_policy` 增 `UR-NO-LIMIT-v0.10.8`。
- 以上欄位在 Schema 中為選填，只在 v0.10.8 任務封包的輸出契約中必填，v0.10.7 封包不變。
- 引文出處：v0.10.8 預設證據感知歸屬（看引文所在句子的引用組，緊貼前方的編號為明確宣告）；所有 Run 的目前完整性檢核也改用此規則。歷史錯植議題保留在議題登錄，僅在獨立驗證與重檢一致時標為「已修正並驗證」。

## 第七類　試行案例（07_Pilot_Cases）

- 合成案例的黃金值以獨立驗算重現（回歸測試）。
- DEV2_AC_INTERVIEW8：以同一份經確認的匯入資料包在 v0.10.8 下重跑；遇到需人工核准的 Gate 即停止，不由 Claude 補造人工核准。6 筆歷史引文錯植以 `attribution-audit` 對照原始證據驗證。

## 第八類　評估規範（08_Evaluation_Protocol）

- 單一 LLM（A 條件）封包尚未更新 v0.10.7／v0.10.8，建立 A 條件的 v0.10.7／v0.10.8 Run 會被拒絕，避免 A/B 使用不同的 Structured I/O；正式 A/B 比較前需研究者決定並更新。
- 記憶查詢消融、共用基礎設施、公平比較規範不變。

## 待研究者核定或決定

1. 是否核定本手冊 v0.10.8（含取消 UR 上限、證據稽核、轉譯鏈欄位、穩健性分析的呈現方式）。
2. k 錨點、r 錨點、SOC 1–7 細部錨點仍為候選，須試行校準。
3. 是否把 CSI-0.2 的 SOC 意義感規則（R-C～R-F）正式化（研究者已確認解讀，修正案本身未核定）。
4. ~~DR≤25 的上限是否比照 UR 取消~~：研究者 2026-11-21 已指示取消 v0.10.8 的 DR 上限（RD-V0108-DRLIMIT-20261121，v0.10.7 以前不變）；手冊本身仍待核定。
5. A 條件封包何時更新為 v0.10.8。

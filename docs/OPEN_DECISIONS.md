# 待研究者決定事項（引擎目前的保守處理）

以下皆**未**由工程端定案。引擎採最保守、可回溯的做法，並在執行紀錄中留痕。研究者決定後，決議編號登錄於 [DECISION_REGISTER_SUPPLEMENT.md](DECISION_REGISTER_SUPPLEMENT.md)（`DECISION_REGISTER.md` 屬 v0.10 資料包，不可修改；RD-R1-20261109），再通知工程端調整設定或程式。

> 2026-11-09：OD-19～OD-23 的提案條文已由研究者核准（指示原文「照建議」；決議 `RD-OD19-20261109`～`RD-OD23-20261109`），見 [PROPOSED_RULES_OD19-23.md](PROPOSED_RULES_OD19-23.md)。附錄子項亦於同日核准（「附錄照建議」，`RD-OD19a`～`RD-OD22a`）；OD-22 的具體數值依 RD-OD22a 於試行案例後決定。下表 OD-19～OD-23 的「引擎目前做法」以該文件的「實作狀態」為準。

| ID | 待決事項 | 引擎目前做法 | 相關規格 |
|---|---|---|---|
| OD-1 | **QFD-only 能否被選為最終排序方法？** 規格文字「三種排序…由團隊選擇」與公式文件／程式／Schema「僅乘法或加權加法」不一致；參考圖與 v0.6 閘門草稿把 P 寫死為最終 | 三種全算全留；可選僅 M、P；QFD-only 為比較排序；未有人類決策前 `final_method = null` **【2026-11-22 已決，RD-RANKING-STAGE-20261122（引擎 0.11.1）】** 階段別政策：歷史六組案例 P 為原始主要排序（不重算）；既定 SMPF 與 SMPF–MAS 試行／正式評估以 M 為主要（試行與正式評估為主要且最終）、P 為補充敏感度分析、QFD-only 為比較排序、A／B1／B2 同一核准方法。QFD-only 不可選為最終方法。引擎於 handbook v0.10.7／v0.10.8 與 formal_evaluation 強制 M（設定驗證、G4、試行初始化、公平性檢查）。上列原文為決定前狀態，保留。 | 03/01 §13、`select_final_order`、`prioritization_output.schema.json`、`stage_gates_v06_draft.json`、參考 PNG |
| OD-2 | 新案例的 SOC 三構面權重與 α/β | 無預設值；必須有核准紀錄才計算（G3／G4 阻擋）。歷史 0.3/0.3/0.4、0.5/0.5 不自動套用 | DR 待確認 #5 |
| OD-3 | SOC 候選分數是否每筆都需人工核准（D3） | 預設 `all_candidates`：每個 DR 的 SOC 候選分數都要審核人接受。改為 `flagged_only` 需在設定檔填入研究者決議編號，否則 G3 阻擋 | DR 待確認 #3 |
| OD-4 | G3 對某 DR「明確不評估」SOC 時，該 DR 如何處理？M/P 需要每個有效 DR 都有 S；若移除該 DR，Min–Max 的有效集合也會改變 | G3 不放行，要求退回 G2 由審核人排除該 DR，Q 重新正規化後再走 G3。**引擎 0.5.1 更新（RD-G3EXCL-20261113）**：G3 的 `explicitly_not_evaluate` 由引擎自動記入 G2 排除集合並重檢 G2（不重跑代理、不作廢人工 SOC 評分），重新通過後回 G3；規則本身（M/P 需每個有效 DR 都有 S、Min–Max 只算有效集合）不變，仍待研究者正式核定 | 03/01 §9、05/02 |
| OD-5 | 匯入資料的重要度若以需求線索（CL）登錄，能否轉為 UR 的 k_i？對映規則為何？ | 不自動對映；缺 k_i 時 G2 阻擋並請研究者輸入（provide_input），紀錄 provenance=`human_entry`。**0.5.0 起（RD-G2IMP-20261113）：** G2 由 QFD 代理對缺 k_i 的 UR 提出 AI 候選分數（`ai_estimate`），經人工接受或核准政策才成為 k_i；仍不自動對映 CL 分數；`importance_records` 人工輸入路徑保留 | 00/01、02/02 |
| OD-6 | UR–DR 負向關係如何在數值矩陣中呈現？Schema 允許 `direction: negative` 配正數強度 | G2 升級人工覆核（可接受並留紀錄）；數值矩陣仍只收非負值 | 02/02 步驟 5、method_rules stage2 |
| OD-7 | 各 Gate 數值門檻（Evidence 覆蓋率、人工覆核比例等） | 只實作可確認的硬性規則；報告欄位固定標示 `numeric_thresholds: not_calibrated` | DR 待確認 #2 |
| OD-8 | 六組真實案例中哪兩組作開發試行、哪四組作正式評估 | 不分配；正式案例鎖定前不得用於調整 Prompt | DR 待確認 #4 |
| OD-9 | 不用 API、改用 Claude Code 訂閱後：正式評估用哪個模型？訂閱方案的資料訓練設定如何處理？倫理審查是否涵蓋 Claude Code 處理去識別化資料？ | 8 個子代理一律 `model: inherit`（測試強制一致）；引擎記錄宣告模型；未授權外部 AI 處理的案例不寫任何封包 | DR 待確認 #7、08/04、docs/LIMITATIONS_NO_API.md |
| OD-16 | 語意 QC（smpf-quality-checker）在正式評估中是否必開？其「議題」只能升級人工、不能改答案，但會增加人工負擔 | 預設關閉（`semantic_qc: false`）；設定檔開啟後 G1–G3 都需語意審查結果才放行 | 04/quality_checker.md、05/01 |
| OD-17 | 08/03 的資源指標（Token、成本）在訂閱環境取不到，是否以牆鐘時間與重試次數替代？ | 日誌 Token 欄位為 null，不估算補填 | 08/03 |
| OD-18 | **分類一致性檢查是否納入正式評估？** 同一輸入下，LLM 子代理兩次分類可能不同（2026-11-09 驗收：同一 synthetic_01 兩次執行，UR03 狀態與次分類不同）。訂閱環境無法設定 temperature／seed | 預設 `classification_replicates: 1`（關閉）。設為 k≥2 時需求結構化代理對同一封包獨立作答 k 次，以第 1 次為提案，其餘只比對；主分類、狀態或結構不同 → G1 `CLASSIFICATION_UNSTABLE`（可豁免升級），次分類不同 → 資訊。不投票、不自動改答案。只用於 B 條件（A 無 QC）；會增加子代理用量。另：代理若在 `classification_review` 列出其他可能主分類，該 UR 一律改為 needs_review（升級規則，不是分類規則） | 02/01、08/04、OD-9 |
| OD-19 | **G2 能否把已通過 G1 的 UR 標為「不評估」並排除於 QFD？** `explicitly_not_evaluate` 接受 UR ID，但 `compute_qfd` 只排除 DR；在 G2 移除 UR 會改變 WHATs 集合與 h_j | 不支援。缺 k_i 的 UR 讓 G2 持續阻擋，不補 0。可選：(a) 退回 G1 刪除或合併該 UR；(b) 研究者核定 G2 的 UR 排除規則（含 Min–Max 與紀錄方式）後再實作（2026-11-09 G2 審查提出）。另：目前 G2 的 `explicitly_not_evaluate` 接受 UR 主體並寫入 exclusions，但 `compute_qfd` 不讀 UR，該決策實際無效果（未修，待本項決定） | 02/02 步驟 2、05/01 G2、05/02 |
| OD-20 | **團隊選定方法下的並列如何呈現？** 03/01 要求並列需明確標示 | 0.3.7＋整合修正：PDF 主頁最終列、Output 框、附頁 A 顯示共同競賽名次加「（並列）」；XLSX 新增「團隊選定方法並列標示」欄；原「位置」欄保留（並列者以 DR 編號排開，僅供顯示）。呈現方式可再調 | 03/01 程式規範 |
| OD-21 | **α 敏感度分析的使用時機與範圍** | `smpf_mas/sensitivity.py` 只描述：G4 前拒絕；G4 待決策時可算並標示「尚未決策」；只變動 α（β=1−α），α 清單須明示；不改核准權重與最終方法，不進兩份正式交付。是否允許決策前呈現、是否也變動 SOC 權重，待決定 | method_rules stage4.sensitivity_analysis |
| OD-22 | **正式評估的預註冊項目**（Phase 4 評估工具不預設任何一項） | 主要結果與可追溯性變體；Top-k 的 k 與邊界並列處理；ICC 形式（2,1／3,1）與合併或分構面；κ 層級；跨條件 UR/DR 對齊程序（誰對齊、是否盲於條件、分歧處理）；盲評隨機化方式、種子與專家數；是否附證據摘錄；失敗執行與重複作答處理。正式執行需 `frozen: true` 並預先登錄權重、最終方法與全部 k_i（OD-13） **【2026-11-22】** 評估的主要排序依 RD-RANKING-STAGE-20261122 為 M（P、QFD-only 為次要）；其餘預註冊項目（Top-k 的 k、重複次數、對齊程序、盲評隨機化等）仍待決。 | 08/02、08/03、08/04 |
| OD-23 | **Phase 4 匯入工具的保守規則**（`smpf_mas/intake/`，皆可改） | (1) 來源層級的同意涵蓋該來源所有參與者，除非某人有更嚴格紀錄；多項同意取最嚴格，`withdrawn` 在資料包寫成 `restricted`、排除報告保留 `CONSENT_WITHDRAWN`；(2) 真實資料沒有身分對照表時預設拒絕，`--without-identity-map` 是否允許待定；(3) 問卷題目欄：目前除排除欄外全部當題目，或改為一律明確列出 `question_columns`；(4) 逐字稿中未宣告的「標籤：」行列為待覆核、不擷取；(5) 附件清單引用表單沒有的情境 ID：保留證據並警告，或改為排除。另：姓名只靠身分對照表偵測；不做 OCR、影音、舊版 Office、pptx | 00/01、06/01、07 去識別清單 |
| OD-10 | 安全／隱私／可近性／法規必備要求由誰標記？ | QFD 轉譯代理可提議標記；G4 一律要求人工確認該清單（即使清單為空） | method_rules stage4、05/01 G4 |
| OD-11 | 只有研究者推論支持的 UR 是否可保留？ | G1 升級人工覆核，接受後留紀錄 | 00/01 步驟 4 |
| OD-12 | A 條件（單一 LLM）在交接驗證失敗時可否重試？重試次數是否需與 B 對等？ | A 無 QC、無重試、無人工升級；失敗即記錄 `failed`。B 的代理重試上限預設 2（工程限制，非品質門檻） | 08/04 |
| OD-13 | B 條件審核人可在 G2 補登重要度，A 條件不能。正式實驗是否要求所有 k_i 於執行前完整登錄？ | 引擎支援以設定檔預先登錄權重與決策；建議正式實驗前完成全部 k_i，避免條件不對等。**0.5.0 起：** 研究團隊不再被要求預先提供全部 k_i；A、B 都由 QFD 代理初評，B 另有人工接受／覆核，A 只採用 `valid` 候選（見 OD-28） | 08/04 共用條件 |
| OD-14 | 合成 fixture 沒有合併／拆分紀錄 | G1 請審核人確認（可接受）；真實執行由需求結構化代理提供 | 02/01 步驟 7 |
| OD-15 | SOC 1–7 細部錨點仍為候選 | 提示詞與報告均標示「未驗證草案」，不宣稱已驗證 | DR 待確認 #1 |
| OD-24 | **UR 重要度評分錨點（1–5）與 abstain 條件**（RD-G2IMP-20261113） | 候選規準 `UR-IMPORTANCE-RUBRIC-CANDIDATE-0.1`（`smpf_mas/importance.py`）提供給 QFD 代理；標示未核定、`rubric_ratified: false`；引擎不強制其中數字 | 02/02、`docs/G2_IMPORTANCE_AI_CANDIDATE_20261113.md` |
| OD-25 | **AI 初評的通過條件與人工覆核觸發規則**：逐筆接受或 `flagged_only`；證據筆數／來源多樣性門檻；衝突處理 | 預設 `importance_human_review_policy: all_candidates`（逐筆接受）；`flagged_only` 需 `importance_policy_decision_id`，否則 G2 `IMPORTANCE_POLICY_NOT_APPROVED` 阻擋；無數值門檻 | 同上 |
| OD-26 | 研究團隊若提供的是優先順序／偏好資料而非 1–5 分，如何轉為 k_i | 不自動轉換；代理可在理由中引用，仍標 `ai_estimate` | 同上 |
| OD-27 | 語意 QC（預設關閉）是否加入重要度檢查項目 | 未改；重要度只有確定性檢核（整數 1–5、證據存在且支持該 UR、理由、來源標示） | 04/quality_checker.md、`qc_scope` |
| OD-28 | 正式比較時條件 A 對 abstain／needs_review 的處理 | A 無人工升級：只採用 `valid` 候選（標 `ai_candidate_unreviewed`），其餘缺值使 QFD 計算失敗並記錄，不補值；評估工具以 `importance_k_sources` 旗標揭露來源差異 | 08/04 |
| OD-29 | **探索性機制變體**（2026-11-22，試行環境）：除 B2（補充性記憶查詢，唯一預定消融）外，引擎既有設定開關（語意 QC、QC 自動重試、分類重複作答、追溯檢查人工升級）是否納入試行或正式評估？ | `pilot init --exploratory 機制=決議編號`：一次只關一個、對照 B1、真實案例必須有研究者決議編號、正式評估設定一律拒絕、所有輸出標示「探索性、非預定消融」。Stage Gate、確定性檢核、人工介入、協調治理列為 `not_available` 並拒絕（v0.7 已覆蓋 v0.6 多機制移除） | 08/03、08/04、docs/PILOT_TESTING_ENVIRONMENT.md |
| OD-30 | **Token 用量的取得方式**（延伸 OD-17）：Claude Code 對每次子代理呼叫會回報 total tokens／tool uses／duration；是否以主對話轉錄此回報值作為資源指標？ | 引擎執行日誌 token 欄位維持 null（OD-17 不變）；試行帳本 `usage_ledger.jsonl` 只收轉錄值並標示來源（`claude_code_task_notification`），缺漏不估算；只有總量、沒有輸入／輸出拆分；成本不計算（訂閱無逐次計價） | 08/03、OD-17 |

## 合成測試的人工決策
自動化測試中的人工決策一律由 `smpf_mas/reviewer.py` 以 `reviewer_role = synthetic_test_reviewer` 產生，僅能用於合成案例（對真實案例會拒絕執行），且不會自行產生最終方法決策；測試需要時由測試碼明確傳入並標記 `synthetic_test_only: true`。這些紀錄不是研究核准。

## OD-18 needs_review 工作量檢視（2026-11-09，未改任何規則）
資料：G1 閘門報告；`classification_replicates: 2`、semantic QC 開啟。

| 執行 | UR | needs_review | 其中僅因引擎強制 | G1 升級議題／全部 | 重複作答差異：主分類·狀態·結構／僅次分類 |
|---|---|---|---|---|---|
| C v1（瑕疵 fixture） | 10 | 6 | 0 | 20／37 | 5／4 |
| D v1（瑕疵 fixture） | 11 | 10 | 0 | 20／47 | 4／8 |
| C v2（更正 fixture，提示詞 v3） | 11 | 7 | 0 | 18／43 | 5／10 |
| D v2（更正 fixture，提示詞 v3） | 11 | 7 | 0 | 15／33 | 1／3 |

發現：
1. needs_review 全部由需求結構化代理自行標記；「列替代主分類 → 強制 needs_review」的引擎規則在四次執行中**從未單獨生效**。代理只要列出替代分類就會自行標記，所以工作量來自提示詞要求列出「任何可能的替代主分類」，以及 SOP 本身的邊界模糊（功能 vs 使用、本能 vs 反思）。
2. 同一個 UR 的同一個疑義會以 3–5 個議題代碼重複出現：NEED_NEEDS_REVIEW、CLASSIFICATION_ALTERNATIVES（資訊）、CLASSIFICATION_UNSTABLE、SECONDARY_TAGS_UNSTABLE（資訊）、語意 QC 的 CLASSIFICATION_DOUBT。依 UR 歸併後，真正需要決定的項目約為「需覆核 UR 數＋衝突數＋情境分析 1 項」。
3. 修正 fixture 後，D 的 needs_review 從 10 降到 7，升級議題從 20 降到 15。C 大致持平，因為 v2 把相反偏好保留為兩個 UR，並新增了情境內衝突。

供決定的選項（尚未採用任何一項）：
- **a. 維持現狀。**
- **b. 只改呈現方式（不改規則）：** G1 依 UR 歸併顯示，每個 UR 一次決定。本次 G1 已用此方式呈現。
- **c. 收緊列替代分類的條件：** 只有當證據支持替代分類的程度不低於所選主分類時才列出（改提示詞，需在正式執行前決定，並重跑合成驗收）。
- **d. 正式評估的重複作答數：** k=2 會讓 Stage 1 每次多一次子代理作答；k=1 則不檢查一致性。

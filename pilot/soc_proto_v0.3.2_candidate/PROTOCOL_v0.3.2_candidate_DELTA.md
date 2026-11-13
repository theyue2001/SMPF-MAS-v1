# SOC 試行評分規程 v0.3.2（候選）：相對 v0.3.1 的差異

- **狀態**：候選。第 45 輪研究者決定的本地落實（D1＝選項 B、D2＝維持）；未驗證、未凍結、未用於任何 live 案例。沒有任何評分因此被核准或改變，DR09 意義感仍未裁定。`executions_authorized` 為 0：沒有授權任何新執行。
- **範圍**：只記相對 `../soc_proto_v0.3.1_candidate/PROTOCOL_v0.3.1_candidate_DELTA.md`（以下稱 v0.3.1）的差異。階梯沿用 `ladder_v031.py`；錨點表、項目定義、強制棄權、規則登錄一律照 v0.3.1 與 v0.3。
- **不動**：v0.3.1、v0.3、v0.2、v0.1 與其他 pilot 目錄的檔案（只讀取；v0.3.1 的 `MANIFEST_v031.json` 雜湊由 `protocol_v0.3.2_candidate.json` 釘住：`f75f29e8ae219a5527dced41f701fd634b4e8e183d6c6e692f1b68c73813af22`）、SOP、1–7 量尺、(x−1)/6、權重、QFD、Gate 規則、引擎、prompt、案例資料、`DECISION_REGISTER_SUPPLEMENT.md`。
- **檔案**：`protocol_v0.3.2_candidate.json`、`goal_value_records_C.json`、`goal_value_check.py`、`tests/test_v032.py`、`MANIFEST_v032.json`、本檔。

## 1. 研究者第 45 輪決定（逐字，由交接單轉述）

| 項目 | 內容 |
|---|---|
| 研究者回覆（第 44 輪 push 調查） | 是我push的，你之後可以自己評估 |
| 主工作階段的評估（所回應的建議） | D2 維持；D1 選項 B（偏好逐則判斷，E01、E04、E19 在研究者裁定前維持棄權，0 格改變）；第二個 E run 與 UI 維持現狀 |
| 主工作階段的提議 | 要我落實 D1=B 嗎？若是，我就做 T2：寫 v0.3.2 候選文字與測試，不跑 LLM、不動 live，標明候選未凍結 |
| 研究者回覆 | 可以，照你建議執行 |

授權範圍只有 T2。未授權：LLM 或子代理評估、新評分、核准棄權、改權重、宣告 G3 通過、改引擎、prompt、SOP、公式、Gate、案例資料、git 寫入、登錄到補充檔、動第二個 E run 或 UI。

## 2. D1＝選項 B：意義感 goal_value 的逐則判斷

| | v0.3.1（沿用 A2 字面） | v0.3.2 |
|---|---|---|
| goal_value 的定義 | 明確的目標、價值、重要性或反思；偏好、情緒、困難、觀察、回溯不是 goal_value（類別式排除） | 使用者**明確表述**的目標、價值、重要性或反思參與（四者任一；SOP 第 9 行）；不再因類別排除 |
| 如何判斷 | 依類別 | 逐則判斷並逐則記錄（逐字引文與理由） |
| 屬 A2 原列舉類別、沒有明確表述 | 一律不是 goal_value | 預設 `not_goal_value` |
| 可能表達但不明確（例：願望加暗示意圖） | 一律不是 goal_value | `unadjudicated`：不能當錨點、計算可及性時視為不存在；意義感依既有 AB-4 棄權，直到研究者的書面裁定記錄改成 `goal_value` 或 `not_goal_value` |
| 誰能改變 `unadjudicated` | — | 只有研究者的裁定記錄；評分者或分析者只能提議（與 tier C 需書面裁定同一精神，AB-5） |
| 原屬 A2 列舉類別的項目要成為 goal_value | 不可能 | 必須有研究者裁定（`GV-A2-ADJ`） |
| 一律不得為 goal_value | — | 情境檔中研究者撰寫的 `user_goal` 欄、研究者推論（例：C 的 E16、E21）、同意已撤回的證據（例：C 的 E17）（`GV-NONUSER`） |
| 「重要性」 | — | 證據中使用者的表述；數值重要度或 k_i 不當錨點（M-01、X-08；把數值當錨點是新規則，不採用） |

- **對級別的影響：階梯級別不變。** 階梯不讀 goal_value；tier 仍由 DR 可及的證據決定。C 的 39 格 0 格改變：goal_value 仍是 E09、E10、E15，意義感評分仍只有 DR08、DR11（皆 5，來自 D3-B 紀錄），其餘 11 格棄權＝10 證據不足加 DR09 未決。
- 不變：tier S／L／C、連結 R／E／P／M／X、意義感級別只有 4–6、tier L／C 上限 4、1 與 7 保留、DR09 未裁定、不採「理論單獨評意義感」、不採 Q-a、意義感 2–3 級仍未指派（P-15）。

## 3. 逐則記錄格式與檢查規則

欄位：`case`、`evidence_id`、`quote`、`source_class`、`statement_type`、`explicitly_states`（goal、value、importance、reflective_engagement、none）、`judgement`（goal_value、not_goal_value、unadjudicated）、`reason`、`proposed_by`（analyst、rater）、`adjudication`（null 或含研究者記錄編號、日期、逐字原文）、`a2_listed_category`；`unadjudicated` 另需 `candidate_reading`。

| 規則 | 層級 | 內容 |
|---|---|---|
| GV-FIELDS | 失敗 | 必填欄位齊全，枚舉值合法，case 相符 |
| GV-QUOTE | 失敗 | 證據存在於案例資料，引文逐字等於證據原文 |
| GV-CLASS | 失敗 | source_class 等於 case_config 類別；A2 列舉類別必須標 a2_listed_category |
| GV-REASON | 失敗 | 沒有 reason 不合格 |
| GV-GOAL-STATES | 失敗 | goal_value 需要 explicitly_states 不是 none |
| GV-A2-ADJ | 失敗 | A2 列舉類別的項目要成為 goal_value，必須有研究者裁定 |
| GV-NONUSER | 失敗 | 研究者推論、情境欄位、已撤回同意的項目不得為 goal_value |
| GV-UNADJ | 失敗 | unadjudicated 不得帶裁定，且須有 candidate_reading |
| GV-ADJ-FORM | 失敗 | 裁定欄位齊全、日期格式、decided_by 為 researcher、judgement 與記錄一致 |
| GV-DUP | 失敗 | 同一證據一筆記錄 |
| GV-COVERAGE | 失敗 | case_config 標為 goal_value 的每則證據必須有 goal_value 記錄 |
| GV-STATE-MISMATCH | 警告 | explicitly_states 不是 none 但 judgement 不是 goal_value |

- 記錄：`goal_value_records_C.json` 含 E01、E04、E19（`unadjudicated`）與 E09、E10、E15（`goal_value`）；全部是分析者編碼，非獨立。
- D 的記錄待辦：D 的現有編碼沒有「是否表達願望、理由或意圖」的標記，判定邊界項目需要新的分析者判斷；進行 D 隔離評估（T4）前須用同一程序產生。

## 4. D2＝維持：本試行的暫定解釋

R-3、R-2、R-6、R-5 與 R2-B、R3.3 逐項登記在 `protocol_v0.3.2_candidate.json` 的 `interpretation_register`：本試行的暫定解釋（未驗證、未凍結、不入 SOP）。每項的另一讀法級別由 `ladder_v031.level()` 重現（`goal_value_check.register_impacts()`），不是手寫。

| 項目 | 另一讀法下的格 | 影響 |
|---|---|---|
| R-3 界限只算對系統行為或內容的限制 | DR05:C 3 到 2；DR11:C 3 到 2；DR10:C 2 到 3 | 3 格，±1 級 |
| R-2 H1 標示單位是「項目」 | DR04:C 3 到 4 | 1 格，+1 級 |
| R-6 R2-B 的 UR／證據需求（是否照研究者 R2 字面放寬，待研究者確認） | DR06:M、DR07:M、DR08:M、DR12:M 皆 2 到 3 | 4 格，+1 級 |
| R-5 開放依賴不阻擋 6 級（事實核對待 T1） | DR08:Me、DR11:Me 皆 5 到 6 | 2 格，+1 級 |
| R2-B 四項功能測試與 efunc | 現有資料沒有格宣告資訊型 e | 0 格（效果見 R-6） |
| R3.3 已核對清單只供稽核 | 6 個 N 格（DR06:M、DR07:M、DR08:M、DR10:C、DR10:M、DR12:M）清單缺漏時級別仍為 2 | 0 格 |

## 5. 三分法

| 方法學澄清（不增加限制） | 暫定試行假設（未驗證、未凍結） | 擬議新規則（不採用，供日後授權） |
|---|---|---|
| C1–C11：意義感以使用者明確表述為錨點；C、M 不需使用者陳述；連結可推論、錨點不可；棄權合法；偏好逐則判斷（D1 選項 B）；情境目標、研究者推論、已撤回同意不是使用者陳述；「重要性」不含 k_i；R3.1、H1；R-1、R-4、R-8、R-9 依文字處理 | B1–B8：A1 階梯；A2 其餘部分；R2-B；R3.3；1 與 7 保留、2 為最低；格式；D2 登記表；逐則記錄機制與 GV-* | N1–N8：意義感 2–3 級；指派 1 與 7；H1 嚴格或放寬；願望或暗示意圖算重要性；情境目標或 k_i 當錨點、Q-a；R3.3 強制化；錨點驗證與凍結；SOC 權重 |

## 6. 限制

- 我們是協定作者；分析者編碼不是獨立編碼。
- 通過檢查或軟體測試不等於準則有效，也不是研究驗證。
- 沒有核准、驗證或凍結；進入任何 run 需另行授權（T0 登錄新指令雜湊、T1 獨立盲編碼、X-04 錨點驗證、T4 D 的隔離評估與 T5 重複執行都需要研究者另行授權）、語意 QC 與逐格人工核准。

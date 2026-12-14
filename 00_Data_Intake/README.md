# 00｜研究資料匯入與八項標準化資料模組（v0.9）

本資料夾保留原 v0.8 的六項輸入資料結構、附件索引、來源識別與八項標準化資料模組，作為**SMPF 第一階段之前的資料轉換工作**。研究團隊已經透過 Google 表單提交資料；系統應讀取既有提交內容，不要求研究團隊重新填寫第二份表單。這一層沒有獨立分析階段、資料充分性評分或通過／補件閘門。

## 已有 Google 表單內容／六項輸入資料欄位
1. `research_background`：研究主題、設計對象、目的、研究問題。
2. `target_users`：族群、樣本數、特徵、使用經驗與限制。
3. `research_methods`：研究方法、時間及範圍。
4. `use_contexts`：使用環境、活動流程、任務、目標、問題與反應。
5. `preliminary_findings`：已有的痛點、需求線索與重要度資料；尚未整理可保留 `not_yet_organized`。
6. `authorization`：去識別化；資料使用權限與外部 AI 處理許可由研究者於系統外自行管理（系統不檢核，欄位僅作紀錄）。

以上為既有內部結構化欄位對應。原始研究附件可包含逐字稿、原話、觀察紀錄、照片、影片、問卷與旅程圖等；不要求每種資料類型均具備。無法解析的附件需標示 `unsupported_or_needs_review`，不可宣稱已讀取。

## 保留的八項標準化模組
`background_scope`、`users_samples`、`methods_sources`、`original_evidence`、`contexts_behaviors`、`pain_points_need_clues`、`need_importance`、`integrity_authorization`。

`case_id`、匿名 `participant_id`、`context_id`、`source_id`、`evidence_id` 與 `source_locator` 保留來源定位和追溯關係；區分引述、觀察事實、問卷原答與研究者推論，不允許生成不存在的原始資料。原始身分對照表留在受控本機端，不送外部模型。

## 匯入限制
在匯入或送往外部 API 前確認去識別化及支援格式；資料授權、倫理核准與第三方 AI 資料使用由研究者於系統外自行管理，系統不檢核。對不能確認來源的附件，停止使用該附件；必要時停止受影響資料的處理。此處的授權及可讀性處理不構成獨立研究資料充分性評分或品質閘門。

## 與四階段銜接
完成必要匯入和格式轉換後，**直接進入需求探索與雙層分類（G1）**。證據不足、分類衝突、重要度缺漏、SOC 無法判定等情況由原本的 G1–G4 品質檢核、abstain、暫停及人工覆核規則處理；不得自行補填資訊或分數。

## 共用輸入與實驗公平性
單一 LLM 與完整 SMPF–MAS 使用相同、經確認的原始資料包／八模組資料包、同版 Shared Memory、Execution Log、Structured I/O 與固定計算程式；不可讓兩條件各自用不同的標準化結果。

## 保留的本地工具（非完整附件解析器）
- `schemas/research_intake.schema.json`：六項內部輸入結構。
- `schemas/standardized_research_bundle.schema.json`：八模組標準化輸出結構。
- `normalize_intake.py`：在不生成任何新證據的前提下，將欄位映射到八模組空殼；不自動解析媒體、去識別化或呼叫 Claude。
- `examples/`：合成輸入資料及空白範例；不代表正式研究證據。

執行範例：`python 00_Data_Intake/normalize_intake.py 00_Data_Intake/examples/six_section_intake_blank.json`。

# G2 使用者需求重要度：QFD 代理證據導向初評（引擎 0.5.0）

決議編號：`RD-G2IMP-20261113`（研究者 2026-11-13 的修改指令：取消 G0、重要度評分改由 QFD 需求轉譯代理初評）。
本檔屬增補文件；v0.10 資料包（`CLAUDE.md`、`DECISION_REGISTER.md`、02–06 資料夾等）未改動。

## 1. 現況盤點（修改前）

| 項目 | 結果 |
|---|---|
| G0 是否存在 | **已不存在**。v0.9 已移除（`CHANGELOG_v09.md`）。程式、Schema、測試只剩 `cases.py` 忽略舊欄位 `quality_review` 與一個斷言「不得出現 sufficiency／g0」的測試。本次不需再改。 |
| G2 重要度由誰給 | 只能由研究者：匯入的既有評分或 G2 人工輸入。QFD 代理被明文禁止給分（提示詞、角色規格、`domain.py` 皆忽略代理的 importance）。 |
| 缺分數時 | G2 發 `IMPORTANCE_MISSING`（blocked），要求人工 `provide_input`。 |
| 依賴預先輸入分數的程式 | `calc.resolve_importance`、G2 閘門、G2 審查報告、UI 表單、匯出、基線 A 的 stage2_calc。 |

## 2. 新程序（已實作，合成資料測試）

```
Google 表單／原始附件 → 匯入（去識別化、授權、Evidence ID）→ G1 → G2 → G3 → G4 → 品質屋與排序
                                                          │
G2：QFD 代理同一次作答 ──► DR＋關係矩陣＋重要度初評（importance_proposals）
     引擎寫入 stage2/importance（與 stage2/requirements 分開，DR 修訂不會動到它）
     確定性檢核：整數 1–5／引用證據存在且可用／至少一筆為該 UR 自己的證據／有理由／來源固定 ai_estimate
     ├─ 研究團隊已有評分 → 保留原評分，AI 候選被忽略（info：IMPORTANCE_AI_IGNORED_USER_RATING）
     ├─ 檢核不通過／漏給 → IMPORTANCE_PROPOSAL_INVALID（退回代理，最多 2 次，再升人工）；不計算
     ├─ abstain → IMPORTANCE_AI_ABSTAIN：人工自填分數（override）或維持阻擋；不補 0
     ├─ needs_review → IMPORTANCE_AI_NEEDS_REVIEW：人工接受（accept）或自填
     └─ 有效候選 → 預設政策 all_candidates：IMPORTANCE_AI_CANDIDATE_REVIEW，人工逐筆接受後才成為 k_i
                    政策 flagged_only（需研究者決議編號）：有效候選自動通過，只有 needs_review／abstain 升人工
固定計算程式只拿到整數 k_i（公式與雜湊釘選不變）。
```

k_i 優先序（由低到高）：AI 候選（已合格）< 匯入的使用者／核准程序評分 < 人工輸入。AI 估計不會覆蓋使用者原始評分。

### 資料標示

每筆進入 QFD 的 k_i 紀錄（`stage2/qfd_calc.importance_used`、XLSX「使用者需求UR」頁、PDF UR 表）帶：

| 欄位 | 值 |
|---|---|
| `score_source` | `user_original`／`ai_estimate`／`human_reviewed` |
| `provenance` | `existing_rating`／`approved_protocol`／`synthetic_fixture`／`human_entry`／`ai_candidate_accepted`／`ai_candidate_auto_passed`／`ai_candidate_unreviewed` |
| `review_status` | `human_accepted`／`human_override`／`auto_passed_by_policy`／`unreviewed_single_llm` |
| `evidence_ids`、`rationale`、`proposal_ref`、`rubric_version` | AI 候選的依據；人工自填另記 `ai_candidate_score` 與備註 |

### 人工決策格式（`provide_input`）

```json
{"importance_review": [
  {"need_id": "UR01", "action": "accept", "note": "選填"},
  {"need_id": "UR02", "action": "override", "score": 3, "note": "必填：理由或來源"}]}
```

無效、abstain 的候選不可 `accept`；已有研究團隊評分的 UR 不可在此改動；舊路徑 `importance_records` 保留。UI 的 G2 請求表單、G2 審查報告（含 worksheet）已同步。

### 條件 A（單一 LLM）

與 B 共用同一份輸入封包、評分規準與計算（測試確認 `importance_rubric`、`importance_needed_for`、`user_importance_ratings` 相同）。A 設計上沒有 QC、閘門與人工升級：**只有 `valid` 候選會被採用**，標 `ai_candidate_unreviewed`；abstain、needs_review、無效、漏給者維持缺值，QFD 計算失敗並如實記錄（`failed_stage = stage2`），不補值。

### 公平性紀錄

評估工具新增 `importance_k_provenance`（每個條件進入 QFD 的 k_i 來源計數）與兩項旗標：
`importance_k_sources`（條件間來源不同，重要度上不是同條件比較）、`ai_importance_unvalidated`（有 AI 候選，其效度未驗證）。旗標不阻擋，只揭露。

## 3. 已固定與尚待研究者核定

**已固定（結構性規則，不需校準）**
整數 1–5、不得為 0；候選必須引用存在且已授權的證據；來源固定 `ai_estimate`；AI 不得冒充使用者評分；無效／棄權不產生分數；缺值不當 0；A、B 同規則同計算。

**候選、尚未核定（引擎不強制其中任何數字，提示詞明標「未核定」）**

| 編號 | 待決事項 | 引擎目前做法 |
|---|---|---|
| OD-24 | 評分錨點 1–5 的文字（`smpf_mas/importance.py` 的 `RUBRIC`，版本 `UR-IMPORTANCE-RUBRIC-CANDIDATE-0.1`）與「何時 abstain」 | 以候選規準提供給代理；每筆候選與匯出紀錄都標 rubric 版本、`rubric_ratified: false` |
| OD-25 | AI 初評通過條件與人工覆核觸發規則：是否維持逐筆接受，或改 `flagged_only`；證據筆數／來源多樣性門檻、衝突處理 | 預設 `all_candidates`（逐筆接受）；`flagged_only` 需在設定檔填 `importance_policy_decision_id`，否則 G2 以 `IMPORTANCE_POLICY_NOT_APPROVED` 阻擋；無數值門檻（`numeric_thresholds: not_calibrated`） |
| OD-26 | 研究團隊提供的優先順序／偏好資料（非 1–5 分）如何轉為 k_i | 不自動轉換（延續 OD-5）；代理可在理由中引用該證據，仍標 `ai_estimate` |
| OD-27 | 語意 QC（預設關閉）是否納入重要度的清單項目與代碼 | 本次未改語意 QC 清單與版本；重要度只有確定性檢核。若要語意檢查「理由是否被證據支持」，需改 `qc_scope` 清單並升版 |
| OD-28 | 正式比較時 A 條件對 abstain／needs_review 的處理（目前失敗不補值） | 如實記錄；若要讓 A、B 對等，需研究者決定 A 的處理規則並在正式評估前凍結 |

另：`OD-5`、`OD-13` 的「引擎目前做法」被本次取代（見 `OPEN_DECISIONS.md` 註記）。

## 4. 與 v0.10 資料包文字的衝突（資料包不可改，列出供研究者決定）

| 位置 | 原文要點 | 衝突 | 處理 |
|---|---|---|---|
| `02_SMPF_Method_Rules/02_QFD需求轉譯SOP.md` 第 8 行 | 「依研究者核准的重要度評分 1–5」 | 評分改由 QFD 代理初評、經核准流程成為 k_i | 提示詞以 `RD-G2IMP-20261113` 註明本段優先；k_i 仍須經人工接受或研究者核准政策 |
| `04_Agent_Roles_and_Permissions/qfd_translator.md` | 輸入含「1–5 重要度」；禁止「偷改重要度」 | 代理現在可提出候選分數 | 「不得改動」解讀為不得改動已提供或已核准的分數；候選分數永不直接成為 k_i |
| `02_SMPF_Method_Rules/method_rules_v07.json`、`03/01`、`05/01` | k_i 1–5，每 UR 一筆 | 無衝突（量尺、公式、必備紀錄不變） | 無 |
| `06_Data_Schemas…/structured_need.schema.json` | `importance` 欄 1..5 或 null | 無衝突（G1 輸出 importance 維持 null） | 無 |
| 專案根 `CLAUDE.md` | 「不得添加無 Evidence ID 支持的…心理判斷」 | 無衝突（候選必須綁證據） | 無 |

## 5. 測試狀態

只用合成工程資料（`07_Pilot_Cases/synthetic_01`，移除 importance 後加 `importance_proposals.json`）。測試證明接線、Schema、閘門、來源標示與決定性；**不證明 AI 重要度在真實資料上的效度或可靠度**。

指令對照表（`tests/test_g2_importance.py`）：

| 指令要求的測試 | 測試 |
|---|---|
| 原始資料無重要度可進 G1 | `test_case_without_any_importance_enters_g1` |
| G1 無重要度可進 G2 初評 | `test_g2_receives_needs_without_importance_and_gets_ai_candidates` |
| 證據足夠給 1–5 候選 | 同上；`TestUnitRules` |
| 已有使用者評分保留並標來源 | `test_user_original_rating_is_kept_and_ai_cannot_replace_it` |
| 證據不足不任意給分 | `test_insufficient_evidence_abstains_and_nothing_is_scored`、`test_needs_review_candidate_is_flagged…` |
| 通過檢核可用原計算程式 | `test_accepted_candidates_feed_the_unchanged_qfd_calculation`（h 與黃金值相同） |
| 未通過檢核暫停計算 | `test_invalid_candidate_is_returned_to_the_agent_not_scored`（5 種無效型態） |
| 取消 G0 後完整流程 | `test_full_flow_without_g0_runs_g1_to_g4`（G1→G4，三種排序皆算） |
| 重複輸入結果一致 | `test_same_valid_values_give_identical_results` |
| 單一 LLM 與 MAS 共用輸入與規準 | `TestSingleLLMComparison` |

**待提供真實案例後測試**：AI 重要度的效度與穩定性（同一證據重複作答一致性）、錨點校準、人工覆核觸發規則與比例、閘門門檻、A/B 正式比較、真實 Claude 子代理實際輸出 `importance_proposals` 的格式遵循率（本次只測 FileBackend 合成輸出與提示詞／輸出 Schema 的內容）。

## 6. 實際修改的檔案

引擎：`smpf_mas/importance.py`（新）、`calc.py`、`workflow.py`、`agents/domain.py`、`agents/quality.py`、`agents/backends.py`、`baseline.py`、`handoff.py`、`memory.py`、`g2_adjudication.py`、`evaluation/fairness.py`、`exports/{model,xlsx,pdf}.py`、`ui/server.py`、`ui/static/app.js`、`__init__.py`（0.5.0）。
Schema：`importance_proposal`（新）、`stage2_importance_output`（新）、`importance_record`、`experiment_config`（新增 `importance_human_review_policy`、`importance_policy_decision_id`）。
提示詞與代理：`prompts/common.md`、`prompts/tasks.md`（translate_qfd 段）、`.claude/agents/smpf-qfd-translator.md`、`smpf-single-llm.md`。
設定：`configs/decision_authority.v1.json`（新代碼的權限分級；候選、未核准）。
測試：`tests/test_g2_importance.py`（新）。
文件：本檔、`DECISION_REGISTER_SUPPLEMENT.md`、`OPEN_DECISIONS.md`。

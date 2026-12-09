# 正式實驗前置準備狀態｜系統優先版｜2026-12-09

依據：`SMPF_MAS_SYSTEM_FIRST_WEBSITE_DEFERRED_20261209.md` §10（取代先前補充稿中的網站工作指示）。模式：DEVELOPMENT，`allow_formal_run=false`。本檔把已核對事實、候選決定與真實缺口分開；**不是倫理核准、真人評分、專業覆核或正式放行紀錄**。未改引擎、公式、量表、設定或研究設計。

**WEBSITE: DEFERRED**（不套用 migration 004、不連線正式庫 `smpf_eval`、不做網站串接／權限驗收；網站驗收未做，不標 PASS。若正式規範將其列為必要條件，該阻擋保留。）
更正揭露：本輪指示前，我曾在 Docker 內對 `smpf_eval_test`（合成夾具測試庫，非正式庫）跑過一次網站套件並得到 78 通過。依本輪範圍，該結果**不計入任何驗收、不列為通過**，之後不再執行網站相關操作。

## 1. 已核對事實
| 項目 | 結果 |
|---|---|
| 凍結基準 | 標籤 `version-freeze-20261208` → `25ce224`；main `ac4259a`。兩者差異只有 pilot 資料、設定備份、文件，無引擎／規則／Schema 變更；兩者分開記錄 |
| 專家盲評題文與錨點原稿 | repo 與網站 `resources/anchors/`（0 檔）皆無已核定原文 → 六題與錨點只能以候選暫放 |
| 既有授權紀錄 | 真實案例授權紀錄經 `authorization_check.py` 輸出 `AUTHORIZATION_VERIFIED`；其範圍是先前授權的案例（TEST_G 系列），**未涵蓋新的正式案例**；倫理書面範圍的原件開發端未見 |
| 開發案例登記 | 開發案例登記共 21 筆（DEV2、SYN_*、TEST_G_INTERVIEW15、COURSE_SIX_GROUPS_HISTORICAL）；無住院病患案例，亦無該案例資料。未發現 `FORMAL_INPATIENT_SUPPORT_01` 已被登記或使用；非重疊須待資料到位後以 `dev-case-overlap` 實測 |
| 既有表單，直接沿用 | 授權紀錄範本、資料匯入 intake 範本、證據清單（`06_*/evidence_manifest_template.json`）、強制覆核（`safety-review`、`docs/mr_review_forms/`、`docs/r3_review_forms/`）、真實案例啟動前檢核（`docs/templates/session_start_real_case.md`）、正式設定範本（`experiment_config.TEMPLATE.json`）、Step 5/10 共識表單（引擎於 run 到達時匯出 X01／X03，以 `consensus-import` 匯入 X02／X04） |

## 2. 本輪新增（只補真正缺的空白／候選；皆未載入任何系統）
路徑皆在 `docs/formal_prep_20261209/`（桌面 `SMPF_FORMAL_PREP_20261209/` 有複本）：
- `expert_blind_instrument_CANDIDATE.json`：六題、1–5 錨點、N/A 規則（候選，UNAPPROVED）
- `expert_blind_response_FORM_BLANK.csv`：專家盲評空白回覆欄位（EQ01–EQ06、comments、missing_reason）
- `objective_review_FORM_BLANK.csv`：六項客觀指標覆核空白欄位
- `common_needs_baseline_TEMPLATE.json`：共同需求基準空白結構與封存欄位
- `formal_case_metadata_TEMPLATE.json`：正式案例 metadata 空白結構
- `expert_recruitment_log_TEMPLATE.csv`：專家招募與配對完整性空白表頭
- 本檔

## 3. 候選決定（待研究者核定，非已核定事實）
住院病患情緒支持與 AI 陪伴工具作優先候選（D09 已寫「暫優先」；案例未核定）；SOC 三構面各 1/3（結案報告 §11 暫定值）；專家資格建議（目標 12 位、至少 10 位完整配對；工業／產品／互動設計、人因／HCI、設計研究、心理健康支持背景；不參與本案產出；與強制安全覆核資格分開）；六題題文與錨點。

## 4. 真實缺口（依發生階段）
| 階段 | 缺口 |
|---|---|
| **run 前** | ① 正式案例核定、合規去識別原始資料、「未曾開發／不重疊」實測（`dev-case-overlap`）② 倫理書面範圍與外部 AI 分析的書面依據（現有授權紀錄不涵蓋新案例）③ 專家題文與錨點核定、資格與招募倫理、實際招募 12 位 ④ 共同需求基準由研究者在正式輸出前獨立確認並封存，不讓 A/B1 讀取 ⑤ SOC 權重簽名登錄 ⑥ 正式 run 設定（`evaluation_mode FORMAL`、`formal_evaluation true`、technical_freeze 紀錄）⑦ 正式授權：`frozen`、`formal_start_authorized` 由人簽核 |
| **run 中** | Step 5／Step 10 真實目標使用者共識（到達該步驟時）；強制安全／隱私／無障礙／法規覆核由具名真人登錄（觸發時） |
| **run 後** | 專家盲評、六項客觀覆核（AI 建議＋研究者確認）、統計與配對（B1−A）、揭盲 |

## 5. 正式放行阻擋（不放寬）
1. **引擎端新發現（與網站無關）**：Step 5/10 共識匯入在 FORMAL 模式下，引擎 V-06 檢查 `itemhash.METHOD_ID`，目前是 `SMPF-ITEMHASH-1-draft`，**FORMAL 匯入一律拒收**（`docs/R3_B4_USER_CONSENSUS.md` §3）。要讓正式共識能匯入，須由研究者核准並凍結項目雜湊方法；這是引擎／凍結變更，我沒有動，也不在「不重開發」範圍內代做。
2. `frozen`、`formal_start_authorized` 設計上只能由人簽核；13 項前置檢核第 2、6、10、11、13 項未全 PASS。
3. 活代理限制：R3 活代理未完整走完 G4；唯一完成的 B1 為 R2 DESIGN_STRESS（具名真人介入、模擬共識分數、部分模型紀錄 inherit）；實際模型身分記 unknown，不以宣告值冒充。歷史 A 的合法 blocked（C-8）保留，不選擇性重跑。
4. 網站驗收（DEFERRED）：若正式規範列為必要，維持未完成。
5. A/B1 依序執行（T16-3，平行隔離未通過）；資源上限 25 session／150 turns／4 小時／重試 2 次，操作端執行，token 無上限設定。

## 6. 沒做的事
未新增功能、案例、代理、倫理信件或行政文件；未重跑歷史實驗；未讀受保護證據；未填任何共識分數、專家評分、簽名或授權；未啟動正式 run。

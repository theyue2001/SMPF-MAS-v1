# 交接：SMPF–MAS 人工介入減量計畫 P1（平行工作）

交出者：smpf-mas-3c。日期：2026-11-12。研究者授權「可以開工」（範圍：P0＋P1，零 LLM）。

## 0. 絕對約束（不可違反）
- SMPF 方法學不可改：四階段順序、雙層分類、QFD 轉譯／關係矩陣／重要度／Min–Max、SOC 構面與評分準則、乘法聯合排序與加權加法、Gate 準則與門檻、既有 SOP 與已核准決議。工程改善若需改這些，**拒絕並回報**，不要請求授權。
- 不得：改專案本體（只在本開發副本）、改 v0.10 資料包、跑 LLM／子代理、執行案例流程、碰 live 的 C／D／E、自動核准任何待決項、commit、push。
- 開發副本：`C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\backups\candidates\hil_p1_20261112\`（`ROOT` 以檔案位置推得，可獨立執行）。`_baseline\` 是未改的引擎快照，只讀。
- 專案根目錄另有他 session 的未提交修改（cli.py、runs.py、ui、intake）；副本是複製當下的樣子，別回寫專案。
- 回覆研究者一律繁體中文、精簡。

## 1. 檔案所有權（獨占寫入，避免衝突）
| 檔案 | 擁有者 |
|---|---|
| `smpf_mas/authority.py`、`configs/decision_authority.v1.json`、`tests/test_authority_triage.py` | **你（交接 session）** |
| `smpf_mas/decision_package.py`、`tests/test_decision_package.py` | **你** |
| `tools/*`、`smpf_mas/qc_rounds.py`、`smpf_mas/soc_review.py`、`smpf_mas/agents/quality.py`、`smpf_mas/workflow.py`、`smpf_mas/cli.py`、`smpf_mas/schemas/gate_report.schema.json` | smpf-mas-3c（我）；你只讀 |
需改我擁有的檔案時：不改，在回報裡寫明確切修改。

## 2. 你的任務 T1：分流規則表（`authority.py`）
輸入：一個 gate report 的 issue（dict：code、severity、subject、waivable、requires_input、resolution、evidence_ids）。輸出：`{"level": "L1"|"L2"|"L3", "rule_id": str, "basis": str}`。純函式、確定性、不呼叫任何代理、不改輸入、不影響 Gate decision。
- 規則表放 `configs/decision_authority.v1.json`（版本化，含 `version`、`rules[]`）；程式只讀表。**表中找不到的代碼 → 一律 L3（往上升級）**，不得預設 L1／L2。
- 草案對照（依 `agents/quality.py` 實際代碼）：
  - **L1（僅機械、既有規則允許）**：severity `return` 的代碼（AGENT_OUTPUT_INVALID、SCHEMA_INVALID(return)、DUPLICATE_ID、DUPLICATE_RELATION、ROOF_DUPLICATE_PAIR、ROOF_INVALID_PAIR、RELATION_UNKNOWN_NEED、LINK_TO_UNAPPROVED_NEED、MANDATORY_TAG_UNKNOWN_DR、CASE_MISMATCH、NO_STAGE_OUTPUT、CONTEXT_ANALYSIS_MISSING、SOC_MISSING_FOR_DR、SOC_UNKNOWN_REQUIREMENT）；SEMANTIC_QC_NOT_PERFORMED（僅重跑 QC，不豁免）；CALC_STALE（固定程式重算）。AGENT_SELF_APPROVAL、IMPORTANCE_FROM_AGENT 是代理越權：現行就是退回，但標 `basis` 為「權限違反，須留紀錄」，仍列 L1。
  - **L2（證據依賴）**：NEED_NEEDS_REVIEW、REQUIREMENT_NEEDS_REVIEW、ROOF_NEEDS_REVIEW、SOC_NEEDS_REVIEW、AGENT_REPORTED_CONFLICT、CLASSIFICATION_*、SECONDARY_TAGS_UNSTABLE、CONTEXT_ANALYSIS_NEEDS_REVIEW、INFERENCE_ONLY_SUPPORT、DUPLICATE_NEED_TEXT、DEDUP_REVIEW_NOT_DOCUMENTED、LINK_STRENGTH_MISMATCH、RELATION_DIRECTION_INCONSISTENT、NEGATIVE_RELATION_REVIEW、SOC_CANDIDATE_APPROVAL、SEMANTIC_QC_*（除 NOT_PERFORMED／MALFORMED）、IMPORTANCE_MISSING 當 `requires_input` 指向有來源的 importance_records 時。
  - **L3（方法學／研究者專屬）**：SOC_WEIGHTS_NOT_APPROVED、SOC_WEIGHTS_INVALID、SOC_ABSTAIN、SOC_RATING_MISSING、SOC_EXCLUDED_REQUIRES_G2_REVISION、ALPHA_BETA_NOT_APPROVED、METHOD_SELECTION_REQUIRED、FINAL_SELECTION_MISSING、SYSTEM_SELECTED_METHOD、METHOD_DECISION_*、MINMAX_UNDEFINED、RELATION_NOT_EVALUATED、IMPORTANCE_MISSING（無來源）、UR 移除相關（UR_REMOVAL_MISMATCH、REQUIREMENT_UNLINKED_AFTER_UR_REMOVAL）、SOC_APPROVAL_POLICY_NOT_APPROVED、MANDATORY_REVIEW_ACK、EVIDENCE_NOT_FOUND／NOT_AUTHORIZED、UPSTREAM_CHANGED_AFTER_GATE、INTEGRITY_MISMATCH 與其餘 blocked。
  - severity `info` 的議題：不分級（`level: null`，不進審查包）。
- 以上只是草案；你若發現某代碼放錯級別，在回報裡說明，**傾向往上升級**。
- 測試 `tests/test_authority_triage.py`：(a) 引擎 `quality.py` 與 `workflow.py` 產生的每個代碼都在表中有明確規則（用 `grep` 式掃描原始碼取代碼清單，漏一個就失敗）；(b) 未知代碼 → L3；(c) 函式不改輸入（deepcopy 比對）；(d) 同輸入同輸出；(e) 沒有任何 L1 規則涉及關係值、強度、評分、權重、k_i、分類、DR／UR 文字。
- 離線覆蓋率檢查（零 LLM、唯讀）：R44 備份已解壓在 `C:\Users\YueLiao\AppData\Local\Temp\claude\9905ed52388a956f\5e264f7a-53e1-4b60-acda-cf820716a6c0\scratchpad\r45\{C,D,E}\RUN-*\memory.sqlite`（`entries` 表，key `gate/G*/report`，payload JSON）。以 `mode=ro` 讀，統計三案全部歷史議題在各級的分布與「未覆蓋代碼」，寫在回報裡。

## 3. 你的任務 T2：審查包組裝（`decision_package.py`，純呈現）
- `build_package(report, qc_records, prior_decisions, waivers) -> dict`：輸入已存在的 gate report 與紀錄，輸出審查包 dict。**不寫入任何 memory、不改 report、不建立 waiver、不產生決定。**
- 內容：`gate`、`attempt`、`groups[]`（沿用 `smpf_mas/issue_groups.py` 的 DR／UR／共同 Evidence ID 連通分組，可讀不可改該檔；需要擴充就在新檔包一層）、每組：成員 `issue_id[]`（逐一保留，含 evidence_ids）、`level`（呼叫 T1）、先前決定與「是否仍適用」（以現行規則：內容雜湊相同才算仍適用）、`options`（維持並記錄／修訂（走既有 E-1／G1 路徑）／研究者專屬），**不得標任何選項為預設已選**；`l3_observations[]`（只回報，例如 SOC_ABSTAIN 不可豁免造成的死結，不建議改規則）。
- 「已有有效決定的重提」：只折疊顯示並附先前決定，`requires_confirmation: true`；**絕不自動接受或自動豁免**。
- 回覆展開 `expand_reply(package, reply) -> list[dict]`：研究者在某群組勾選的選項，只套用到該群組畫面上列名的 issue_id，逐筆展開為個別決定草稿（不提交）；未列名議題一律不展開（測試要驗）。
- 測試 `tests/test_decision_package.py`：用 `tests/fixtures` 或手造 report 驗：成員與分組不遺漏、每個 issue_id 與 evidence_ids 原樣保留、展開不超出列名、無預設選項、無 waiver 產生、函式不改輸入、L3 專屬議題不出現在可批次勾選區。

## 4. 回報格式
繁體中文、精簡：做了什麼、改了哪些檔、測試（只跑自己的測試與 `python -B -m unittest discover -s tests -t .`，在副本內）、發現的問題與你放錯級別的疑慮、我該整合的確切修改。不要 commit／push，不要跑 LLM。

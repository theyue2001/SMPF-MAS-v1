# Claude Code developer instructions — v0.11 / R3 (engine version NOT FROZEN; R3 rule set frozen 2026-12-09)
Read README.md, DECISION_REGISTER.md, 02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md, current role SOPs, gate SOPs and 08_Evaluation_Protocol. Use v0.5-R3 developer handoff as the controlling experiment specification. Do not load archived documents, historical case answers or evaluation material into formal analysis agents. A is one logical agent with self-check; B1 uses the seven roles and independent gates. Both share substantive rules, mandatory safety controls and real target-user consensus at Steps 5/10. No AI rating suggestions. Step12 M is fixed primary; P is supplementary and QFD-only comparison. Use original calculator formulas; the legacy selectable-method helper is not a formal entry point. Enforce R01–R10 and D01–D10, scoped edits, immutable logs, isolation and conditional termination. First inspect current repository and existing evidence read-only, then implement only approved gaps and test using development snippets. No changes to data, formulas or research design; no formal execution until acceptance and explicit approval. Report in Traditional Chinese.

---

# 本 repo 繼續有效的規則（v0.11 R3 之外）

以下是 v0.10 版 `CLAUDE.md` 與 2026-11-24 加入的開發授權中，沒有被 v0.11／R3 取代的規則。與 R3 衝突的句子已經移除或改寫，逐句對照見 `docs/R3_B8_CLAUDE_MD_PROPOSED.md`。有衝突時，以上方 v0.11／R3 指令、`DECISION_REGISTER.md` 與 `02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md` 為準。回覆使用繁體中文。

## 禁止事項（v0.10 原文，R3 沒有取代）
- 不得自行更動 QFD Min–Max、SOC (x−1)/6、Step12 乘法及 Step13 加權加法公式。
- 不得把「未評估」當 0，或將第一組錯誤 SOC 公式當黃金答案。
- 不得添加無 Evidence ID 支持的需求、設計要求或心理判斷。
- 不得把所有代理當成擁有一切權限的全能代理；協調治理代理不得改領域資料。
- 未核定的 SOC 詳細錨點、數值門檻與人工核准規則不能自行正式化。
- 不得上傳可識別個人或未獲允許的訪談資料至外部 API。

## 資料匯入（v0.9 原文）
研究團隊已透過 Google 表單提交資料。使用 `00_Data_Intake/` 執行必要附件讀取、去識別化／授權確認與格式轉換，按需要保留八項標準化資料模組、來源索引及 Evidence ID。**不執行任何獨立的資料充分性評分、最低數量門檻、補件判定或前置閘門。** 匯入資料後直接啟動 SMPF 第一階段，依原 G1–G4 檢核證據不足、矛盾、不可判定及人工介入；不得補造來源、訪談原話與重要度數值。

## 兩組共用核心與工程紀錄
- 單一 LLM（A）和完整 SMPF–MAS（B1）必須使用相同版本的 Shared Memory、Execution Log、Structured I/O 和 Python 計算；差異限於多代理分工、獨立 QC、Gate、治理和條件式人工介入。禁止用正式案例調整 Prompt。
- 先用 `07_Pilot_Cases` 的合成案例完成端到端測試，之後才讀取經批准的真實研究資料。
- 版本化保存案例、模型、Prompt、資料 Schema、公式及 Gate 決議；每次介入或失敗都需要記錄並在同一個 Gate 重檢。以可測試的程序、稽核紀錄與例外回覆維持系統可重現性。
- 舊規則集（v0.10.x）建立的 run 屬歷史（LEGACY），引擎以 `smpf_mas/spec_pins/` 的 v0.10 檔案重現其行為；新的 R3 run 讀現行手冊。

## 對外交付
正式對外只有 `SMPF_Quality_House.pdf` 與 `SMPF_Results.xlsx`（規格見 `01_Project_Brief/04_最終兩項交付文件規格.md`）；系統內部 JSON、Execution Log 與 X05 交換檔都不是第三份交付檔。R3 沒有設計團隊選法；發布狀態為 complete 才公開名次，partial／blocked 只匯出合法成果。

## 開發測試中的缺資料處理（DEVELOPMENT 模式；R3 版，依 RD-R3-SHEET-20261130 A7 改寫）
- 在 DEVELOPMENT 模式的開發試行或沙盒中，研究者已授權：缺少的人工決定、重要度 k、SOC 格值，可由 Claude 以**明確標示 SIMULATED** 的模擬值補上，不需逐次詢問。
- R3 的 run：Step 5／Step 10 的缺值只用登記產生器 `SIMULATED_USER_CONSENSUS`。先以 `consensus-simulate` 產生（必須給種子），再以 `consensus-import` 匯入，`--imported-by` 寫明是 Claude 依此授權轉錄。不使用 AI 候選，不改數字；正式模式一律拒絕。
- 模擬的 Gate 決定（B1）一律用引擎接受的 `simulated_*` reviewer 角色，並逐字引用研究者的授權原話。
- 舊規則集（非 R3）的 run 沿用原作法，只供歷史比較：SOC 棄權格只用 `simulate-soc`（登記的產生器與種子）；k 只接受代理自己的 AI 候選，不改數字。
- 模擬值**不是**任何人的決定、評分或核准；不得用於正式案例、正式評估或對外結論。
- 強制審查（安全、隱私、無障礙、法規）只能由具名真人以 `safety-review` 登錄，不得以模擬取代。研究者停止 run（`r3-stop`）需研究者本人指示。
- 此授權不涵蓋：改公式、量表、SOC 權重、排序政策、代理權限、放寬語意 QC；不涵蓋 DEV2 與正式案例的啟動；真實訪談資料不得上傳外部服務。
- 同一時間只能有一個工作階段驅動同一個 pilot；派發前必須重讀 `pilot next`。

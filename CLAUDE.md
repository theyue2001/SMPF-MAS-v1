# SMPF–MAS v0.9｜資料匯入直接銜接第一階段

研究團隊已透過 Google 表單提交資料。使用 `00_Data_Intake/` 執行必要附件讀取、去識別化／授權確認與格式轉換，按需要保留八項標準化資料模組、來源索引及 Evidence ID。**不執行任何獨立的資料充分性評分、最低數量門檻、補件判定或前置閘門。** 匯入資料後直接啟動 SMPF 第一階段，依原 G1–G4 檢核證據不足、矛盾、不可判定及人工介入；不得補造來源、訪談原話與重要度數值。

**A/B 一致性**：單一 LLM 與完整 MAS 使用同一份經核准的資料包、Shared Memory、Execution Log、Structured I/O 和固定運算。補充性記憶查詢消融不得中斷必要交接。七代理角色、13 步驟與三種排序結果維持原規格。

---

# Claude Code 專案指令 — SMPF–MAS v0.7

首先讀取 `README.md`、`DECISION_REGISTER.md`、`01_Project_Brief/02_四階段與13步驟對照.md`、`02_SMPF_Method_Rules/`、`03_QFD_SOC_Scoring/01_計算公式與資料條件.md`、`04_Agent_Roles_and_Permissions/00_七代理治理總則.md`、`06_Data_Schemas_and_Evidence/02_共用基礎設施.md`、`08_Evaluation_Protocol/04_公平比較與記憶查詢消融.md`。

開發目標：建立以 Claude LLM 作語意代理、以固定 Python 程式進行 QFD/SOC 計算、以四個 Stage Gate 控制執行的 SMPF–MAS 原型。先用 07 資料夾的合成案例完成端到端測試，之後才讀取經批准的真實研究資料。

## 禁止事項
- 不得自行更動 QFD Min–Max、SOC (x−1)/6、Step12 乘法及 Step13 加權加法公式。**必須同時計算三種排序，由設計團隊選擇最終方法；不得替團隊選擇。**
- 不得把「未評估」當 0，或將第一組錯誤 SOC 公式當黃金答案。
- 不得添加無 Evidence ID 支持的需求、設計要求或心理判斷。
- 不得把所有代理當成擁有一切權限的全能代理；協調治理代理不得改領域資料。
- 未核定的 SOC 詳細錨點、數值門檻與人工核准規則不能自行正式化。
- 不得上傳可識別個人或未獲允許的訪談資料至外部 API。

## 工程紀錄
版本化保存案例、模型、Prompt、資料 Schema、公式及 Gate 決議；每次介入或失敗都需要記錄並在同一個 Gate 重檢。以可測試的程序、稽核紀錄與例外回覆維持系統可重現性。

## 兩條實驗模式與共用核心
單一 LLM 和完整 SMPF–MAS 必須使用相同版本的 Shared Memory、Execution Log、Structured I/O 和 Python 計算；差異限於多代理分工、獨立 QC、Gate、治理和條件式人工介入。補充性記憶查詢作為獨立配置可關閉，但不得關閉基本記憶/必要交接。禁止用正式四案調整 Prompt。


## v0.10 最終對外交付（僅輸出規格變更）
完成 G4 並取得設計團隊決策後，正式交付 `SMPF_Quality_House.pdf`（主頁依 `01_Project_Brief/SMPF_Quality_House_reference.png` 版型；附加三排序與團隊決策資料）及 `SMPF_Results.xlsx`（可編輯的完整計算與決策紀錄）。不得另把系統內部 JSON/Execution Log 當成第三份正式交付檔。參見 `01_Project_Brief/04_最終兩項交付文件規格.md`。其餘 v0.9 規範不得修改。

## 開發測試中的缺資料處理（DEVELOPMENT 模式）
- 在 DEVELOPMENT 模式的開發試行或沙盒中，研究者已授權：缺少的人工決定、重要度 k、SOC 格值，可由 Claude 以**明確標示 SIMULATED** 的模擬值補上，不需逐次詢問。
- 模擬決定一律用引擎接受的 `simulated_*` reviewer 角色，並逐字引用研究者的授權原話；SOC 棄權格只用 `simulate-soc`（登記的產生器與種子）；k 只接受代理自己的 AI 候選，不改數字。
- 模擬值**不是**任何人的決定、評分或核准；不得用於正式案例、正式評估或對外結論；強制審查標籤（安全、隱私、無障礙）的真人審查不得以模擬 accept 取代。
- 此授權不涵蓋：改公式、量表、SOC 權重、排序政策、代理權限、放寬語意 QC；不涵蓋 DEV2 與正式案例的啟動；真實訪談資料不得上傳外部服務。
- 同一時間只能有一個工作階段驅動同一個 pilot；派發前必須重讀 `pilot next`。

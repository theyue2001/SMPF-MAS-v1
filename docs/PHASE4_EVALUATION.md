# Phase 4 評估工具（`smpf_mas/evaluation/`，v0.1.0）

依 `08_Evaluation_Protocol/` 01–04 建立，只做**量測與打包**：
- 不判定哪個條件較好，不做推論統計。
- 不替研究者選主要結果、k、指標變體或隨機化方式（08/03 預先登錄事項）。
- 不自動對齊不同執行的 UR/DR，不用文字相似度。
- 不寫入任何執行目錄：`memory.sqlite` 以 SQLite 唯讀模式開啟（引擎 API 每次讀取會寫稽核列，故不用）。

## 指令（整合後：`python -m smpf_mas eval <子指令>`）
| 子指令 | 用途 | 結束碼 |
|---|---|---|
| `check-fairness --a --b1 [--b2] [--formal]` | 公平比較檢查 | 0；拒絕 2 |
| `compare --a --b1 [--b2] --out DIR [--alignment F \| --identity-alignment] [--k K]` | A/B 描述性報告（`ab_report.json`、`ab_report.md`） | 0；拒絕 2 |
| `ablation-check --b1 --b2` | 機制消融完整性 | 0；失敗 1 |
| `metrics RUN [--with RUN2 ...]` | 單次指標；加 `--with` 算跨執行指標 | 0 |
| `blind-export --a --b1 --experts E01,E02 --seed S --scheme independent\|balanced --out DIR` | 專家盲評包 | 0；拒絕 2；洩漏 1 |
| `blind-import --key KEY RECORDS...` | 評分匯入與描述摘要 | 0；拒絕 2 |
| `leak-scan DIR [--literal X]` | 重新掃描盲評包 | 0；有發現 1 |

## 公平比較檢查（08/04、06/02）
**拒絕**（不產生比較指標）：
- 同一 run 用於兩個條件；
- 條件語意不符：A 須有 `baseline_state.json`、只有 `single_llm`、無 Gate/QC/升級事件；B1/B2 須有協調狀態，補充查詢開關依序為開／關；
- 執行完整性：記憶綁定、日誌 run/condition 隔離、雜湊鏈、`run.json` config 與建立時記錄的雜湊不一致；
- 案例、輸入雜湊、config 雜湊、`frozen`、引擎／方法／Schema／計分模組版本、公式版本、後端、宣告模型、Prompt 組版本不同；
- B1/B2 同一代理任務的 Prompt 版本不同；
- SOC／α‧β 權重或最終方法決策不同（含只有部分執行有決策）。

**標記**（可比較，但報告必須寫明）：
- config 未凍結（`--formal` 時改為拒絕）；
- 後端為檔案 fixture，或只記錄宣告模型 `inherit`（OD-9）；
- 合成案例或合成測試審核人；
- 未完成的執行；
- 權重來源不同；
- B 在執行中補登 k_i（OD-13）；
- 現存 Prompt 檔與執行時版本不同（無法確認 A、B 共用相同 Prompt 文字）；
- 單一執行跨多個引擎版本。

A 的 Prompt 不含角色規格，與 B 不同屬設計使然，不判定為不公平。

## 機制消融完整性（B1 vs B2）
檢查項目：
1. 條件 B1/B2。
2. 輸入雜湊相同。
3. config 完全相同；條件 ID 不在 config 內，是唯一差異。
4. 版本、後端、宣告模型相同。
5. 日誌開關 B1=true、B2=false。
6. B1 有補充查詢；B2 的查詢全被拒為 `ablated (B2)`。
7. 已到達階段的基本記憶與必要交接鍵都存在。
8. 必要交接讀取 (actor, key) 集合相同。
9. Claude Code 任務封包：B2 不得有 `supplementary_context`。檔案後端無封包，標為不適用。
10. 兩者都有 QC Gate 檢查、協調者放行、人工升級管道。
11. 日誌雜湊鏈正常。

## 客觀指標（08/03）
項目範圍：B＝目前有效的 Gate 核准快照；A＝最終階段輸出。A 的 UR 排除 abstain，DR 限計算器有效集合。

| 指標 | 操作定義 | 分子／分母 |
|---|---|---|
| 證據可追溯率 | 有效連結＝ID 存在於輸入證據、可用於分析（授權、去識別、同意、ready、無識別字旗標），且有 `source_locator` | 嚴格：連結≥1 且全有效的項目／項目數；寬鬆：≥1 有效連結的項目／項目數；連結層級：有效連結／全部連結（UR、DR、SOC 分列與合計） |
| 無有效證據項目 | 未引用證據，或引用全部無效 | 項目數／項目數；須人工核對樣本 |
| 僅研究者推論支持 | 有效連結全為 `researcher_inference` | 項目數／項目數 |
| 跨階段一致性 | B：Gate 核准仍有效時改寫 `stage1/needs`、`stage2/requirements`；supersede 無對應人工決策；下游引用核准集合外項目或排序集合不符。A：下一階段已讀取後又改寫，或引用交接集合外項目 | 違規數／UR＋DR 數 |
| abstention | 日誌 `agent_run` 狀態計數、無輸出的後端呼叫、被擋的外部傳輸；最新輸出的項目層級 abstain | 計數；是否適當（含過度拒答）須人工標註 |
| 人工介入 | 升級、人工決策（類型／Gate／角色）、人工輸入、預先登錄紀錄、QC 判定、退回代理、重檢 | 計數；A 依設計為 0 |
| 資源 | 牆鐘＝日誌首尾時間差（含等待人與子代理）；後端耗時合計；等待人工；等待子代理；重試 | Token 一律 null（OD-17），不估算 |

## 跨執行指標與對齊
- 不同 LLM 執行的 ID **不代表同一項目**。沒有對齊時一律回報 `not_computable_without_alignment`。
- 對齊檔（`smpf_mas/schemas/eval_alignment.schema.json`）：由人填寫，`method` 只能是 `human_judgement`。每列為 `run_id → 項目 ID`（無對應填 null），須一對一。
- `--identity-alignment`：呼叫者明確宣告同 ID 即同項目，只適用 fixture 執行；輸出會載明。

| 指標 | 定義 |
|---|---|
| Top-k 重疊 | 各自排名 ≤ k 的 DR 集合交集／k；左側未對齊的 DR 不可能重疊。k 必須傳入，無預設。邊界同分使集合不等於 k 時不計算 |
| Spearman ρ／Kendall τ-b | 已對齊 DR 的名次值；ρ 用中位名次處理同分，τ-b 用同分校正；三種排序各算，有共同方法決策時另算最終順位 |
| Cohen's κ | 已對齊 UR 的第一層（經驗層次）與第二層（設計面向）分別計算 |
| SOC ICC | 評分者＝兩次執行。ICC(2,1) 雙向隨機、絕對一致；ICC(3,1) 雙向混合、一致性。分三構面合併與逐構面；null／abstain 排除，不當 0 |

## 專家盲評匯出（08/02 第一階段）
- 前提：A 與 B1 都已完成，且公平檢查未拒絕。
- 每位匿名專家一份包：`packages/<ID>/review_<ID>.xlsx` 與 `rating_record_<ID>.json`。
- 標籤：X＝先呈現，Y＝後呈現。
- 兩份輸出用同一渲染器、同一版面：UR、DR、關係矩陣、SOC、三種排序。最終順位只在兩者有相同方法決策時列出。
- 不呈現：run／條件 ID、代理與角色名、Gate 歷程、QC、人工決策、引擎紀錄、項目狀態與來源、`source_locator`、檔名、時間戳。
- 摘錄預設不附，`--include-excerpts` 才附。
- 隨機化：seed 與 scheme 必填。`independent`＝每位專家各自抽順序；`balanced`＝兩種順序各半，奇數時多出的一位隨機。
- 同一 seed 產生位元組相同的包：zip 與文件時間固定為中性值。
- 評分紀錄依 `expert_blind_review_record_template.json` 產生，只把兩個標籤改為 X/Y。量尺 1–5，草案未驗證；不虛構 ESS 題文。
- 盲碼鑰匙：`researcher_only/blinding_key.json`，不放進任何包。
- 洩漏掃描：檢查檔名、工作表名、儲存格、註解、定義名稱、文件屬性、JSON 鍵值，以及 run ID、路徑、請求 ID、config ID 的原始位元組。任何發現都中止匯出，暫存檔全部刪除。採 fail-closed，內容本身含「閘門」「baseline」等字也會擋下，須人工處理。

## 評分匯入
- 每份紀錄須符合範本欄位、案例、專家 ID、標籤順序與量尺文字。
- 評分只接受整數 1–5 或 null；0、6、3.0、"3"、true 一律拒絕整批匯入。
- 同一專家重複提交，同樣拒絕。
- `completed_before_system_use` 必須是布林值；為 false 的紀錄不納入摘要並列出。
- 摘要只列各面向、各條件的 n、缺值數、中位數、最小值、最大值。

## 需預先登錄（研究者決定，工具不代選）
- 主要與次要結果；可追溯率採嚴格、寬鬆或連結層級。
- Top-k 的 k、邊界同分處理。
- ICC 形式（2,1）或（3,1），以及合併或逐構面。
- κ 採用哪一層分類。
- 重複執行次數，以及失敗或未完成執行如何處理。
- 對齊程序：誰對齊、是否對條件保持盲性、意見不一時如何裁決。
- 盲評：專家人數與匿名 ID、隨機化 scheme 與 seed、是否附摘錄（倫理）、未在系統操作前完成者的處理。
- 正式評估一律用 `--formal`，config 必須 `frozen: true`，並固定權重與最終方法決策（OD-13：k_i 執行前全部登錄）。

## 限制
- 測試只用合成 fixture 與合成審核人；檔案後端無 LLM。封包檢查以人工放置的封包測試，未派送子代理。
- 宣告模型只能記錄 `inherit`，無法證明實際模型版本（OD-9）。
- 洩漏掃描是字串規則，不能保證語意上無法辨識條件（例如輸出風格）。

## 引擎 0.10.1 修正（2026-11-22，試行環境）
- `prompt_set`：Prompt 標籤可含規則集後綴（`v3+r0107+r0108+<雜湊>`、`+csi01`、`+amd02`）；只比較**兩邊都有執行的任務**，B 專屬任務（語意 QC、定向修訂）列為資訊 `prompt_tasks_condition_specific`，不再使 A/B 被判不公平。drift 檢查改以該執行自己的規則集重組 Prompt。
- `same_backend`：任務封包目錄改以解析後路徑判斷是否位於執行目錄內（路徑含符號連結時不再誤判）。
- 條件 A 現可在 handbook v0.10.7／v0.10.8 下執行，公平性檢查因此可比較同一規則集的 A／B1／B2。
- 試行環境 `python -m smpf_mas pilot collect` 會自動呼叫 `check-fairness`、`ablation-check` 與 `metrics`，詳見 `docs/PILOT_TESTING_ENVIRONMENT.md`。

# TEST_G_INTERVIEW15 資料來源更正（Superseding provenance correction）

決議編號：**RD-PROVENANCE-TESTG15-20261123**　記錄日期：2026-11-23　模式：DEVELOPMENT（開發試行，非正式評估）
機器可讀版：`docs/case_provenance_TEST_G_INTERVIEW15.json`

## 現行分類（任何新對話、代理與報告以此為準）

> **Authentic course-based interview-derived data, organized and synthesized by the researcher.**
> 真實的課程訪談衍生資料，由研究者整理與綜整。

研究者確認（Claude Code 對話轉錄，非研究者在終端機或介面輸入）：

1. 這是真實、由訪談衍生的研究案例。
2. 訪談由研究者指導之課程中的學生實際執行。
3. 學生訪談其他學生，蒐集真實回答。
4. 研究者事後將蒐集到的訪談資訊整理、綜整成用於 SMPF–MAS 測試的資料集。
5. 此資料集**不得**被描述為合成、虛構、模擬或 AI 生成的訪談內容。
6. 資料來源已由研究者確認；**不得**再重複「原始課堂資料與匯入資料」的比對（研究者指示）。
7. 研究者表示此整理後資料集是開發試行的授權輸入。

## 與下列事項的區別

| 項目 | 狀態 |
|---|---|
| TEST_G_INTERVIEW15 訪談資料集 | **真實訪談衍生資料**（本文件的分類） |
| 標為 SIMULATED／`synthetic_test_reviewer` 的人工審查決定、k 值、SOC 評分、覆核者 | **只為測試技術流程**的模擬值；不是訪談對象的資料，也不是研究者核准；仍標 SIMULATED，與資料真實性互不影響 |
| SYN01／SMOKE-SYN01 | 合成工程測試資料，不變 |
| 任何結果 | 一律是 DEVELOPMENT PILOT，不是正式評估；真實資料不等於正式結果 |

## 歷史紀錄的讀法（未改寫）

下列紀錄**原樣保留**作為稽核軌跡，其中「虛構／模擬／TEST ONLY」字樣是更正前的描述，已被本文件取代：

- `data/intake/TEST_G_INTERVIEW15/` 全部檔案（研究背景、受訪者「虛構 S01–S15」、`authorization.verified_by`「TEST ONLY 虛構資料」、匯入確認紀錄與雜湊）及 `superseded/`、`data/intake/_scenarios/`。
- `configs/pilot_v0108_TEST_G_INTERVIEW15.json`（`evidence_provenance = simulated_interview_evidence`）及更早的 `configs/*TEST_G_INTERVIEW15*`。
- 先前所有 TEST_G_INTERVIEW15 的 pilot、run、Execution Log、報告，以及 `docs/` 內稱此案例為模擬的文件。
- 匯入檔案的雜湊與內容未動；授權區塊（deidentified／research_use_approved／external_ai_processing_approved）數值未動，只是其 `verified_by` 文字寫於舊標示之下，文字已被本更正取代。

「TEST ONLY／DEVELOPMENT」自此只描述**用途**（工程測試），不再描述資料來源。

## 引擎端的標示

- 新設定檔 `configs/pilot_v0113_TEST_G_INTERVIEW15.json` 與 v0108 設定**只差** `evidence_provenance`（→ `research_data_per_intake`）與 `description`；SOC 權重 1/3 各、α＝β＝0.50、M 為主排序、P 為補充、QFD-only 為對照等設定一律相同。
- `research_data_per_intake` 是引擎既有的列舉值，只影響 manifest、公平性旗標與匯出的標示；不改任何計算、Gate 或決定；引擎程式碼未更動。
- 該值的中文標籤為「依已確認的匯入紀錄（未獨立驗證）」。這是引擎對「來源由研究者宣告、系統未獨立驗證」的一貫說法，不代表資料可疑。完整分類以本文件為準。

## 限制

- 來源屬研究者宣告，引擎與 Claude 未獨立驗證（亦無須驗證，依研究者指示）。
- 訪談對象對 AI 處理的同意範圍，系統沒有獨立證據，依研究者聲明視為已授權；資料仍只在本機處理、不上傳外部 API、不 push。

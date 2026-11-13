# Phase 4 資料匯入操作說明（C1，intake 工具 0.1.0）

把研究團隊已提交的 Google 表單回應與附件，轉成去識別化、依同意篩選、可追溯的八模組資料包，讓 `load_bundle` 直接載入並進入第一階段／G1。

- **v0.9：沒有前置閘門。** 不做資料充分性評分、數量門檻或補件判定；證據不足、矛盾由 G1–G4 處理。
- **離線。** 不連網、不下載 Drive 連結、不呼叫 LLM。
- **不補造。** 不產生引述、參與者、情境或重要度；問卷分數不會變成重要度。
- **授權旗標只來自研究者。** `deidentified`、`research_use_approved`、`external_ai_processing_approved` 由表單的授權題（或附件清單內研究者確認區塊）提供，工具從不設定。

> **一站式入口**：一般使用者請用 `python -m smpf_mas intake run`（或介面「匯入研究資料」），自動依序執行下列四步並產生確認摘要；
> 研究者確認後才能啟動第一階段。見 [INTAKE_ONE_ENTRY.md](INTAKE_ONE_ENTRY.md)。以下四個分步指令保留，輸出相同。

## 1. 準備的檔案

| 檔案 | 內容 | 存放位置 |
|---|---|---|
| 表單回應匯出 | Google 表單「下載回應」CSV（UTF-8，可含 BOM）或 XLSX；一列＝一份提交 | 任意 |
| 欄位對應設定 | 由 `configs/intake/google_form_mapping.TEMPLATE.json` 複製；`column` 必須與表頭**完全相同**（只忽略前後空白） | `configs/intake/`，凍結後改版號 |
| 附件清單 | `attachment_manifest.TEMPLATE.json`（或 CSV）：表單連結／檔名 → 本機路徑、`source_type`、擷取規則、匿名 ID | **專案外**或 `data/restricted/`（檔名、標籤可能含姓名） |
| 同意登錄 | `consent_register.TEMPLATE.csv`：`participant_id`／`source_id` → 狀態 | 任意（只放匿名 ID） |
| 身分對照表 | 真實姓名、暱稱、學號 → 匿名 ID（格式見 §4） | **必須在專案資料夾外**，否則工具拒絕 |

`data_classification` 為 `research_data` 時必須提供身分對照表，沒有例外（OD-23，2026-11-09 核准；原 `--without-identity-map` 已移除）。

## 2. 指令

整合者掛上 CLI 後：

```
python -m smpf_mas intake form         --export 回應.csv --mapping 對應.json --out-dir 輸出夾
python -m smpf_mas intake attachments  --attachments 附件清單.json --form 回應.csv --mapping 對應.json
python -m smpf_mas intake build-bundle --form 回應.csv --mapping 對應.json --attachments 附件清單.json \
       --consent 同意登錄.csv --identity-map D:\secure\identity_map.json --case-id 案例代碼 --out 輸出夾 \
       [--vault D:\secure\vault]
python -m smpf_mas intake trace-check  --bundle 輸出夾\<案例>.bundle.json --manifest 輸出夾\<案例>.intake_manifest.json \
       --attachments 附件清單.json   （或 --vault D:\secure\vault）
```

結束碼：0 完成；1 有阻擋性發現（表頭缺漏、追溯斷裂）；2 拒絕執行（例：對照表在專案內），stderr 只列代碼。

`build-bundle` 產出：

| 檔案 | 用途 |
|---|---|
| `<案例>.bundle.json` | 八模組資料包，交給 `run`／`experiment` |
| `<案例>.intake_manifest.json` | 資料身分：工具版本、對應設定雜湊、每個來源雜湊、資料包 SHA-256、計數、排除清單。無時間戳、無路徑，同輸入必同雜湊。**A、B 條件以此為同一份資料的依據**（08/04 v0.9） |
| `<案例>.intake_report.json` | 未對應欄位、問題、排除、待覆核、去識別化紀錄（只有次數、類型、定位） |
| `<案例>.research_intake.json` | 六段內部結構（已去識別化），供稽核 |

A/B 執行前可用 `smpf_mas.intake.bundle.check_bundle_identity(bundle, manifest)` 確認兩條件讀的是同一檔。

## 3. 規則摘要

**表單對應**：只認設定檔列出的表頭；表頭改字即視為缺漏（`MAPPED_COLUMN_MISSING`），不比對相似度。未對應欄位（時間戳記、Email 等）列在報告、不進資料。型別欄位只接受設定檔宣告的值（`enum_map`、`boolean_map`、`integer`、`unknown_values`），其他值回報 `VALUE_NOT_MAPPED`、維持空白預設。自由文字照原樣（含「不確定」）。`needs_status` 的 `unknown`／`not_yet_organized` 保留。重要度逐筆照填寫匯入（1–5 整數；`4.5` 會被拒收並回報），以需求線索 ID 為鍵，不自動對映 UR（OD-5）。

**附件**：表單上傳欄的 Drive 連結只用來比對附件清單（完整字串 → Drive 檔案 ID → 檔名），**從不下載**；比對不到的列為 `FORM_ATTACHMENT_NOT_IN_MANIFEST`，報告只記欄位、位置與連結雜湊。每個檔案記錄 SHA-256、大小，以檔頭魔術位元組加副檔名判定格式：

| 可讀 | 不讀（`unsupported_or_needs_review`） |
|---|---|
| txt、md、csv（UTF-8）、xlsx、docx（本文段落）、有文字層的 PDF | 圖片、音訊、影片、掃描 PDF、舊版 doc/xls、pptx、非 UTF-8 文字（如 Big5）、副檔名與內容不符、未知格式 |

原始檔只以唯讀方式開啟。`--vault`（須在專案外）會複製成 `<source_id><副檔名>`、設為唯讀並驗證雜湊。

**同意**：狀態 `approved_for_processing`／`unverified`／`restricted`／`withdrawn`。條目的 `source_id` 空白或相同、`participant_id` 空白或相同即適用；取最嚴格者（撤回 ＞ 限制 ＞ 未確認 ＞ 核准）；沒有條目＝未確認。只有核准可用。資料包綱要沒有 `withdrawn`，寫成 `restricted`，排除報告保留 `CONSENT_WITHDRAWN`。來源整體被撤回或限制時，該檔不讀取內容。

**去識別化**（本機輔助，不保證匿名）：URL → `[URL]`、Email → `[EMAIL]`、對照表姓名／暱稱 → `[NAME:P03]`、對照表學號 → `[STUDENT_ID:P03]`、身分證／居留證 → `[NATIONAL_ID]`、設定的學號樣式 → `[STUDENT_ID]`、電話 → `[PHONE]`。之後再跑 `evidence.pii_flags`；仍有疑似識別碼的證據列為 `RESIDUAL_PII_NEEDS_REVIEW` 並排除，不自動解除。表單文字欄有殘留時整欄保留為空並回報 `FORM_FIELD_WITHHELD_RESIDUAL_PII`。

**擷取規則（依附件清單宣告，不推測）**：

| `evidence_rule` | 切分 | `evidence_type` |
|---|---|---|
| `transcript_turns` | 以「標籤：」開頭的發言輪次；標籤經 `speaker_map`、身分對照表或已宣告 ID 解析；`null`＝訪談者，不擷取 | `quote` |
| `observation_paragraphs` | 空行分段（docx 每段、PDF 每區塊；md 標題不算） | `observation` |
| `survey_table` | 每個回答格，文字為「問題：…／回答：…」；受訪者經 `respondent_map` 等解析 | `survey_response` |
| `researcher_memo_paragraphs` | 同觀察分段 | `researcher_inference` |
| `register_only` | 只登錄雜湊，不擷取 | — |

未宣告規則、規則與格式不符、未宣告的說話者或受訪者 → 不擷取，列入待覆核。參與者與情境 ID 只用宣告值。情境 ID 不在表單內時回報 `CONTEXT_ID_NOT_IN_FORM`：真實資料（`research_data`）整份附件不處理、列入待覆核，合成資料只警告。真實資料的問卷必須明確列出 `question_columns`，否則該附件不處理（`SURVEY_QUESTION_COLUMNS_REQUIRED`）（OD-23）。

**ID 與定位**：Evidence ID `E-<source_id>-<序號>`（同輸入必同 ID）；來源 ID 用附件清單值，未填則依清單順序給 `SRC001`…（跳過已用者）。定位：`SRC/line:5-6`、`SRC/para:3`、`SRC/page:1/block:2/line:1..page:1/block:3/line:2`、`SRC/sheet:1/row:3/col:4`。

**追溯檢查**：每筆證據 → 來源存在 → 檔案雜湊一致 → 依定位重新讀出的片段 HMAC 一致 → 資料包文字雜湊一致。片段 HMAC 的金鑰由檔案內容導出，只拿到 manifest 無法反推短片段。

## 4. 身分對照表格式（放在專案外）

```json
{"map_type": "smpf_identity_map",
 "entries": [{"participant_id": "P01", "names": ["<姓名>"], "aliases": ["<暱稱>"], "student_ids": ["<學號>"]}]}
```

或 CSV：`participant_id,kind,value`（`kind` = name／alias／student_id）。詞長至少 2 字；同一詞對到兩人會被拒絕。錯誤訊息只列條目序號，不列內容。

## 5. 主要理由代碼

| 代碼 | 意義 |
|---|---|
| `CONSENT_WITHDRAWN`／`CONSENT_RESTRICTED`／`CONSENT_UNVERIFIED` | 同意狀態不可用 |
| `RESIDUAL_PII_NEEDS_REVIEW` | 去識別化後仍有疑似識別碼 |
| `SPEAKER_LABEL_NOT_DECLARED`／`RESPONDENT_NOT_MAPPED`／`NO_SPEAKER_TURNS_FOUND` | 說話者或受訪者未宣告 |
| `EVIDENCE_RULE_NOT_DECLARED`／`RULE_FORMAT_INCOMPATIBLE`／`REGISTER_ONLY` | 未擷取 |
| `FORMAT_NOT_SUPPORTED`／`FORMAT_EXTENSION_MISMATCH`／`PDF_NO_TEXT_LAYER`／`TEXT_ENCODING_NOT_UTF8`／`ATTACHMENT_FILE_MISSING` | 不可讀 |
| `FORM_ATTACHMENT_NOT_IN_MANIFEST`／`FORM_ATTACHMENT_AMBIGUOUS` | 表單連結無法對到本機檔 |
| `SOURCE_HASH_MISMATCH`／`SOURCE_FILE_MISSING`／`SEGMENT_MISMATCH`／`LOCATOR_UNRESOLVABLE`／`TEXT_HASH_MISMATCH`／`BUNDLE_HASH_MISMATCH` | 追溯斷裂 |

## 6. 限制與研究者待辦

- 不解析：圖片、影音、掃描 PDF（無 OCR）、舊版 Office、pptx、非 UTF-8 文字、docx 頁首頁尾／註解／文字方塊外框架；這些只登錄雜湊，內容需人工整理。
- 姓名偵測只靠身分對照表；未列入的姓名、地點、可辨識細節不會被發現。`deidentified` 必須由研究者確認。
- 需求線索的 `evidence_ids` 不會自動填；`need_clues` 若要連到證據，需研究者另行提供。
- 表單的方法、情境題若是逐題分欄，需在對應設定中逐欄宣告（`research_methods[0].…`、`use_contexts[1].…`）。
- 正式 A/B 前：凍結對應設定（改 `mapping_version`）、附件清單與同意登錄，以 manifest 雜湊鎖定資料包。

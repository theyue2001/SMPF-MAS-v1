# 共用 JSON 交換契約：獨立評分（R3-ext-0.4-draft）

2026-12-12｜引擎 0.31.0｜**草案，未凍結**｜DEVELOPMENT 合成範例｜給評估網站（Codex）與研究引擎共同使用

> 本文是引擎與評估網站的**唯一**評分交換規格。網站端不得另訂格式。要改欄位，先改本文與 `smpf_mas/schemas/` 的 schema，兩端同步。研究者核准前不凍結。
>
> 名稱說明：本文與網站中的「B」，就是系統內部代號的「B1」（B2 已取消，不再有）。檔案內的 `condition` 欄位仍是 `A` 或 `B1`。

## 1. 為什麼有這份契約

新的正式實驗不再用「群體共識整數」。同一批五位目標使用者，在獨立的評估網站上**各自獨立**為兩個匿名條件（A、B1）評分；網站計算算術平均與統計量；研究者把**每個條件各自的**彙整檔匯入該條件的 run，**匯入這個動作就是研究者的核准**（引擎記下匯入者、時間與檔案雜湊；網站不需要核准按鈕）。

| 步驟 | 評分者做什麼 | 引擎吃進去的數值 |
|---|---|---|
| Step 5 | 每位參與者對每個 UR 評 1–5 整數 | 每個 UR 的算術平均（可為小數）＝ 使用者需求重要度 k |
| Step 10 | 每位參與者對每個 DR 的三個構面各評 1–7 整數 | 每個 DR、每個構面各自的算術平均（可為小數） |

- 平均**不叫共識**，也不四捨五入；引擎以「整數總和＋有效人數」的精確分數保存，再把對應的浮點數交給計算模組。
- 缺漏、無法判斷是明確狀態，**不算 0、不由 AI 補值**；AI 不產生、不推薦、不替代任何參與者評分。
- 歷史的共識檔（X02／X04，`R3-ext-0.2-draft`）與舊 run 不變；新舊兩條路徑由 run 的設定 `rating_input_mode` 決定，一個 run 只走一條。

## 2. 版本與檔案

| 項目 | 值 |
|---|---|
| `schema_id` | `smpf-r3-exchange`（不變） |
| `schema_version` | 新的評分檔與待評清單：`R3-ext-0.4-draft`；既有 `R3-ext-0.2-draft`（共識）與 `R3-ext-0.3-draft`（X05 完整性摘要）仍被接受 |
| 檔案雜湊 | `sha256-file-bytes`：取檔案位元組，**不要重新序列化**後再算 |
| 項目雜湊 | `SMPF-ITEMHASH-1`（凍結，不變）。項目文字改變就改雜湊 |

| 代號 | `exchange_type` | 方向 | 時點 | schema |
|---|---|---|---|---|
| X01 | `pending_ur_ratings` | 引擎 → 網站 | Step 5 | `r3x01_pending_ur_ratings` |
| **X02A** | `ur_aggregate_ratings` | 網站 → 引擎 | Step 5 | `r3x02a_ur_aggregate_ratings` |
| X03 | `pending_dr_ratings` | 引擎 → 網站 | Step 10 | `r3x03_pending_dr_ratings` |
| **X04A** | `soc_aggregate_ratings` | 網站 → 引擎 | Step 10 | `r3x04a_soc_aggregate_ratings` |
| X05 | `sealed_results` | 引擎 → 網站 | 結束 | `r3x05_sealed_results`（0.4 加寬，見 §7） |

Schema 檔：`smpf_mas/schemas/*.schema.json`（JSON Schema 2020-12，只用 `type/enum/const/required/properties/additionalProperties/items/minItems/uniqueItems/minLength/minimum/maximum/pattern/anyOf`，任何標準驗證器都能用）。合成範例與 schema 副本：`docs/r3_rating_contract_v04/`。

## 3. 兩階段流程（A、B1 各自獨立，各自暫停）

```
階段一  A 與 B1 各自完成 UR 產生 → 各自在 Step 5 暫停（WAITING_USER_RATING，狀態存檔）
        研究者把兩份 X01 匯入網站 → 五位參與者各自為兩組 UR 評 1–5（約 30–60 分鐘）
        網站彙整 → 研究者匯出兩份 X02A 並分別匯入 A、B1（匯入即核准）→ 各自續跑 QFD 轉譯
階段二  A 與 B1 各自完成 QFD 轉譯 → 各自在 Step 10 暫停
        研究者把兩份 X03 匯入網站（可另約日期）→ 五位參與者各自為兩組 DR 的三構面評 1–7（約 60–90 分鐘，可分段）
        網站彙整 → 研究者匯出兩份 X04A 並分別匯入（匯入即核准）→ 各自完成排序與品質屋
```

引擎指令（人工匯入匯出即可，不需要即時 API）：

```
python -m smpf_mas consensus-status <run_dir>                        # 唯讀：已匯出的清單與已匯入的檔案
python -m smpf_mas consensus-import <run_dir> <X02A或X04A.json> --imported-by <研究者ID>   # 只限本人，不在執行套件工作階段內
```

（指令名稱沿用歷史名稱；`rating_input_mode` 為 `independent_mean_v1` 的 run 只接受 X02A／X04A，拒收共識檔，反之亦然。）

## 4. X01／X03：待評清單（引擎 → 網站）

與 0.2 版相同的欄位，另加（只在獨立評分 run）：

| 欄位 | 內容 |
|---|---|
| `schema_version` | `R3-ext-0.4-draft` |
| `rating_mode` | `independent_mean_v1` |
| `assessment_stage` | `step5_ur_importance`／`step10_soc` |
| `release_policy` | `{min_valid_responses, status, approval_ref}`：本 run 登記的放行政策（見 §6）。**網站必須依這份政策回報，不得自訂** |

每個項目含 `item_version`、`item_hash`、項目文字、Evidence ID 與引用的證據原文、`rating_request`（`new`／`re_rating_after_substantive_change`／`format_only_rebind`）。**清單不含任何 AI 分數。** 匿名版本 ID `anonymous_version_id`（`AV-…`）在同一個 run 的兩個步驟相同；網站不得向評分者揭露條件。

## 5. X02A／X04A：獨立評分彙整檔（網站 → 引擎）

### 5.1 檔頭

| 欄位 | 規則 |
|---|---|
| `exchange_type` | `ur_aggregate_ratings`（Step 5）／`soc_aggregate_ratings`（Step 10） |
| `step`、`assessment_stage` | 5／`step5_ur_importance`；10／`step10_soc` |
| `case_id`、`run_id`、`condition`、`anonymous_version_id`、`evaluation_mode` | 必須與待評清單完全相同（V-04）。**一份檔案只對一個 run**，不可跨條件、跨 run |
| `responds_to` | `{exchange_id, exchange_type, file_sha256}`：回應的待評清單與其**位元組**雜湊（V-02） |
| `rating_mode` | `independent_mean_v1` |
| `rater_group_id`、`aggregation.rater_codes` | 評分者群組與假名代碼（`P01`…，**不是姓名**）。A 與 B1 必須是同一批評分者（兩組的 `rater_codes` 應相同） |
| `aggregation` | `{method:"arithmetic_mean", sd_method:"sample_n_minus_1", rounding:"none", scale_low, scale_high, expected_raters, rater_codes}`。Step 5 為 1–5，Step 10 為 1–7 |
| `release_policy` | 必須等於待評清單的 `release_policy`（V-35） |
| `disagreement_policy` | `{status:"NOT_DEFINED", criteria:null}`，除非研究者核准門檻（見 §6）。網站不得自訂分歧門檻 |
| `approval` | **網站不做核准**：送 `{status:"not_approved", approved_by:null, approved_at:null, approval_ref:null}` 即可。研究者匯入時，引擎依匯入紀錄蓋章：`approved_by`＝匯入者、`approved_at`＝匯入時間、`approval_ref`＝政策核准編號。若檔案自帶 `status:"approved"`，則 `approved_by`、`approved_at` 必填（V-36） |
| `contains_simulated` | 真實資料一律 `false`；FORMAL run 拒收 `true`（V-06） |
| `presentation` | 呈現紀錄（工作階段、順序種子），FORMAL 必填（V-23）。全組共用順序時可沿用 `position_in_session`。逐人輪替時用 `rater_positions`，例如 `{"P01":1,"P02":2}`。每個值是本檔條件在該人的第幾份，須為 1 或 2，代碼須與應評名單完全相同。兩種欄位擇一。 |

Google 表單路徑由研究者保存逐人指派順序。轉檔時將順序表存成 UTF-8 CSV，以 `--plan 順序.csv` 傳入。每位受測者一列，兩欄如下（僅示意，請填實際指派）。

```csv
評分者代碼,先做
P01,X
P02,Y
```

預設 X 對應單一 LLM（A），Y 對應多代理系統（B1）。若本批次的對照相反，加 `--a-label Y`。
轉檔程式會把順序寫入送給引擎的兩份彙整檔。Google 表單的提交時間僅供對照，與指派順序不同時列入核對報告。

### 5.2 每筆紀錄

Step 5 以 `need_id` 為鍵；Step 10 以 `requirement_id`＋`dimension`（`comprehensibility`／`manageability`／`meaningfulness`）為鍵。**每個待評格恰好一筆**（V-05）。

| 欄位 | 規則 |
|---|---|
| `item_version`、`item_hash` | 必須等於待評清單的值（V-03）；文字改過的舊版分數不得套用 |
| `rating_status` | `approved`（可用）／`insufficient_responses`（有效人數未達放行條件）／`waiting_user_rating`（尚無） |
| `approved_score` | 有效評分的**算術平均**，JSON 數字，可為小數，**不得四捨五入**；非 `approved` 時為 `null`。範圍：Step 5 為 1–5，Step 10 為 1–7 |
| `sum_valid`、`n_valid` | 有效評分的整數總和與人數。引擎以 `sum_valid / n_valid`（精確分數）檢查 `approved_score`（誤差 ≤ 1e-9）（V-31） |
| `n_missing`、`n_unable_to_judge`、`n_expected` | 缺漏、無法判斷、應評人數；三者相加必須等於 `n_expected`（V-33） |
| `sd_sample` | 樣本標準差（分母 n−1）；`n_valid` < 2 時為 `null`；`min = max` 時為 0 |
| `min`、`max` | 有效評分的最小、最大整數 |
| `score_source` | 固定 `independent_participant_mean` |
| `individual_ratings` | 選填但**建議附上**：`[{rater_code, state, rating, rated_at}]`。`state` 為 `rated`／`missing`／`unable_to_judge`；只有 `rated` 有整數 `rating`，其餘一律 `null`（**不得填 0**）。有附就逐項重算總和、人數、min／max、樣本標準差並比對（V-33） |
| `rebound_from_item_hash` | 只用於純格式改綁：待評清單事先註明 `format_only_rebind`，且分數與統計量必須與原核准值完全相同（V-19）。否則為 `null` |

### 5.3 引擎的拒收規則（任一不符就整檔拒收，什麼都不寫入，並記錄拒收事件）

沿用共識檔的 V-01（同 ID 重複匯入：內容相同略過、不同拒收）、V-02、V-03、V-04、V-05、V-06、V-23；不再適用的有 V-07／V-13 的「整數」要求（改為範圍內的數字）、V-18 中立確認（沒有共識會議）。新增：

| 代號 | 規則 |
|---|---|
| V-30 | 獨立評分檔只回應 `rating_mode = independent_mean_v1` 的待評清單 |
| V-31 | `approved_score` 必須等於 `sum_valid / n_valid`；`sum_valid` 在可能範圍內；min／max 夾住平均；標準差存在性與 0 的條件 |
| V-32 | `approved` 的有效人數須 ≥ `min_valid_responses`；未達放行條件的項目不得帶 `approved_score`，也不得填補 |
| V-33 | 三種人數相加＝`n_expected`；`individual_ratings` 與統計量逐項相符；評分者代碼集合與 `aggregation.rater_codes` 相同 |
| V-34 | 缺漏／無法判斷的項目沒有評分值（不得為 0） |
| V-35 | 檔內放行政策必須等於 run 登記的政策；FORMAL 的政策必須為 `RESEARCHER_APPROVED` 且有 `approval_ref` |
| V-36 | 核准區塊若寫 `approved`，必須同時有核准者與時間（寫一半會被拒）；沒有核准區塊內容也可以，匯入者的匯入即核准。匯入時必須署名匯入者 |

另外：已核准的分數**永不更改**；要改只能經由新的項目文字版本重新評分。

### 5.4 補評回合（引擎實測，2026-12-12）

- 某項目有效評分不足（`insufficient_responses`）時，引擎把它留在等待狀態，並產生**新的待評清單（新的 `exchange_id` 與雜湊）**，只列尚缺的項目；匿名版本 ID 不變。補評檔必須回應**最新**的待評清單。
- **Step 10 的清單以整個 DR 為單位**（三個構面一起）。若只有一個構面不足，補評檔仍要涵蓋該 DR 的三個構面：已核准的兩個構面必須**原樣重送（分數與統計量完全相同）**，只補缺的那一格。已核准的分數永不更改，內容不同會整檔被拒（V-01 與「核准分數不得更改」）。
- 同一份檔案（內容完全相同）重複匯入會被略過，不產生新紀錄；同一個 `exchange_id` 但內容不同會被拒。**引擎不會自動改採「最新版」。** 若研究者發現送錯了檔案版本：告知開發端（Claude），留下紀錄，走明確的更正步驟，更正完成後才做後續分數計算。更正步驟目前是人工流程；已核准的分數永不更改，因此已匯入的錯誤版本不能被新檔直接覆蓋。
- 補評的處理（研究者已決定）：只請缺漏的參與者補缺漏的項目。**不設期限天數**：研究者會盡快聯絡缺漏的參與者；補齊前系統持續等待。只有研究者自己決定停止時，才保存部分成果（partial），不公布名次，也不降低最少筆數。網站端應把每一題設為必填，以免缺漏。

## 6. 放行條件與分歧：研究者政策，引擎不自訂

| 政策 | 目前狀態 | 引擎行為 |
|---|---|---|
| 每項最少有效評分數 | 提案：**5**（`PROPOSED_PENDING_RESEARCHER_APPROVAL`），尚待研究者核准 | DEVELOPMENT 可用提案值並標示；FORMAL 拒絕任何非 `RESEARCHER_APPROVED` 的政策 |
| 分歧門檻（SD、全距） | **未定義** | 只記錄與回報 SD、全距、人數；不設旗標。研究者在設定 `rating_release_policy.disagreement_criteria` 提供門檻後才設旗標 |
| 未達放行條件時的追蹤程序 | **未定義** | 維持既有阻擋：該項目留在 `waiting_user_rating`，run 暫停等待；下一份待評清單只列尚缺的項目 |

run 設定（`experiment_config`）新增：

```json
"rating_input_mode": "independent_mean_v1",
"rating_release_policy": {"min_valid_responses": 5, "expected_raters": 5,
                          "status": "RESEARCHER_APPROVED", "approval_ref": "<研究者決定編號>",
                          "disagreement_criteria": null}
```

## 7. X05：最終成果（引擎 → 網站）

獨立評分 run 的 X05 為 `R3-ext-0.4-draft`（其餘 run 仍為 0.3）。**加寬、不破壞舊欄位**：

- `needs[].importance`、`requirements[].soc_ratings.*`：由整數改為範圍內的數字（可為小數）。
- `needs[].importance_aggregation`、`requirements[].soc_aggregation.<構面>`：`{rating_mode, score_exact（如 "18/5"）, sum_valid, n_valid, n_missing, n_unable_to_judge, n_expected, sd_sample, min, max, source_exchange_id}`。
- `r3_audit.rating_records[]`：新增 `approved_score`、`score_source`、`aggregation`；`rating_status` 加 `approved`、`insufficient_responses`；`consensus_score` 為 `null`。
- 完整性摘要 `integrity.recompute_digest`、V-11 重算規則不變（`h_raw`、`s_weighted` 為浮點數，`%.12f` 文字化）。
- 檔案與介面文字一律稱「獨立評分的算術平均」，**不稱共識**。

## 8. 網站端的責任

1. 同一批五位參與者為 A、B1 兩組匿名版本各自獨立評分；不揭露條件；呈現順序隨機並寫入 `presentation`。
2. 計算並保存：算術平均、樣本標準差（n−1）、有效／缺漏數、最小最大、逐人評分紀錄；缺漏與無法判斷各自有狀態。
3. 評分量表不變：Step 5 為 1–5 整數，Step 10 為 1–7 整數，沿用既有錨點。
4. 不在平均前取整；`approved_score` 以 JSON 數字輸出，並附 `sum_valid` 與 `n_valid`。
5. 只輸出已達放行條件的彙整；未達放行條件的項目不得帶分數。網站不需要核准按鈕（匯入即核准）；每一題設為必填，確保每題有數值。
6. 每份檔案只對應一個 run；以 `responds_to.file_sha256` 綁定它回應的待評清單。
7. 檔案不含姓名；評分者只用假名代碼。
8. **不得**產生、推薦或替代任何評分；不得把平均稱為共識。

## 9. 驗證與範例

- 引擎驗證：匯入時自動執行 §5.3 全部規則；X05 以 `rx.x05_problems`／`rx.recompute_problems` 檢查。
- 合成範例（DEVELOPMENT，SIMULATED，**不是研究結果**）：`docs/r3_rating_contract_v04/{A_complete,B1_complete}/`，各含 X01、X02A、X03、X04A、X05；`negative/` 有 10 份各違反一條規則的 X02A，`validation.json` 記錄引擎對每份的拒收訊息；`SHA256SUMS.txt` 為檔案雜湊。重新產生：`python tools/r3_rating_contract_samples.py`（每次重產，run_id 與雜湊會不同）。
- 範例的 `approval.approved_by` 為 `SIMULATED_PARTICIPANT_RATINGS (development generator; not a person, not an approval)`，`contains_simulated` 為 `true`；真實檔案兩者都不會是這樣。

## 10. 相容性與尚待研究者核准

- 0.2 共識檔與舊 run、歷史紀錄完全不變。
- 草案狀態：凍結（去掉 `-draft`）前需兩端驗收並由研究者核准；凍結前 FORMAL 匯入仍會因 FORMAL 規則（V-35 政策核准）被擋，這是設計。
- 待研究者核准：最少有效評分數的最終值、分歧門檻、未達放行條件時的追蹤程序、評分者同一性（A 與 B1 同一批）的核對方式。

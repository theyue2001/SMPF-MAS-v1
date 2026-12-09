# 手工編輯 X02／X04 共識檔指引（選項 a）｜2026-12-09

研究者決定：網站延後，Step 5／Step 10 的共識回覆檔由研究者手工編輯（對話中以「a」選定；對話委派轉錄，非本人終端機輸入）。準備文件，不是授權；DEVELOPMENT、`allow_formal_run=false` 未動。**本文只提供格式與步驟，不含任何分數；分數只能來自真實目標使用者的共識。**

## 1. 通則
1. 一律從引擎匯出的待評清單出發，在 `<run>/exchange/` 取得 X01（Step 5）或 X03（Step 10）和同名 `.sha256`。不要憑空寫 `need_id`、`item_hash`、`item_version`；逐項照抄清單。
2. 回覆檔放在 run 資料夾以外（例如研究者保管資料夾），不要放進套件。匯入由研究者本人在套件外執行（見手冊 §2）。
3. 每個項目一格（UR）／三格（DR 的三個構面）；清單上的每一格恰好一筆（V-05）。
4. 整數：UR 1–5、SOC 1–7；不得 3.0、3.5、0、字串。尚無共識的格子：`consensus_score: null`、`rating_status: "waiting_user_rating"`、`confirmed_by: null`、`confirmed_at: null`（部分匯入，run 繼續等）。
5. 已確認的格子不可改成別的分數；要改只能經新的項目文字版本重評。
6. 不填任何「AI 建議分」，不填平均分來源；`score_source` 固定 `user_consensus`。

## 2. 頂層欄位（兩種檔案共通）
| 欄位 | 值 |
|---|---|
| `schema_id` | `smpf-r3-exchange` |
| `schema_version` | `R3-ext-0.2-draft` |
| `exchange_type` | Step 5：`ur_consensus_ratings`；Step 10：`soc_consensus_ratings` |
| `exchange_id` | 自訂、6–128 字元、`[A-Za-z0-9._-]`、須在該 run 內唯一（建議含 run 編號、step、序號） |
| `case_id`、`run_id`、`condition`、`anonymous_version_id`、`hash_conventions` | **照抄待評清單**（`condition` 為 `A` 或 `B1`；不得跨組、跨 run） |
| `evaluation_mode` | `FORMAL`（待評清單同為 FORMAL） |
| `contains_simulated` | `false` |
| `created_at` | ISO 時間，如 `2026-12-09T23:10:00+08:00` |
| `step` | `5` 或 `10` |
| `responds_to` | `exchange_id` 與 `exchange_type` 照抄 X01／X03；`file_sha256` 為 X01／X03 檔案位元組的 SHA-256（`shasum -a 256 <檔>`，須等於同名 `.sha256`） |
| `rater_group_id` | 同一批評分者的穩定代號（真實分組，不含姓名）；A 與 B1 若同一批人，兩份用同一代號 |
| `presentation` | 見 §3（FORMAL 必填） |
| `note` | 如實寫「研究者手工編輯，來源非評估網站；`source_versions.system` 為 schema 佔位值；共識分來自目標使用者討論，由研究者填入確認」 |
| `source_versions` | `system` = `evaluation_website`、`system_version` = `manual-by-researcher-no-website-20261209`（見 §4） |

## 3. `presentation`（V-23；必須是真實場次的紀錄）
`session_id`、`position_in_session`（1 或 2；該場次先評哪一版）、`order_scheme_id`、`version_order_draw`（A／B1 版本呈現順序如何抽定）、`item_order`（實際呈現給評分者的項目順序，**須恰好列出清單上全部項目 ID**）、`item_order_seed`（抽順序用的種子或「人工排序」說明）。這些必須如實反映評分當下做法；開發端不替你編造。

## 4. `source_versions` 的值（研究者已決定）
schema 只允許 `system` ∈ {`smpf_mas_engine`, `evaluation_website`, `independent_ai_review`}，沒有「研究者手工」這一值；引擎只做 schema 檢查，不看這個值。**研究者決定：`system` 填 `evaluation_website`**（對話委派轉錄，2026-12-09）。這個值只是 schema 的佔位，實際上評估網站延後、並未使用。為避免誤導讀者：
- `system_version` 一律填 `manual-by-researcher-no-website-20261209`（不得填成網站版本號）。
- `note` 必須明寫「研究者手工編輯，來源非評估網站；`source_versions.system` 為 schema 佔位值」。
- `commit`、各 sha 填 `null`。
- 之後登錄檔與任何報告引用這些檔案時，也要同樣註明。

## 5. 記錄列（`records`）
### Step 5（X02，每個 UR 一筆）
```json
{
  "need_id": "<照抄 X01>",
  "item_version": "<照抄 X01>",
  "item_hash": "<照抄 X01，64 位小寫十六進位>",
  "consensus_score": <1–5 的整數；未達共識為 null>,
  "score_source": "user_consensus",
  "rating_status": "confirmed",
  "confirmed_by": "<研究者ID，與 --imported-by 一致或註明確認者>",
  "confirmed_at": "<ISO 時間>",
  "neutral_confirmation": null,
  "rebound_from_item_hash": null
}
```
### Step 10（X04，每個 DR × 三構面各一筆）
同上，但 `need_id` 換成 `requirement_id`，另加 `"dimension"`：`comprehensibility`、`manageability`、`meaningfulness` 各一筆；`consensus_score` 為 1–7 整數。（欄位集合以 `r3x04_soc_consensus_ratings.schema.json` 為準。）

特殊列：
- 清單標為 `format_only_rebind` 的項目：`consensus_score` 等於原確認分，`rebound_from_item_hash` 填舊雜湊（V-19）。
- 中立確認（R09-NEUTRAL-v1）若有發生：`neutral_confirmation` 須填模板 ID／雜湊、原分、最終分、結果與展示的 Evidence ID（V-18）；沒有就維持 `null`。

## 6. 送進引擎前的自我檢查（唯讀）
1. `shasum -a 256 <X01/X03>` 與 `.sha256` 相符，並等於 `responds_to.file_sha256`。
2. `python3 -c "import json;json.load(open('<回覆檔>'))"`，確認是合法 JSON。
3. 對照 schema（`smpf_mas/schemas/r3x02_*.schema.json`／`r3x04_*.schema.json`）：欄位名稱、整數、範圍。
4. 數筆數：X02 = UR 數；X04 = DR 數 × 3。
5. 正式匯入（研究者本人，套件外）：`python -m smpf_mas consensus-import <run> <回覆檔> --imported-by <研究者ID>`。被拒時什麼都不寫入，只留拒收紀錄；依拒收代號（V-xx）改正後重送。

## 7. 不要做
- 不要用 `consensus-simulate`（正式一律拒絕）；不要用 AI 候選分或個人平均。
- 不要把真實訪談原文、參與者姓名貼進回覆檔、note 或對話。
- 不要在匯入後再手改已匯入的原始檔（引擎保存的是原始位元組）。

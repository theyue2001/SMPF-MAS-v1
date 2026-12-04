# R3-ext-0.3-draft：排名紀錄雙軌驗證（O-P3-03）與 X05 交換格式升級——引擎端實作說明

2026-12-04｜DEVELOPMENT｜`allow_formal_run=false`｜分支 `dev/r3-impl-ranking`（自 `bf22ff5`）｜引擎版本字串由整合者統一升版（本分支不改 `ENGINE_VERSION`）
依據：研究者指示（逐字檔 `DIRECTIONS_VERBATIM.txt` §3、§6）、規格 S4（`O-P3-03_雙軌排名驗證與隔離_最終核准規格`）。網站端說明在網站 repo 的 `docs/R3_EXT_0_3_QUARANTINE.md`（分支 `dev/r3-ext-0.3`）。

**沒有改的：** QFD Min–Max、SOC (x−1)/6、Step 12 乘法式、Step 13 加權加法、五組敏感度、競賽名次與容差、權重轉換、排序政策、代理權限、v3 規則內容與代碼。引擎只多讀、多驗證它自己已經算出的數字。

## 1. 引擎做了什麼

| 項目 | 內容 | 位置 |
|---|---|---|
| 交換格式 `R3-ext-0.3-draft` | 新寫的 X05 為 `schema_version: R3-ext-0.3-draft`；引擎的 X05 schema 同時接受 `R3-ext-0.2-draft` 與 `R3-ext-0.3-draft`（`enum`）。X01–X04 不變（仍是 ext-0.2；它們沒有新欄位） | `smpf_mas/r3_export.py`、`schemas/r3x05_sealed_results.schema.json` |
| `integrity.recompute_digest`（S4 Q-2） | `SMPF-RECOMPUTE-DIGEST-1`：對每個 DR 的 h、Q、S、M、P、三種名次與五組敏感度（α、P、名次）取 SHA-256；規範化文字（每個 DR 一行、`%.12f`、依 requirement_id 與 α 排序、`null` 明示），**不是 JSON**，所以網站的 PHP 可逐位元組算出同一個值 | `smpf_mas/x05_integrity.py` |
| 程式規則 V-11b | ext-0.3 檔必須有 `integrity`，且檔內數值仍雜湊成該摘要；ext-0.2 檔沒有此欄位，不以它判斷（相容）。它分辨「封存後數值被改」與「網站重算與引擎不同」，**不是簽章**（改數值的人可以一併改摘要，所以才有 x05-verify-log） | `x05_integrity.digest_problems`、`x05_problems` |
| complete 檔「略過重算」改為錯誤（Q-3） | complete 但 h、Q、S、M、P 或名次為 null、或沒有分數列：`recompute_problems` 回 `V11_RECOMPUTE_SKIPPED` 錯誤，`seal()` 拒收 | `x05_integrity.skipped_recompute_problems` |
| `x05-verify-log`（Q-5） | 唯讀：run 日誌雜湊鏈、該 `exchange_id` 的 `r3_x05_sealed` 事件之 `output_hash` 對檔案實際 sha256。不寫 run、不寫檔；任何不符退出碼 1。抓得到「連 h、Q、摘要一併改過、V-11 重算也一致」的竄改 | `x05_integrity.verify_log`、CLI `python -m smpf_mas x05-verify-log <run_dir> <x05檔>` |
| SOC 權重「僅開發用核准」 | `soc_weights_approval.parameter_status` 新值 `development_only`；X05 `weights.soc_weights_status` 新值 **`approved_development_only`**（研究者簽署且紀錄自己標 development_only）；未標記的研究者核准仍是 `approved`，非研究者角色仍是 `development_test`。FORMAL：X05 規則 V-10 拒收、FORMAL 設定檢查拒收（`workflow._check_formal_config`、`rules_r3.config_problems`）。活頁簿「排序政策」與 PDF「R3｜發布狀態與排序政策」都有「SOC 權重核准性質」一列：「僅開發用核准（…不是正式核准，不代表三構面同等重要的實證主張）」 | `r3_export.soc_weights_status`、`schemas/weight_approval.schema.json`、`exports/xlsx_r3.py`、`exports/pdf_r3.py` |
| 網站 schema 同步工具 | 引擎與網站的 X05 schema 是**同一份檔**（升級前逐位元相同）；`tools/sync_x05_schema_to_web.py` 比對／複製並更新網站 `SHA256SUMS.txt`。整合者合併 O-P3-02 的 schema 變更後要跑一次 | `tools/sync_x05_schema_to_web.py` |

新增的 X05 欄位與值：`schema_version = R3-ext-0.3-draft`、`integrity{recompute_digest, digest_method}`、`weights.soc_weights_status = approved_development_only`。網站 schema 另外為 O-P3-02 預留 `release.mandatory_reviews[].history / cleared_blocks / confirmed_blocks / record_kind_counts`（引擎端由重審那條線實作）。

## 2. 測試（`tests/test_r3_ext03_ranking.py`，合成案例、腳本代理；不是真實代理、不是真人審查）

| 測試 | 內容 |
|---|---|
| 摘要規範化（S4 測試 18） | 同輸入、不同欄位順序／鍵順序／敏感度順序 → 同摘要；任一公布數值、名次或 null 的差異都改變摘要；純 `%.12f` 文字 |
| 新 X05 | 為 ext-0.3、`integrity` 與檔內數值相符、`x05_problems + recompute_problems = []`、通過 schema |
| 竄改（測試 19） | 只改數值不改摘要 → V-11b `DIGEST_MISMATCH`；摘要也一併重算 → 鎖定模組重算仍擋 V-11；兩者都使 `seal()` 拒收，沒有留下任何封存檔 |
| 相容 | ext-0.3 缺 `integrity` → 錯誤；移除 `integrity` 並標 ext-0.2 → 仍通過；未知版本、未知 `digest_method` → 錯誤 |
| Q-3 | complete 檔某個 Q 為 null 或沒有分數列 → `V11_RECOMPUTE_SKIPPED`；partial 檔不判 |
| `x05-verify-log`（測試 20） | 相符 → verified；換成位元組不同的檔 → failed（sha256 不符）；沒封存過的 exchange_id → failed；日誌鏈被改（在 run 複本） → failed；原 run 目錄與封存檔雜湊前後相同（唯讀）；缺檔不丟例外；CLI 退出碼 0／1 |
| 僅開發用權重 | `approved_development_only` 於 X05、活頁簿、PDF；FORMAL 的 X05 與 FORMAL 設定都拒收；舊行為（`approved`、`development_test`、`missing`）不變 |
| 網站 schema（唯讀，本機網站 repo 存在時） | 網站 schema 接受引擎新寫的 ext-0.3 X05（含 development-only 狀態）、接受 O-P3-02 的歷程欄位、拒收缺 `record_kind` 的紀錄、舊形狀仍通過；`SMPF_WEB_SCHEMA_SYNC=1` 時另比對兩份 schema 是否相同 |

## 3. 限制與風險

- 摘要是一致性檢查，不是簽章；正式評估前的完整性靠 `x05-verify-log` 與前置條件（S4 §5）。
- 引擎與網站對同一份 X05 的重算本來就用不同程式（容差 1e-12 對 1e-9）；網站的 `V11_RECOMPUTE_MISMATCH` 在摘要一致時只代表「兩個實作不同」，不是竄改。
- 整合風險：本分支改了 X05 schema 的三處（`schema_version`、`soc_weights_status`、新 `integrity`）；O-P3-02 那條線改 `mandatory_reviews` 項目，兩者位置不重疊，但同一個檔，合併後必須跑 `tools/sync_x05_schema_to_web.py`；`ENGINE_VERSION`、交換格式版本的對外文件（`docs/r3_exchange_samples/`）由整合者統一處理。
- 腳本化驗證：沒有真實代理，沒有真人審查。

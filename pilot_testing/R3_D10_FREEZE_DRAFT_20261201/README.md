# D10 凍結草稿｜開發套件預演（2026-12-01）

DEVELOPMENT｜引擎 0.24.0（commit `10b6a25`，工作樹乾淨）｜**不是凍結，也不是簽核**

## 目的

D10 規定，系統在補測、13 項前置檢核和資料串接都完成之後才凍結。凍結時要有：
- 實際的程式與網站版本；
- manifest；
- 兩包 ZIP 的雜湊；
- 驗收結果；
- 研究者簽核。

正式啟動還要另外授權。前置檢核也明文禁止自動簽核。

引擎 0.24.0 的 `freeze-draft` 只準備研究者要簽的內容：
- 檢查 A／B1 套件對（verify-pair）；
- 每包產生一個可重現的 ZIP：只收 manifest 列出的檔案，依路徑排序，時間與權限固定，不含 `runs/`；
- 記錄每個 ZIP 的 SHA-256，以及不受壓縮程式影響的內容摘要；
- 記錄引擎 commit、版本、公式雜湊和 R3 規則文字雜湊；
- 列出 13 項檢核：每項附規格條文和開發端的工程證據（`docs/r3_acceptance/prereq_engineering_evidence.json`），**研究者欄位全部留空**。

草稿的狀態永遠是 `DRAFT_UNSIGNED` 或 `REFUSED`，`frozen` 和 `formal_start_authorized` 永遠是 false。簽核和凍結本身由研究者執行，引擎沒有這一步。

## 這次做了什麼

1. 在乾淨的 commit `10b6a25` 上，用合成案例 `SYN_R3_LAUNDRY_CC` 建一對新的開發套件 `ISO-DEV-20261201-D10DRAFT`（建置紀錄：`BUILD_RECORD_ISO-DEV-20261201-D10DRAFT.json`）。這對套件沒有跑過任何 run。
2. 對同一對套件執行兩次 `freeze-draft`（`draft_run1/`、`draft_run2/`）。

## 結果

| 項目 | 結果 |
|---|---|
| 狀態 | `DRAFT_UNSIGNED`；frozen false；formal_start_authorized false |
| 可重現 | 兩次的 ZIP SHA-256 與內容摘要完全相同。A：`a34a18fb…`，B1：`51a001d5…`（完整值見各自的 `SHA256SUMS.txt`） |
| 引擎來源 | commit `10b6a25`，沒有未提交的變更；套件也建自同一個 commit |
| verify-pair | `UNCONFIRMED`。不是 pass 的檢查有：模型身分（Claude Code 不回報實際模型，記為 unknown）、兩包都還沒有代理紀錄、資源上限待核定、同時執行未通過（T16）、正式狀態 |
| 13 項 | 工程證據 13 項都有；研究者狀態、證據、受測版本、日期、覆核人全部留空 |
| 不能凍結的原因（草稿自己列出） | 13 項沒有研究者簽核；verify-pair 是 UNCONFIRMED；這兩包是開發套件 |

ZIP 本身沒有放進版本庫：每個約 2.7 MB，可以從 commit 重建。它們存放在 `~/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261201-D10DRAFT/freeze_draft_zips/`，雜湊與 `SHA256SUMS.txt` 已核對一致。

## 正式凍結前還缺的

- 正式套件：需要先選定正式案例（D09）；
- 網站版本與資料串接驗收（第 10 項）；
- 13 項逐項由研究者簽核；
- 凍結本身與正式啟動授權。

## 重現

```
python -m smpf_mas isolation build --case tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_CC.json \
  --config configs/synthetic_r3_engineering_test.json --model-id claude-sonnet-5-5 --build-id <新 ID>
python -m smpf_mas freeze-draft --package-a <A 套件> --package-b <B1 套件> --out <新資料夾> \
  --evidence docs/r3_acceptance/prereq_engineering_evidence.json
```

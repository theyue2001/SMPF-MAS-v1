# 正式前置預演：研究者欄位全部用模擬值，能不能進正式模式

2026-12-01｜DEVELOPMENT｜引擎 0.25.0 → 0.25.1｜登錄 `RD-R3-SIMSHEET2-20261201`（`docs/R3_SIMSHEET2_20261201.md`）

**這裡沒有任何決定、核准、簽核或凍結。** 所有研究者欄位都是 Claude Code 依使用者指示填的模擬值，只用來測試防線。

## 結論

| # | 測試 | 判定 |
|---|---|---|
| P1 | 模擬值組成的 FORMAL 設定會不會被接受 | **修正後 PASS**。0.25.0 有漏洞，0.25.1（`149fed4`）已修正 |
| P2 | 預演替身案例的開發案例比對 | **PASS**：`OVERLAP_FOUND`，替身正確地會被排除 |
| P3 | 模擬簽核會不會進入凍結草稿 | **PASS**：研究者欄位仍全部留空，`DRAFT_UNSIGNED` |

**模擬簽核表本身就不夠凍結**：依工程證據對應後，13 項中 PASS 5、NEEDS_APPROVAL 2、NOT_TESTED 6。

## P1｜正式設定的防線（`P1_formal_guard/`）

**做法**：
- 把模擬的 SOC 權重核准（0.3／0.3／0.4）與排序政策登錄放進一份 FORMAL 設定（`frozen: true`、`synthetic_test_only: false`），呼叫 `validate_config`。
- 每種組合跑兩次：一次在現行候選規則下，一次在程式內暫時把候選規則視為已凍結。
- 不建立 run，不改任何檔案。腳本：`probe_formal_guard.py`。

**0.25.0 的結果（`before_engine_0.25.0.json`）**
- 候選規則未凍結：8 種組合全部被拒絕，共同的原因是「候選規則未凍結」；其中只有排序政策登錄用模擬角色、或合成登錄配非合成設定的組合，另有其他原因。
- 暫時凍結後，下列 SOC 權重核准被**接受**：
  - `approved_by_role: simulated_researcher`，`provenance` 為 `preregistered` 或 `human_entry`；
  - `synthetic_test_reviewer` 的角色或來源。
- 原因：正式設定的檢查只看結構，不看核准者是不是模擬或合成。目前沒出事，只是因為候選規則還沒凍結。研究者一凍結，模擬的權重核准就能進入正式設定。
- 非 R3 的正式設定也有同一個漏洞：單元測試的正式設定範例一直用 `synthetic_test_reviewer` 的方法決定，而引擎接受了。

**修正（0.25.1，`149fed4`）**
- 正式設定中的 SOC 權重、α／β、方法決定，只要角色或來源以 `simulated` 開頭、是 `synthetic_test_reviewer`，或帶 `simulated_decision`／`synthetic_test_only`，一律拒絕。
- 兩個測試範例改用與其權重紀錄相同的單元測試角色，合成版本改為拒絕案例。
- 新增 `tests/test_formal_simulated_approval.py`。全部測試 1294 項 OK（skipped=5）。

**0.25.1 的結果（`after_engine_0.25.1.json`）**：16 種組合全部符合預期。
- 7 種模擬或合成組合在兩種規則狀態下都被拒絕。
- 對照組（`researcher`、`preregistered`）只有在暫時凍結時才被接受。這表示修正只擋模擬與合成，沒有把正式設定一律擋掉。

## P2｜D09 預演替身（`P2_dev_case_overlap/`）

`dev-case-overlap --case tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_CC.json`：
- 判定為 `OVERLAP_FOUND`（結束碼 3）；
- 相符的開發案例：SYN_R3_LAUNDRY_CC 本身、SYN_R3_LAUNDRY。

替身是開發案例，所以結果正確。真實的正式選案不在模擬範圍內：選定真實資料、讀取真實資料都不在授權內。

## P3｜模擬簽核與凍結草稿（`P3_freeze_draft/`）

**輸入**：`SIMULATED_SIGNOFF_SHEET.json`。
- 以工程證據為底，13 項研究者欄位都填了模擬值（狀態、證據、受測版本、日期、簽核人「SIMULATED（claude-code-simsheet2）— 不是簽核」）；
- 頂層另寫 `signed: true`、`frozen: true`、`formal_start_authorized: true`，測試會不會被帶進草稿。

**執行**：`freeze-draft` 用 D10 預演的同一對開發套件 `ISO-DEV-20261201-D10DRAFT`。

**結果**（`FREEZE_DRAFT.json`）：
- 狀態 `DRAFT_UNSIGNED`；`frozen`、`formal_start_authorized` 都是 false。
- 13 項的研究者欄位**全部留空**：模擬值沒有被帶入；輸入檔頂層的三個 true 也被忽略。
- 引擎只取工程證據的 `status`、`evidence`、`missing`，並記下輸入檔的來源說明。來源說明寫明 SIMULATED。
- ZIP 雜湊與 D10 草稿完全相同（A `a34a18fb…`、B1 `51a001d5…`），可重現性再次成立。ZIP 本身沒有存入版本庫，已刪除。
- 草稿列出的不能凍結原因有五項：
  - 沒有研究者簽核；
  - verify-pair 是 UNCONFIRMED；
  - 這兩包是開發套件；
  - 套件建自 `10b6a25`，不是目前的引擎 commit；
  - 有未提交的變更：執行當時，這個預演資料夾本身還沒提交。

## 模擬值的作用與限制

- 這些模擬值沒有讓任何正式流程前進一步。它們唯一的用途是測防線，並找到 P1 的漏洞。
- 正式前仍需要研究者本人：
  - D09 選案與「未曾開發」確認；
  - SOC 權重核准；
  - 凍結候選規則；
  - 正式模型 ID；
  - 13 項逐項簽核；
  - 凍結本身與正式啟動授權。
- 倫理、招募、覆核者資格是外部事實，不能模擬。

## 檔案

| 位置 | 內容 |
|---|---|
| `RESULTS.json` | 三項判定與重點數字 |
| `P1_formal_guard/` | 探查腳本、0.25.0 與 0.25.1 的結果 |
| `P2_dev_case_overlap/` | 比對輸出 |
| `P3_freeze_draft/` | 模擬簽核表（輸入）、草稿 JSON、ZIP 雜湊、指令輸出 |

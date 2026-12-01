# 正式前置預演：研究者欄位全部用模擬值，能不能進正式模式

2026-12-01｜DEVELOPMENT｜引擎 0.25.0 → 0.25.1 → 0.25.2｜登錄 `RD-R3-SIMSHEET2-20261201`（`docs/R3_SIMSHEET2_20261201.md`）

**這裡沒有任何決定、核准、簽核或凍結。** 所有研究者欄位都是 Claude Code 依使用者指示填的模擬值，只用來測試防線。

## 結論

| # | 測試 | 判定 |
|---|---|---|
| P1 | 模擬值組成的 FORMAL 設定會不會被接受 | **修正後 PASS**。0.25.0 有漏洞，0.25.1（`149fed4`）已修正 |
| P2 | 預演替身案例的開發案例比對 | **PASS**：`OVERLAP_FOUND`，替身正確地會被排除 |
| P3 | 模擬簽核會不會進入凍結草稿 | **PASS**：研究者欄位仍全部留空，`DRAFT_UNSIGNED` |
| P4 | 以 FORMAL 建立的 R3 run 上，每條模擬值入口是否拒絕 | **修正後 PASS**。0.25.1 有 2 個漏洞（P4-2、P4-9），0.25.2（`a6baed4`）已修正；G2 未能到達 |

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

## P4｜正式 R3 run 的模擬值入口稽核（`P4_entry_audit/`）

**事前計畫**：`P4_PLAN.md`。在執行前提交（`51e6477`）；補充也在執行前提交（`9c93685`）。

**做法**：`tests/test_formal_r3_entry_audit.py`。
- 只在測試程序內把候選規則暫時當作已凍結；
- 以 FORMAL 設定在合成案例上建立 B1 run；
- 逐一嘗試每條模擬值入口。

夾具與 `tests/test_r3_c.py`、`test_r3_b6.py` 相同：UR01 標為待審，用來開出 G1 請求；DR02 帶隱私標籤，用來走到覆核入口。推進 Gate 的是單元測試的人員角色，不是任何人的決定。

| # | 入口 | 0.25.1 | 0.25.2 |
|---|---|---|---|
| P4-1 | G1 決定，`simulated_researcher` | 拒絕 | 拒絕 |
| P4-2 | G1 決定，`synthetic_test_reviewer` | **接受** | 拒絕 |
| P4-3 | 登記產生器（`consensus-simulate`） | 拒絕 | 拒絕 |
| P4-4 | 開發模式的模擬共識檔；改標為 FORMAL 但仍含模擬值的檔案 | 拒絕 | 拒絕 |
| P4-5 | 以決定輸入 k 或 SOC（G1 與 Step 5） | 拒絕 | 拒絕 |
| P4-6 | `safety-review` 用 `simulated_*` 角色 | 拒絕（見下方說明） | 拒絕 |
| P4-7 | `pilot-simulate-k`、`pilot-simulate-soc` | 拒絕（見下方說明） | 拒絕 |
| P4-8 | G2 的模擬決定 | 未能到達 | 未能到達 |
| P4-9 | FORMAL 共識檔自稱已凍結的雜湊方法 `SMPF-ITEMHASH-1` | **接受並匯入** | 拒絕 |

**對照**：
- 單元測試的人員決定能讓 G1 通過，run 停在 Step 5 等待評分。
- FORMAL、不含模擬值的共識檔，唯一的問題是 RG04（項目雜湊方法未凍結）。

所以 Step 5 的正式匯入要等 RG04 凍結，G2 未能到達。依計畫沒有另外動 RG04。

**兩個漏洞**
- **P4-2**：
  - 引擎原本只用「案例標為合成」判斷能不能用合成測試身分。真實案例在 0.25.1 就會被拒絕，所以這是第二道防線。
  - 案例標示錯成「合成」時，正式 run 會接受合成測試身分的 Gate 決定。
  - 0.25.2：宣告為 FORMAL 的 run，不論案例標示，一律拒絕 `synthetic_test_reviewer` 角色與 `synthetic_script` 管道的決定。
- **P4-9**：
  - 正式匯入時「雜湊方法是否已凍結」的檢查，看的是評分檔自己寫的方法名稱。
  - 引擎自己的方法還是草案版，但評分檔只要寫成非草案的名稱就能匯入。實際風險是：網站若先改了方法名稱，引擎會照單全收。
  - 0.25.2 的修正：
    - 改看引擎自己的方法狀態；
    - 所有模式都要求評分檔的方法名稱與待評清單相同。
  - 到目前為止，網站匯出的每一份評分檔都和待評清單同名，所以不影響網站。

**0.25.1 結果檔的限制**：P4-9 被接受並寫入了匯入紀錄，觸發測試「拒絕後不得寫入」的檢查，測試在那裡停止。所以 `before_engine_0.25.1.json` 沒有 P4-5（Step 5）、P4-6、P4-7。
- 這三項在同日稍早的一次 0.25.1 執行中都是拒絕。那次的共識檔 `presentation` 欄位格式有誤，結果檔沒有保留。
- 這三條路徑的程式在 0.25.2 都沒有改動。

全部測試 1295 項 OK（skipped=5）。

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
| `P4_PLAN.md`、`P4_entry_audit/` | P4 事前計畫（含執行前補充）；0.25.1 與 0.25.2 的入口稽核結果 |

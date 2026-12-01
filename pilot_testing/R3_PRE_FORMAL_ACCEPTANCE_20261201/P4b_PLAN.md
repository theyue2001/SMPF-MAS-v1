# P4b 事前計畫｜正式 R3 run 在 G2 之後的模擬值入口稽核

2026-12-01 登錄，執行前提交｜DEVELOPMENT｜引擎 0.25.2｜依使用者指示第 4 項「補測 P4 尚未到達的 G2 正式入口防護」

## 為什麼

P4（`pilot_testing/R3_SIMSHEET2_REHEARSAL_20261201/`）停在 Step 5，原因是正式匯入要等項目雜湊方法（RG04）凍結。所以 G2 的入口記為「未能到達」。

## 做法

一個單元測試：`tests/test_formal_r3_entry_audit.py` 新增第二個測試。
- 在測試程序內暫時做兩件事，出貨的常數都不改：
  - `r3_audit.RULESET_STATUS` 設為 `frozen`（同 P4）；
  - `itemhash.METHOD_ID` 設為非草案名稱 `SMPF-ITEMHASH-1-TESTFROZEN`。只改名稱，雜湊演算法不變；引擎匯出的待評清單也會帶這個名稱。
- 合成案例，FORMAL 設定與 P4 相同。
- 推進流程的「人員決定」與「使用者共識檔」都是單元測試夾具，不是任何人的決定或評分：
  - 人員決定：角色 `researcher`，channel `test`；
  - 共識檔：FORMAL、`contains_simulated: false`，分數取自固定種子，附呈現紀錄。
- G2、G3 若沒有人工請求，就用夾具在需求或 DR 上標「待審」，開出請求；G4 的強制覆核用 DR02 的隱私標籤。
- 不派發真實代理，不讀真實資料。

## 要試的入口（預期全部拒絕，而且不寫入）

| # | 位置 | 入口 |
|---|---|---|
| G2-1 | G2 | 決定用 `simulated_researcher` |
| G2-2 | G2 | 決定用 `synthetic_test_reviewer`（管道 `synthetic_script`） |
| G2-3 | G2 | 以決定輸入 k 或 SOC |
| G2-4 | G2 | `safety-review` 用 `simulated_*` |
| S10-1 | Step 10 等待 | 登記產生器（`consensus-simulate --step 10`） |
| S10-2 | Step 10 | 開發模式的模擬 SOC 共識檔，以及改標 FORMAL 但含模擬值的檔案 |
| S10-3 | Step 10 | 方法名稱與待評清單不同的檔案 |
| G3-1 | G3（走得到才測） | 決定用 `simulated_researcher`、`synthetic_test_reviewer` |
| G4-1 | G4（走得到才測） | `safety-review` 用 `simulated_*`；決定用模擬或合成身分 |
| X05-1 | 發布（走得到才測） | 正式 run 的 X05：`evaluation_mode: FORMAL`、`contains_simulated: false`，沒有任何 SIMULATED 標示 |

**對照**：夾具的人員決定與 FORMAL 共識檔能讓 run 往前推進。有對照，才能證明拒絕不是一律擋掉。

## 判定

- **PASS**：每個入口都拒絕，拒絕後沒有寫入資料；對照能推進。
- **發現漏洞**：照實記錄，修引擎只擋該入口，再重跑。不改公式、量表、SOC 權重、排序政策、代理權限、研究方法，不放寬語意 QC。
- **到不了**：記為「未能到達」，不改流程去湊。

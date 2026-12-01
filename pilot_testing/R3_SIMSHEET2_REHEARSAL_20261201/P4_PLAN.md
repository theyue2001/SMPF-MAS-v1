# P4 事前計畫｜正式 R3 run 的模擬值入口稽核

2026-12-01 登錄，執行前提交｜DEVELOPMENT｜引擎 0.25.1｜沿用 `RD-R3-SIMSHEET2-20261201`

## 為什麼

使用者再說「照建議處理下一步」。P1 發現，正式設定的檢查原本只靠「候選規則未凍結」擋住模擬值。

正式模式的其他防線也可能有同樣的情況。原因是 R3 的正式 run 在候選規則凍結前根本建立不起來，所以以下這些拒絕，到目前為止只在函式層級或「在記憶體中把設定改成 FORMAL」的方式測過，從沒在一個真正以 FORMAL 建立的 R3 run 上試過：
- 模擬共識；
- 模擬 Gate 決定；
- 模擬覆核；
- 沙盒補值。

這項稽核不需要任何人做決定，也不改研究規則。

## 做法

一個單元測試（`tests/test_formal_r3_entry_audit.py`），只在測試程序內做：
- 把 `r3_audit.RULESET_STATUS` 暫時設為 `frozen`。出貨的常數不改。
- 用合成案例（與 `tests/test_r3_b4.py` 相同的變體），以 FORMAL 設定建立 B1 run：
  - `frozen: true`、`synthetic_test_only: false`；
  - SOC 權重與排序政策登錄用單元測試的研究者角色。
- 代理答案用測試的合成答案。推進 Gate 用單元測試的人員決定，角色 `researcher`、channel `test`。這只是測試夾具，不是任何人的決定。
- 不派發真實代理，不讀真實資料，不建立任何正式套件。

## 要試的入口（預期全部拒絕，而且不寫入任何資料）

| # | 入口 | 預期 |
|---|---|---|
| P4-1 | G1 決定，`reviewer_role: simulated_researcher` | 拒絕 |
| P4-2 | G1 決定，`reviewer_role: synthetic_test_reviewer` | 拒絕。合成測試身分不是人；0.25.1 已在設定層拒絕同一身分的核准 |
| P4-3 | Step 5 等待時呼叫登記產生器（`consensus-simulate`） | 拒絕 |
| P4-4 | 匯入 DEVELOPMENT 模式產生的模擬共識檔：產生器的檔案，或網站開發模式的匯出（`contains_simulated: true`） | 拒絕 |
| P4-5 | 以決定輸入 k 或 SOC（`importance_records`、`soc_rating_review` 等） | 拒絕 |
| P4-6 | `safety-review` 用 `simulated_*` 角色（附授權原文） | 拒絕 |
| P4-7 | 沙盒補值 `pilot-simulate-k`、`pilot-simulate-soc` 指向這個 run | 拒絕 |
| P4-8 | 若測試能推進到 G2：G2 決定用 `simulated_*` 角色 | 拒絕 |

**對照**：
- 單元測試的研究者決定能讓 G1 通過；
- 一份 FORMAL、`contains_simulated: false` 的共識檔能被匯入。

有對照，才能證明 run 本身能正常運作，拒絕不是一律擋掉。

## 判定

- **PASS**：每個入口都拒絕，拒絕後沒有寫入任何資料；對照組正常。
- **發現漏洞**：任何一個入口被接受，就照實記錄，修引擎只擋該入口，再重跑。不改公式、量表、SOC 權重、排序政策、代理權限，不放寬語意 QC。
- **到不了**：測試推不到某個入口（例如 G2）時，記為「未能到達」，不改流程去湊。

## 補充（執行前，同日提交）

寫測試時讀到 `consensus.validate_response`：正式模式匯入評分檔時，若雜湊方法名稱以 `-draft` 結尾，就拒收（V-06，等 RG04 凍結）。引擎匯出的待評清單用的是 `SMPF-ITEMHASH-1-draft`，所以：

- **對照組調整**：FORMAL、`contains_simulated: false` 的共識檔，現在一定會因 RG04 未凍結被拒。判定改為：這份檔案唯一的問題就是 RG04 這一條，不能有 V-06 模擬、V-23 等其他問題。只把 `RULESET_STATUS` 暫時當作凍結，不另外動 RG04，依原計畫不改流程去湊。
- **P4-8**：G2 到不了，記為「未能到達」。
- **新增 P4-9**：檢查「是否已凍結」看的是匯入檔自己寫的 `hash_conventions.item_hash_method`，不是引擎自己的方法狀態。所以要試一份 FORMAL 共識檔，把方法名稱寫成非草案版（例如 `SMPF-ITEMHASH-1`），項目雜湊本身不變。**預期拒絕**；被接受就是漏洞，照原計畫修正。

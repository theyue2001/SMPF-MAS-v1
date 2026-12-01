# 網站評分檔匯入實跑中的引擎 run（B1，Step 5）

2026-12-01｜DEVELOPMENT｜引擎 0.25.0｜網站 smpf-eval-web `089bc51`（只在本機，測試資料庫 `smpf_eval_test`，程式未修改）｜合成案例 `SYN_R3_LAUNDRY_CC`｜套件 `ISO-DEV-20261201T055407Z-1024`

**判定：PASS**（事前登記的 6 項全部成立；2 項額外檢查都符合預期）。明細見 `RESULTS.json`。

## 為什麼做

上一輪補測（`../README.md`）只用引擎的檢查函式驗證過網站匯出的評分檔（X02），沒有匯入一個真的在等待的引擎 run。網站與引擎之間，這是唯一還沒實跑的一段。

## 怎麼做

事前原則在建立 run 之前就登記並提交（`person_side/DECISION_POLICY.md`，commit `a8f6f78`）。

1. **跑到等待點**：B1 由套件內的協調工作階段實際派發代理，共 4 個工作階段（`sessions/`）。
   - 派發了情境分析、需求結構化（含退回後重做）、語意 QC 與 QFD 轉譯；
   - 工具守門沒有任何拒絕。
2. **G1 的模擬決定**：依事前原則做了 3 次，都是 `simulated_researcher` 的轉錄（`person_side/ACTIONS.jsonl`）。
   - 第一次：UR03「判不出核心」不可豁免，退回一次；代理依登錄判準改判為 not_core，並註明請人工覆核。
   - 第二、三次：只剩可豁免議題，accept，理由列出未解決的限制。
3. **等待評分**：G1 核准後，引擎匯出 Step 5 待評清單（X01，11 項）。QFD 轉譯完成後，run 停在 Step 8，狀態為 `WAITING_USER_RATING`（`snapshots/B1_Step5_waiting`）。
4. **產生評分值**：在 run 內以登記產生器 `consensus-simulate --step 5 --seed 5701` 產生。產生器寫出的檔案**不匯入**，留在 run 內作對照。
5. **網站端**：`../scripts/xt_run_import.php`。
   - 匯入 X01；
   - 開評分場次，評分組代號 `SIMULATED-SEED5701`；
   - 把產生器的值原封不動逐格輸入；
   - 匯出 X02。
6. **匯入引擎**：以 `consensus-import` 匯入**網站匯出的 X02**，再 `advance` 一次。

## 結果

| # | 事前登記的標準 | 結果 |
|---|---|---|
| 1 | 網站接受引擎的 X01，項目、版本、雜湊一致 | PASS：11 項全部一致 |
| 2 | 引擎接受網站的 X02，沒有規則問題 | PASS：`imported`，確認 11、等待 0 |
| 3 | X02 每一格等於產生器的值 | PASS：11／11 |
| 4 | `advance` 後不再等待，Step 8 用的 k 逐項等於產生器的值 | PASS：`stage2/qfd_calc@v1` 狀態 ok、缺值 0，公式模組 `c2edfc6a…` |
| 5 | 這批 k 在 run 內標示為模擬 | PASS：X02 `contains_simulated: true`；11 筆 k 都是 `simulated: true` |
| 6 | `verify-run` 正常 | PASS：ok，0 問題 |

**額外檢查**
- 同一檔案再匯入一次：`duplicate_ignored`，符合預期。
- 同一交換 ID、但把 UR01 分數改掉的檔案：依 V-01 拒收；匯入紀錄前後都是 1 筆，沒有寫入任何資料。

網站匯出的 X02，和 run 內保存的那一份位元組完全相同（SHA-256 `3f49360e…`）。

## 停在哪裡

`advance` 之後，G2 檢核依 R05 把 DR04、DR06、DR10（重大假設未決，帶隱私／安全／無障礙標籤）自動退回 QFD 轉譯代理。這是引擎的正常流程。依事前原則，這次不再派發，run 停在這裡。

## 觀察（不是缺陷）

- **模擬標示偏保守**：網站在 DEVELOPMENT 模式匯出的評分檔一律標 `contains_simulated: true`。引擎看到這個標記，就把 k 的來源寫成 `SIMULATED_USER_CONSENSUS <交換 ID>`。這次的值確實來自產生器，所以標示正確；但即使日後開發測試時是真人在網站上輸入，也會被標成模擬。這只會多標、不會少標。
- **確認者欄位**：引擎稽核的評分紀錄中，確認者是網站測試帳號 `researcher-1`。模擬標示記在匯入紀錄與 k 紀錄上，不在每一筆評分紀錄上。
- **網站提醒 DEC-11**：網站開場次時提醒「第一輪只有一個版本；依 DEC-11 應等兩個 run 都到評分暫停點再同場評分（開發模式允許）」。這次只跑 B1，所以出現這則提醒。

## 仍未測

- Step 10（SOC，X03／X04）沒有經網站實跑匯入。
- 正式部署環境：使用者 2026-12-01 決定網站先留在本機。

## 檔案

| 位置 | 內容 |
|---|---|
| `RESULTS.json` | 判定、6 項標準、2 項額外檢查、檔案雜湊 |
| `person_side/` | 授權原話、事前原則、每次人方操作與引擎回答 |
| `sessions/` | 4 個協調工作階段的完整串流與摘要 |
| `snapshots/` | 7 個時間點的引擎狀態（status、next-actions、verify-run、r3-audit、consensus-status 等） |
| `exchange_files/` | X01、產生器檔（未匯入）、網站匯出並存入 run 的 X02、改過分數的負向測試檔、網站端輸出、產生器的值 |

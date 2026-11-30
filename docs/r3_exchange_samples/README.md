# R3 X05 交換檔合成樣本（引擎 0.19.0，B7 第 6 項）

供評估網站測試匯入 X05 封存成果用。格式是 R3-ext-0.2-draft，草案未凍結（DEC-01）。

**全部是合成資料**：
- 案例是 `07_Pilot_Cases/synthetic_01`（睡前 AI 提醒），不含訪談資料，也不含真實人物。
- 共識分數由 SIMULATED_USER_CONSENSUS 產生器產生（A7），不是使用者評分。
- B1 的 Gate 決定由測試套件的合成審查者做出。
- 評估模式都是 DEVELOPMENT。

**不可當作研究結果。**

重新產生：`python tools/r3_exchange_samples.py`。每次重產，run_id 與 hash 都會不同。

## 情境

| 資料夾 | 條件 | 發布狀態 | 內容 |
|---|---|---|---|
| `A_complete` | A | complete | 四個階段都完成，有名次與五組敏感度 |
| `B1_complete` | B1 | complete | 通過 G1–G4，有名次與五組敏感度 |
| `A_partial` | A | partial | 第二階段 D04 停滯而停止。只含第一階段的 UR；k 尚未評，標為 waiting_user_rating；沒有 DR，也沒有名次 |
| `A_blocked` | A | blocked | 第一階段 D04 停滯而停止。沒有任何合法成果，也沒有名次 |
| `B1_partial` | B1 | partial | 等待 Step 5 時以「無共識」停止。停止紀錄寫明是樣本產生器，不是研究者決定；只含 G1 核准的 UR，沒有名次 |

每個資料夾都有三個檔案：
- `x05_sealed_results.json`
- 兩份交付檔：complete 情境是 DRAFT，其他情境是 PARTIAL 或 BLOCKED。X05 的 `deliverables` 列有這兩份檔案的 hash。

## 驗證

**引擎端**（`validation.json`）：
- 檢查 schema。
- 檢查程式層規則 V-06、V-07、V-08、V-09、V-10、V-12、V-13。
- 用鎖定的計算模組重算（V-11）。

五個情境全部 0 問題，匯出檢查也全部通過。

**網站端**（`website_crosscheck.json`，唯讀）：用網站自己的驗證程式檢查，內容如下：
- schema
- V-08、V-09、V-10、V-12
- 網站端的重算

五個情境全部 0 問題。負向對照是把 complete 檔的狀態改成 partial、但保留名次，網站依 V-12 拒絕。

**未測**：以下規則依賴網站資料庫狀態，這次沒有測：
- V-01
- V-04
- V-22
- V-24
- 實際寫入資料庫的匯入

## 限制

- **人數無法驗證**：合成案例的證據沒有匿名參與者 ID，所以人數一律標為「未知來源」，不推測。有參與者 ID 時的人數計算，在 `tests/test_r3_b5.py` 測試。
- **沒有安全覆核紀錄**：樣本不模擬強制安全覆核，因為真人審查不得以模擬取代。「覆核結果為阻擋」的路徑只在 `tests/test_r3_b7.py` 測試。

檔案 hash 見 `SHA256SUMS.txt`。

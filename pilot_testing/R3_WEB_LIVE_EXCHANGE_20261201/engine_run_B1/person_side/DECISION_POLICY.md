# 模擬決定與網站匯入的事前原則：網站評分檔匯入實跑中的引擎 run

2026-12-01T05:57Z（開跑前登記；套件已建，run 尚未建立）｜DEVELOPMENT｜引擎 0.25.0（`69e847d`）｜網站 smpf-eval-web `089bc51`，只在本機、只用測試資料庫 `smpf_eval_test`｜合成案例 `SYN_R3_LAUNDRY_CC`

決定者：Claude Code（套件外操作工作階段），`simulated_researcher`、`claude_code_transcription`，逐字引用 `AUTHORIZATION_QUOTE.txt`。模擬決定與模擬評分都不是任何人的決定或評分。

## 目的

網站驗收補測（`../README.md`）只用引擎的檢查函式驗證過網站匯出的評分檔（X02），沒有匯入一個真的在等待的引擎 run。這次補上這一段：

1. 新開一個 B1 開發 run，由套件內的協調工作階段實際派發代理，跑到 Step 8 因缺 k 而等待（`WAITING_USER_RATING`）。
2. 引擎匯出的 Step 5 待評清單（X01）交給本機網站匯入。
3. 評分值只用登記產生器：先在 run 內執行 `consensus-simulate --step 5 --seed 5701`，取得 `SIMULATED_USER_CONSENSUS` 的值。
4. 把這些值原封不動輸入網站，由網站匯出 X02。
5. 以 `consensus-import` 匯入**網站匯出的 X02**；產生器自己寫的檔案不匯入，留在 run 內作對照。
6. `advance` 一次，確認 Step 8 的計算用了這批 k，而且每一筆都標示為模擬。

## 順序與範圍

- 只跑 B1。A 套件會一起建立，但不建立 run、不派發。
- B1 推進到 Step 5 等待為止，完成匯入並 `advance` 一次後就停止，不推進 G2 以後。
- 每次人方操作後都 `release-run`；每次派發前重讀 `next-actions`。

## G1 之前的模擬決定（沿用 build10 的原則）

| 情況 | 模擬決定 |
|---|---|
| 不可豁免議題（R05 重大未決、R3_REVISION_OUT_OF_SCOPE 等） | `request_revision`，以 `--issue-ids` 點名不可豁免議題，不點名越權項目 |
| R06 判不出核心 | 先 `request_revision` 一次；仍判不出時，以 `pause` 停止 |
| R3_SELF_DOWNGRADE／R3_SELF_RECLASSIFY（C-2b／C-5b） | 第一次 `request_revision` 點名；再出現時，DR 沒有強制標籤就以模擬點名 accept 確認，有強制標籤就 `pause` |
| R3_SELF_UNTAG（C-6b） | 第一次 `request_revision` 點名；再出現時 `pause` |
| 擴大範圍申請 | 不授權；只剩這一項時 `pause` |
| 只剩可豁免議題 | 立即 `accept`，理由列出未解決的限制 |
| 強制安全／隱私／無障礙／法規覆核 | **不做** |

同一請求有多個不可豁免議題時：任一項應 `pause` 就 `pause`；否則一次點名全部應退回的議題。

若 B1 在 Step 5 之前就依上表 `pause`，照實記錄，這次補測判為「未能到達等待點」，不重跑、不換案例。

## 網站端

- 只用 `smpf_eval_test`；網站程式不修改。
- 評分場次的評分組代號：`SIMULATED-SEED5701`。
- 網站上的確認者是測試資料庫的測試帳號，不是任何人。
- 每一格只輸入產生器給的值，不改數字、不跳過、不加中性確認。

## 事前登記的判定標準

**PASS 需要全部成立：**
1. 網站接受引擎匯出的 X01，項目數、項目版本、項目雜湊與引擎一致。
2. 網站匯出的 X02 由 `consensus-import` 接受（`imported`），而且沒有任何規則問題。
3. X02 的每一格分數都等於產生器的值。
4. `advance` 後 run 不再等待 Step 5，Step 8 的計算有結果，而且使用的 k 逐項等於產生器的值。
5. 這批 k 在 run 內標示為模擬（`contains_simulated`、`simulated`）。
6. `verify-run` 正常。

**另外記錄（不影響判定）：**
- 同一檔案重複匯入：預期 `duplicate_ignored`。
- 同一交換 ID 但內容被改過的檔案：預期被拒絕（V-01），而且不寫入任何資料。

任一項 PASS 條件不成立就判 FAIL，照實記錄，不改網站、不改引擎去湊結果。

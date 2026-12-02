# 模擬決定的事前原則：build12（引擎 0.26.1，R3-CANDIDATE-RULES-v1，案例 SYN_R3_LAUNDRY_RCC）

2026-12-02（**建套件之前登記**：套件與 run 都尚未建立）｜DEVELOPMENT｜`allow_formal_run=false`
- 合成案例：`tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC.json`。核心判準由研究者登錄（RD-R3-CORECRIT-20261202）；其餘內容與 `SYN_R3_LAUNDRY_CC` 相同。
- 設定：`configs/synthetic_r3_engineering_test_v1.json`（`r3_ruleset: v1`）。

決定者：Claude Code（套件外操作工作階段），角色 `simulated_researcher`，管道 `claude_code_transcription`，逐字引用 `AUTHORIZATION_QUOTE.txt`。模擬決定不是任何人的決定、核准或評分，也不得作為正式依據。

## 目的

依 D-21，在研究者登錄核心判準後，以 v1 規則各跑一次 A、B1，觀察 C-8～C-11 在真實代理輸出上的運作。

build9～11 的結果全部保留，與 build12 並列，不挑選。build12 換了案例版本（輸入雜湊不同），不與 build9～11 合併比較。

## 與 build11 原則的差異（其餘逐字沿用 `build11_engine_0.26.0_v1/person_side/DECISION_POLICY.md`）

1. 引擎 0.26.1、案例 `SYN_R3_LAUNDRY_RCC`。
2. 種子：

   | 條件 | Step 5 | Step 10 |
   |---|---|---|
   | A | 5831 | 5832 |
   | B1 | 5821 | 5822 |

3. D-19：A 的自動修訂上限維持每階段 2 輪，不另放寬。
4. 觀察標準新增第 7 項：各 UR 的核心判定是否引用登錄判準、是否仍有判不出。只描述，不評分。

## 沿用的規則（摘要；以 build11 原文為準）

- **順序：** 先跑 A，再跑 B1。同一時間只有本工作階段驅動；每次派發前重讀 `next-actions`。
- **A：**
  - Step 5／Step 10 用上表的種子執行 `consensus-simulate`，再 `consensus-import`；
  - 強制覆核不做；
  - A 停止、完成或停在覆核等待，就結束 A，不重跑。
- **B1：**
  - 第 4 類或其他不可豁免議題：`request_revision` 點名一次；被預算拒絕就 `pause`。
  - R06 判不出核心：先 `request_revision` 一次，仍判不出就 `pause`。**不因為想看到第二階段而改變。**
  - R3_SELF_RECLASSIFY：第一次 `request_revision`，並附模擬限制 `no_auto_downgrade`（D-5）；同一 DR 再出現就 `pause`。
  - R3_SELF_UNTAG：第一次 `request_revision`，再出現就 `pause`。
  - C-10c 具名確認：不做，`pause`。
  - 限制衝突、需重新對應、前提覆核：`pause`。
  - R3_CONSTRAINT_VIOLATION：`request_revision` 一次，再出現就 `pause`。
  - R08 高衝突：先 `request_revision` 一次，不給取捨答案；仍為高衝突就 `pause`。本 build 不由 Claude Code 選擇需求取捨。
  - 擴大範圍：不授權。延長預算：不做。
  - 只剩可豁免議題：立即 `accept`，理由列出未解決的限制。
  - 強制覆核：不做。
  - 每次決定後 `release-run`。
  - 推進到第一次 G2 核准後的 Step 10 等待為止，或依原則 `pause` 為止。
- **觀察標準 1～6：** 同 build11（封包、C-10、C-8、C-9、C-11、不變項）。

模擬決定理由的開頭不再自行寫「SIMULATED 開發測試決定…」，因為工具會自動加上（build11 曾重複兩次）。

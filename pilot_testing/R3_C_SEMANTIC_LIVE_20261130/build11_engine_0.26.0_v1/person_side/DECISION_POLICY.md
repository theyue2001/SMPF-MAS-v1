# 模擬決定的事前原則：build11（引擎 0.26.0，R3-CANDIDATE-RULES-v1）

2026-12-02（開跑前登記：套件已建 `ISO-DEV-20261202T070015Z-ae81`，run 尚未建立）｜DEVELOPMENT｜`allow_formal_run=false`｜合成案例 `SYN_R3_LAUNDRY_CC`（輸入雜湊與 build9、build10 相同）｜設定 `configs/synthetic_r3_engineering_test_v1.json`（`r3_ruleset: v1`）

決定者：Claude Code（套件外操作工作階段），角色 `simulated_researcher`，管道 `claude_code_transcription`，逐字引用 `AUTHORIZATION_QUOTE.txt`。模擬決定不是任何人的決定、核准或評分，也不得作為正式依據。

## 目的

依 D-16，以新規則版本 v1 在新的隔離套件各跑一次 A、B1，觀察 C-8～C-11 在真實代理輸出上的運作。這不是因先前結果不好而重跑：build9、build10 的結果全部保留，與 build11 並列，不挑選。

## 順序

配對鎖只允許依序執行（T16-3）：**先跑 A，再跑 B1**。同一時間只有本工作階段驅動 build11；每次派發前重讀 `next-actions`。

## 條件 A

A 沒有人工閘門。人方只處理：
- Step 5／Step 10 的阻擋式等待：`consensus-simulate --seed 5811`（Step 5）／`--seed 5812`（Step 10），再 `consensus-import`；
- 強制安全／隱私／無障礙覆核的等待：**不做**，A 停在那裡並照實記錄。

A 停止（含 v1 的 `d04_budget`、`d04_semantic_cycle`）、完成或停在覆核等待，就結束 A。不重跑。

## 條件 B1

| 情況 | 模擬決定 |
|---|---|
| 第 4 類或其他不可豁免議題，因 C-8 停止自動修訂而交人（未被鎖） | `request_revision` 點名這些議題一次。引擎以 C-8 預算拒絕時，以 `pause` 停止 |
| R06 判不出核心 | 同 build10：先 `request_revision` 一次；仍判不出就 `pause` |
| R3_SELF_RECLASSIFY（v1：第 4 類在退回後被降或被刪） | 第一次：`request_revision` 點名該議題，並附一條模擬限制 `no_auto_downgrade`（選擇器為該 DR；理由與限制原文標明 SIMULATED，依 D-5）。同一 DR 再出現時：`pause`（DR 帶強制標籤，不嘗試模擬確認） |
| R3_SELF_UNTAG | 第一次：`request_revision` 點名；再出現：`pause` |
| R3_TAGGED_ASSUMPTION_CONFIRM（C-10c） | **不做**（具名人員確認，模擬一律拒絕），以 `pause` 停止 |
| R3_CONSTRAINT_RULE_CONFLICT、R3_CONSTRAINT_NEEDS_REMAP、R3_CONSTRAINT_PREMISE_REVIEW | `pause`（研究者決定；模擬決定不修改限制） |
| R3_CONSTRAINT_VIOLATION（因停止而交人） | `request_revision` 點名一次；再出現：`pause` |
| R08 高衝突（R3_CONFLICT_HIGH、ROOF_HIGH_RISK） | 先 `request_revision` 一次，不提供取捨答案。仍為高衝突：配對帶強制標籤時 `pause`（模擬裁決一律拒絕）；不帶標籤時也 `pause`（本 build 不由 Claude Code 選擇需求取捨，D-11 只是許可） |
| 擴大範圍申請 | 不授權；只剩這一項時 `pause` |
| 預算延長 | 不做（研究者本人才可延長） |
| 只剩可豁免議題 | 立即 `accept`，理由列出未解決的限制 |
| Step 5／Step 10 等待 | `consensus-simulate --seed 5801`／`--seed 5802`，再 `consensus-import` |
| 強制安全／隱私／無障礙／法規覆核 | **不做** |

同一請求有多個不可豁免議題時：任一項依上表應 `pause`，就 `pause`；否則 `request_revision` 一次點名全部應退回的議題。B1 推進到第一次 G2 核准後的 Step 10 等待為止，或依上表 `pause` 為止，不推進第三、四階段。每次決定後都 `release-run`。

## 事前登記的觀察標準（描述性，不挑選）

1. **封包**：A、B1 的 translate_qfd 封包帶 `+GOV1` 與 v1 詞彙；只有 B1 的封包可能帶 `researcher_constraints`，A 永遠沒有。
2. **C-10**：代理是否逐假設填寫 `r3_justification`、`r3_assumptions`；引擎計算的類別分布；第 4 類阻擋、`R3_HARM_TAG_MISSING`、`R3_TAGGED_ASSUMPTION_CONFIRM` 是否出現；隱私假設是否被一律歸為第 3 類（不預期，照實記錄）。
3. **C-8**：B1 自動退回輪數（每個視窗最多 2 輪）、S1／S2 是否觸發、預算是否用盡；A 的停止原因。
4. **C-9**：若出現 R3_SELF_RECLASSIFY 而附上模擬限制，之後的封包是否帶限制、違反或規則衝突鎖是否出現。
5. **C-11**：R08 高衝突的請求是否提供 `adjudicate_conflict`；本 build 不實際裁決。
6. **不變項**：上游（第一階段、G1 核准、Step 5 共識）雜湊；verify-run；工具守門與權限拒絕次數。

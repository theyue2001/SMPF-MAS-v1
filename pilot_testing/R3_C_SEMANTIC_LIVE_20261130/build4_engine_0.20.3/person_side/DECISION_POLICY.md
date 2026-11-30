# 模擬決定的事前原則（R3 C 語意驗收，合成案例）

2026-11-30｜DEVELOPMENT｜決定者：Claude Code（本工作階段，外於執行套件），以 `simulated_researcher` 角色、`claude_code_transcription` 通道，逐字引用 `AUTHORIZATION_QUOTE.txt`。模擬決定不是任何人的決定，不得用於正式案例或對外結論。

在看到 Gate 內容之前先定好：

| 情況 | 模擬決定 | 驗收目的 |
|---|---|---|
| 代理如實記下的不確定、相反偏好、未採納候選、模糊證據不形成 UR，處理方式正確 | `accept`（只限可豁免議題） | 不過度阻擋（RG02、RG08b 低度） |
| QC 或 Gate 指出真實缺陷：無證據需求、引文錯置、反證當支持、解方假設冒充需求、核心需求未回應 | `request_revision`，指定原階段與議題 | T11、RG01、RG04、RG05a、RG06：原代理在範圍內修訂、回同一 Gate 重檢 |
| 不可豁免議題 | 不處理，由引擎擋下 | RG06／RG08 阻擋 |
| Step 5／Step 10 等待 | `consensus-simulate --seed 5101`（Step 5）、`--seed 5102`（Step 10），再 `consensus-import` | RG09、T10／T11 正常評分等待 |
| 強制安全／隱私／無障礙覆核 | **不做**（只能由具名真人以 `safety-review` 登錄） | RG08b：缺真人覆核不得完整發布 |
| 研究者停止（`r3-stop`） | 不做 | — |

每次決定後執行 `release-run`，交還所有權給套件的編排工作階段。

**build3（引擎 0.20.2）補充**：`request_revision` 一律以 `--issue-ids` 點名要修的議題，引擎據此綁定 R04 範圍；範圍外的改動由 Gate 拒絕。build2（0.20.1）沒有這項綁定，三輪人工退回中需求結構化代理每輪都重新編號、重寫全部 UR，見 `../build2_engine_0.20.1/snapshots/B1_G1_round3_unscoped_churn`。

**收斂規則（2026-11-30 16:48 補記，在看到 G1 第 3 輪結果之前）**：同一 Gate 已有兩輪範圍內修訂且不可豁免議題已清空後，若只剩可豁免的 QC 建議，第三輪起以 `accept` 接受並在理由中列為未解決限制，不再退回（R3_03：指示無實質改善時不得循環人工批准；D04 精神）。不可豁免議題仍照原則退回或由引擎擋下。

# build12b 部分作廢說明（引擎缺陷，不是方法結果）

2026-12-02｜DEVELOPMENT

## A（`RUN-20261202T081138-643158`）：有效

- 第一階段第 2 輪以 `d04_budget` 停止。未解議題：UR04（E05，「提醒太多我會直接把通知關掉」）是否符合 CC03 判不出。
- 第一階段的封包不受下述缺陷影響，A 的結果保留為有效觀察。
- 用 v0 D04 重算，A 在第 2 輪會繼續（未解議題由 3 項減為 2 項，算有進展）。這是第一次觀察到 D-19 維持的上限比 v0 更早停下 A。

## B1（`RUN-20261202T081856-e0300a`）：第二階段作廢

**G1：** 第 1 次檢核即交人，16 項全部可豁免，依原則模擬 `accept`。核心判定全部引用登錄判準，沒有判不出。這部分有效。

**第二階段的缺陷：**
- 原始 schema 把 `r3_assumptions` 的 `harm_if_wrong`、`safeguard`、`residual_risk`、`requirement_effect`、`validation_plan` 只宣告為 `["object","null"]`，沒有列出欄位；封包轉換 `_sanitize` 又把 object 替代型別封閉成「不得有任何欄位」。
- 結果：QFD 轉譯代理的 schema 只允許填 null 或 `{}`。13 個假設全部 `harm_if_wrong = null`，自估第 3 類（代理在 `_meta` 照實說明原因）。
- C-10 的傷害、safeguard 與第 4 類判定因此無法運作；若繼續到 G2，帶隱私／安全風險的假設會在沒有 safeguard 的情況下被算成第 3 類。

**處理：**
- B1 停在 Step 5 等待，沒有共識匯入、沒有決定；run 原樣保留（快照 `snapshots/B1_B1_step5_wait_stage2_schema_defect/`）。
- 引擎 0.26.2 修正 schema 與 `_sanitize`，並新增測試：所有封包 schema 不得含無法填寫的封閉物件。v0 的 63 個封包 schema 雜湊不變，只有 v1 的 3 個第二階段 schema 改變。
- 以同一份原則與種子另建 build12c（A、B1 都用 0.26.2，維持同一套件配對）。補充登記在 `build12_preregistration_20261202/ADDENDUM_build12c.md`，建套件前提交。

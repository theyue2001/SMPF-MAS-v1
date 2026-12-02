# 補充登記：build12c（build12b 第二階段因引擎缺陷作廢後重建）

2026-12-02（**建 build12c 套件之前登記**）｜DEVELOPMENT｜`allow_formal_run=false`

- **原因：** 見 `build12b_engine_0.26.1_v1_rcc/PARTIAL_VOID_NOTE.md`。v1 的封包 schema 使 C-10 紀錄無法寫入，B1 第二階段失效。重建不是因為結果不理想。build12b 的 A（第一階段，不受影響）保留為有效觀察。
- **引擎：** 0.26.2（只修正 schema 與封包轉換；判定規則、上限、公式不變）。
- **案例：** `SYN_R3_LAUNDRY_RCC.json`，與 build12b 相同（輸入雜湊 `3e033d98…`）。
- **原則：** `DECISION_POLICY.md` 全部沿用，種子 A 5831／5832、B1 5821／5822 也不變。build12b 的 A 沒有到 Step 5；B1 停在 Step 5 等待，沒有抽取共識。這些種子都沒有被使用過。
- **A 與 B1 都在 build12c 重跑**，維持同一套件、同一引擎的配對。build12b 的 A 與 build12c 的 A 並列報告，不挑選。
- **build12c 自身的停止：** 依原則處理，不再重建。只有可證明的技術缺陷（代理沒有收到輸入，或封包契約使必要欄位無法填寫）才另行登記。

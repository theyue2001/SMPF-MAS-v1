# build12 作廢說明（設定失誤，不是方法結果）

2026-12-02｜DEVELOPMENT

**原因：** 案例檔 `SYN_R3_LAUNDRY_RCC.json`（5605c46 版）的核心判準 `registered_by` 標示寫入了「RD-R3-CORECRIT-20261202」。其中 8 位數字符合引擎外送個資防護的 `long_digit_sequence` 樣式（`smpf_mas/evidence.py`）。

**後果（A，`RUN-20261202T080816-4ad855`）：**
- 第一階段的 `structure_needs` 與兩次 `self_revise_needs` 封包在送出前被擋下（`backend_call … provenance: blocked`；「external transfer blocked: possible identifiers in task inputs: ['long_digit_sequence']」）。
- 第一階段輸出是空的 abstain。代理只做了情境分析與三次自我檢核，**從未看到需求結構化的輸入**。
- 之後以 `d04_budget` 停止。

這個停止反映的是 build12 的設定失誤，不是 A 的方法表現，也不是 C-8～C-11 的觀察。

**處理：**
- B1 沒有跑：同一份案例檔也會被擋。
- A 的 run、工作階段紀錄、快照（`snapshots/A_A_VOID_input_blocked_long_digit/`）全部保留，不刪、不改。
- 案例檔只改 `registered_by` 與 `note` 的標示文字（日期改寫為 2026-12-02），判準文字不變。
- `tools/r3_semantic_live.py setup` 新增預檢：案例檔符合外送防護樣式就拒絕建置。
- 以同一份事前原則（含種子；build12 的種子沒有被使用過）另建 build12b。補充登記在 `build12_preregistration_20261202/ADDENDUM_build12b.md`，建套件前提交。

# build16 事前登記：引擎 0.29.1，A 與 B1 重新隔離執行

2026-12-04（**建套件之前登記**，套件與 run 都尚未建立）｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B16-20261204

- **研究者回覆（逐字）：**「核可 build16，其餘照建議」。
  - 逐字檔：`researcher_g2_revision_20261202/proposal_c8_c10/BUILD16_APPROVAL_VERBATIM_20261204.txt`。
  - 這則回覆由使用者在對話中轉達，由 Claude Code 轉錄。
- **來源草稿：** `build16_preregistration_DRAFT_20261203/PREREGISTRATION_DRAFT.md`。草稿原樣保留，不改寫；本檔是核可後的正式版。
- **執行規則：** `DECISION_POLICY.md`（同一資料夾）。

## 1. 為什麼是新 build，而不是接續 build15

同草稿第 1 節。依據是報告 `docs/R3_BUILD15_ENG_CORRECTION_REPORT_20261203.md` 第 8 節：
- 沒有檢查點接續的機制；
- build15 B1 第 4 版帶著缺陷造成的 `ALL` 範圍紀錄；
- 同一個 run 會混用兩個引擎版本；
- A 也受過同一缺陷影響，兩個條件應在同一個修正後的引擎下比較。

## 2. 草稿第 4 節三個問題的答案

| 問題 | 研究者回覆 | 本登記的做法 |
|---|---|---|
| 1. 是否核可建立 build16 | 核可 | 依本登記建立套件並執行 |
| 2. H-5 (b) 是否比照到模擬決定原則 | 照建議（草稿預設不改） | `DECISION_POLICY.md` 第 5 節與 build15 相同。可豁免的 OTHER 議題在只剩可豁免議題時，仍逐項點名 `accept`，理由列出未解決的限制 |
| 3. build15 的處置 | 照建議 | A 的終止結果與 B1 的暫停狀態都原樣保留，作為引擎 0.29.0 的紀錄；不 `r3-stop`，不寫入 build15 的任何 run |

另外，H-7 的 4 項範圍擴大請求只在接續 build15 時才需要決定。這次改跑 build16，所以只作紀錄，不做任何決定。

## 3. 與 build15 相同的部分（不重新決定）

- **案例：** `tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC4.json`，sha256 `5c88c47a…`，與 build15 相同。CC01～CC05，A 與 B1 同一份。
- **設定：** `configs/synthetic_r3_engineering_test_v3_ra1.json`，sha256 `b5f105ce…`，自 dcb95da 起沒有改動。R3-CANDIDATE-RULES-v3，A 使用 R-A1。
- **模型：** claude-sonnet-5-5。
- **種子：** A 5851／5852，B1 5841／5842。
- **順序：** 先 A 再 B1，分別在各自的隔離套件內執行。
- **規則：**
  - 使用者共識與網站往返、A 的處理、B1 的模擬決定、網站與 X05、遇到引擎缺陷時的處理、觀察標準，都照 build15 `DECISION_POLICY.md` 第 3～8 節；
  - 本資料夾的 `DECISION_POLICY.md` 是照抄後只改版本與編號的版本。
- **授權原話：** `AUTHORIZATION_QUOTE.txt`，就是 build15 那份再加上本次回覆。
- **不模擬的決定：** 強制覆核、C-10c、判準釐清、設計推論授權、婉拒範圍擴大、延長預算。

## 4. 與 build15 不同的部分

- **引擎：** 0.29.1，只有工程修正（ENG-B15-01／02／03，a482deb）。套件從本登記的 commit 建立。
- **執行前檢查：**
  - **回歸測試：** 1444 項通過，跳過 6 項，預期失敗 3 項。紀錄檔是 `REGRESSION_SUITE_before_build16.txt`。
  - **R-A1 在 0.29.1 的 v3 下仍啟用：** `R-A1_V3_VERIFICATION.json`。方式與 build15 相同，結果只有 `engine_version` 不同（0.29.0 → 0.29.1）：
    - 規則集、封包標籤 `+GOV1+GOV2+GOV3`；
    - OTHER 歸 T6，`R3_COUNTEREVIDENCE_REMOVED` 歸 T2；
    - 預算參數都相同。
- **新增的觀察項目（描述性，不挑選）：** 見 `DECISION_POLICY.md` 第 8 節第 8 項。

`allow_formal_run=false`。

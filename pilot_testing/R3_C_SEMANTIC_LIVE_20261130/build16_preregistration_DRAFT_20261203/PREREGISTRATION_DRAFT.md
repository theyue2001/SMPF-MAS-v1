# build16 事前登記【草稿，未登記】：引擎 0.29.1，A 與 B1 重新隔離執行

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜草稿依據 RD-R3-B15-ENG-20261203 第 3 節：「If not, prepare a new isolated A/B1 build.」

> **這是草稿。** 研究者核可之前：
> - 不建立套件，不建立 run，不派發任何代理；
> - 研究者可以修改任何一項。
>
> 核可後，把核可原話存成逐字檔，改標題為正式事前登記，並在建立套件之前提交。

## 1. 為什麼是新 build，而不是接續 build15

報告：`docs/R3_BUILD15_ENG_CORRECTION_REPORT_20261203.md` 第 8 節。

**build15 B1 不能從檢查點接續，因為：**
1. 引擎沒有從過去的檢查點接續的機制。記憶與執行紀錄都是只追加的；要回到第 3 版自動退回之前的狀態，只能手動截斷 run 的紀錄，等於改寫已封存的 run。
2. 第 4 版帶著缺陷造成的範圍紀錄（`ALL`）。用 0.29.1 從目前的暫停點接著跑，仍會照這筆紀錄採用 DR08 的修改；修正後本該出現的再一次自動退回，也不會發生。
3. 同一個 run 會混用兩個引擎版本。run 記錄的是 0.29.0，套件內的引擎副本也是 0.29.0。
4. **A／B 公平：**
   - A 的第一次第二階段自我修訂，也是因同一缺陷被給了「全部」範圍（對象 `stage2/uncertainties`）；
   - 重驗顯示 A 的實際修改都在修正後的範圍內，結果不變；
   - 但 A 收到的修訂封包內容不同。兩個條件應在同一個修正後的引擎下比較。

## 2. 與 build15 相同的部分（不重新決定）

- **案例：** `tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC4.json`，sha256 不變。CC01～CC05，A 與 B1 同一份。
- **設定：** `configs/synthetic_r3_engineering_test_v3_ra1.json`，R3-CANDIDATE-RULES-v3，A 使用 R-A1，內容不變。
- **模型：** claude-sonnet-5-5。
- **種子：** A 5851／5852，B1 5841／5842。
- **順序：** 先 A 再 B1，分別在隔離套件內執行。
- **其他原則照 build15 `DECISION_POLICY.md` 第 3～8 節：**
  - 使用者共識與網站往返；
  - A 的處理；
  - B1 的模擬決定；
  - 網站與 X05；
  - 遇到引擎缺陷時的處理；
  - 觀察標準。
- **授權原話：** 照 `AUTHORIZATION_QUOTE.txt`。
- **不模擬的決定：** 強制覆核、C-10c、判準釐清、設計推論授權、婉拒範圍擴大、延長預算。

## 3. 與 build15 不同的部分

- **引擎：** 0.29.1，只有工程修正（ENG-B15-01／02／03）。套件從核可後的 commit 建立。
- **執行前檢查：**
  - 完整回歸測試：目前 1444 項通過，跳過 6 項，預期失敗 3 項；
  - 確認 R-A1 在 0.29.1 的 v3 下仍啟用，方式與 build15 的 `R-A1_V3_VERIFICATION.json` 相同。
- **新增的觀察項目（描述性，不挑選）：**
  - 每次自動退回的範圍：`allowed_items`、`whole_output_by`、`unresolved_subjects`、`pending_expansion_requests`；
  - P-2／P-4 判讀項目的比較基準版本（`baseline_version`）；
  - 診斷匯出的合法階段欄位。

## 4. 待研究者決定的問題

1. **是否核可建立 build16。** 若不核可，build15 B1 維持暫停，A 的結果照舊。
2. **H-5 (b) 是否比照：**
   - 研究者對 build15 的 H-5 選了 (b)：屋頂改記為依賴時，同時評定嚴重度。
   - build16 若出現同類可豁免的 OTHER 議題，現行模擬原則會在只剩可豁免議題時逐項點名 accept。
   - 是否改為點名 `request_revision`，由研究者決定。草稿預設不改原則，因為改了就是新的模擬決定原則。
3. **build15 的處置：**
   - 建議 A 的終止結果與 B1 的暫停狀態都原樣保留，作為 0.29.0 的紀錄；
   - 也可以由研究者指示以 `r3-stop --reason researcher_stop` 停止 B1，比照 build13～14 的終止方式。

`allow_formal_run=false`。

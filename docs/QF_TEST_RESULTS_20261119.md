# 自動回歸測試結果（RD-QF-20261119 Phase 6）

日期：2026-11-19｜引擎 0.9.0｜不呼叫任何模型（合成案例＋測試替身）
全套：`python -m unittest discover -s tests -t .` → **Ran 724 tests, OK (skipped=1)**
- 0.8.0 基準 702 項，本輪新增 22 項（`tests/test_qf_regression.py`）。
- 新試跑（`RUN-20261119T014433-72601b`）在全套通過後才建立。

## 開發過程中失敗、已修正的項目

第一次全套：702 項中 8 項失敗、13 項錯誤，全部是匯出相關。

| 測試 | 原因 | 修正 |
|---|---|---|
| `test_evaluation_blind`（11 項） | revision_id 計算要讀 memory 鍵清單，盲測匯出的 view 沒有提供 | 改用固定鍵清單計算，所有 view 都相容 |
| `test_g34_exports`、`test_phase3_exports_ui`（9 項） | 這兩組鎖定 v0.10 規格的 legacy 版型（FINAL 標籤、固定工作表清單、說明頁列位置），新標記改動了它們 | 品質層（議題登錄、儲存格標記、分析狀態取代 FINAL、`_DIAGNOSTIC` 檔名）只套用在決策版型，也就是新 Run（CSI）的版型；legacy 版型維持 v0.10 原樣。匯出紀錄改寫到 `export_checks/` |
| `test_csi_p0` 引擎版本 | 測試寫死 0.8.0 | 改讀 `ENGINE_VERSION` |

第二次全套：724 項全部通過。

## 12 項必要回歸檢查

| # | 檢查 | 測試（`tests/test_qf_regression.py`） | 結果 |
|---|---|---|---|
| 1 | 無效 DR 引用不可豁免 | `T01InvalidReferenceNotWaivable`（歷史上被豁免的 TRACE_TEXT_REFERENCES_INACTIVE_ID 仍是「未解決＋紅字＋阻擋」）；`T01GateLevel`（新 Run 的 G2 中 DR_REFERENCE_INVALID 不可豁免，accept 後仍開放） | 通過 |
| 2 | 歷史 PASS 與目前 BLOCKED 可區分 | `T02HistoricalVsCurrent`；`TCompletedRun.test_02_11_12…`（歷史四道 Gate 都是 pass，目前完整性為 blocked） | 通過 |
| 3 | 沒有修正紀錄的議題不能成為 resolved_verified | `T03ResolutionNeedsDocumentedRepair`（內容未變→closure_unverified；內容改變但無修正請求→closure_unverified；有請求且內容改變→resolved_verified；accept→approved_exception） | 通過 |
| 4 | SOC 棄權不會自動移除 DR | `T04SOCAbstention`（DR 留在有效集合、標為未評估、黃字；排序中出現沒有 S 的 DR→紅字確認錯誤）；既有 `test_csi_p0.TestCSIG3`（G3 排除必須附設計範圍依據） | 通過 |
| 5 | DR 排除觸發覆蓋與相依重評 | `T05ExclusionImpact`（UR 需重判、DR 無效引用）；既有 `test_csi_p0.test_g2_exclusion_rechecks…` | 通過 |
| 6 | 錯誤引文被偵測並正確分類 | `T06Quotations`（逐字引文通過；捏造引文→IC_QUOTE_NOT_IN_EVIDENCE 紅字；出處標錯→IC_QUOTE_SOURCE_MISATTRIBUTED 紅字） | 通過 |
| 7 | 數值計算確定且未改變 | `TCompletedRun.test_07…`（以釘選模組重算 h、Q、S、M、P 與儲存值一致；竄改 Q 會被抓到；計算模組雜湊等於釘選值；同輸入結果相同） | 通過 |
| 8 | 人工審查過的爭議項回原 Gate 重檢 | `T08Revalidation`（G2 request_revision 後，重檢帳涵蓋請求中的全部議題，狀態只用四種詞彙，沒有單獨的「resolved」） | 通過 |
| 9 | Excel 與 PDF 標記一致 | `TCompletedRun.test_09_10_11…`（Excel「議題登錄」的編號集合等於共用登錄；黃底儲存格的註解含議題編號）；`test_02_11_12…`（Excel 中阻擋的紅字議題編號全部出現在 PDF） | 通過 |
| 10 | run／revision／export ID | `T10RunIdsAndDiagnostic`（兩個新 Run 不同 run_id）；`test_09_10_11…`（重新匯出：run_id 與 revision_id 相同、export_id 不同，匯出紀錄寫明「不是新分析」）；`T08Revalidation`（修訂後 revision_id 改變） | 通過 |
| 11 | 部分結果不可標成完整結果 | `test_09_10_11…`（有未證實設計假設→「部分結果」，不含「完整結果」）；`test_02_11_12…`（確認錯誤→封鎖／診斷，檔名 `_DIAGNOSTIC`）；`T10…`（停在 Gate 的 Run 一般匯出被拒，`--diagnostic` 產出診斷檔） | 通過 |
| 12 | 歷史紀錄不可改變 | `test_02_11_12…`（唯讀檢核前後 Run 目錄逐檔雜湊相同；唯讀連線無法寫入；匯出後 gate／approved／human 紀錄的雜湊不變） | 通過 |

## 資料上的驗證（非單元測試）

- Run G：`python -m smpf_mas integrity` 唯讀執行；52 個檔案 SHA-256 前後相同。
- v0.10 資料包：72／72 逐位元組相同。
- 方法學清單（`tools/methodology_manifest.py check`）：計算模組、公式、提示詞凍結段落都沒有改變。差異只在 4 個 Gate 函式（`_finish`、`check_g1`–`check_g3`），全部受 CSI 開關保護，不影響舊 Run。

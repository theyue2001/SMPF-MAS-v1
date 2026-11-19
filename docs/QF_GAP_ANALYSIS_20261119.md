# 差距分析：先前已識別問題的實際狀態（RD-QF-20261119 Phase 1）

日期：2026-11-19｜檢查對象：引擎 0.8.0（CSI-0.1，未 commit）與 Run G（`RUN-20261117T075203-0e964b`）
基準輸出：使用者稱為 `SMPF_Quality_House(2).pdf`、`SMPF_Results(2).xlsx` 的兩個檔案不在本機。內容比對（9 處引文不符、11 項覆蓋問題）對應的是 `runs/TEST_G_INTERVIEW15/CSI080_PREVIEW/RUN-20261117T075203-0e964b-EXP/exports/` 的匯出，因此以它作為基準。
判定原則：出現在報告上、或已由人確認，都**不等於已修正**。「已修正」要同時有程式修正、測試，以及在資料上重新檢核通過。

| # | 問題 | 0.8.0 時的狀態 | 證據 | 判定（本輪開工前） |
|---|---|---|---|---|
| 1 | DR01、DR05、DR09 引用已排除的 DR16 | CSI 新 Run 偵測，且不可豁免；Run G 在 G2 被豁免 | 0.8.0 唯讀重算命中三筆 | **部分**：新 Run 可防止；Run G 未修正 |
| 2 | 歷史 Gate 狀態與目前完整性混在一起 | 只有結果標籤寫「部分結果」，沒有獨立的目前完整性狀態；Run G 匯出仍可標 FINAL | `exports/model.py` 的 status 欄位 | **未解決** |
| 3 | 議題結案依據 | CSI 議題帳把「重檢時不再出現」直接記為「已解決」 | `csi_reporting.issue_ledger`；Run G 共 96 項「已解決」 | **未解決**：會把沒有修正證據的結案算成修正 |
| 4 | 議題缺少穩定編號與前後紀錄 | 引擎 issue_id 含內容雜湊，修訂後會換號；沒有前後內容對照 | `quality.make_issue` | **未解決** |
| 5 | SOC 棄權導致 DR 被排除 | CSI 新 Run 的 G3 排除需要 `exclusion_basis`；Run G 的 DR12–DR16 已排除 | `workflow.submit_decision` | **部分**：新 Run 已防止；Run G 未修正 |
| 6 | 跨階段一致性（DR 變更後覆蓋、相依、QFD、排序） | G2 有 `dr_change_impact`；下游由既有機制作廢重算；沒有對已完成 Run 的重算核對 | `quality._csi_dr_change_impact` | **部分**：缺少目前狀態的重算核對 |
| 7 | 9 處引文不符 | CSI 偵測到並列入報表；Run G 未修正 | CSI080 預覽「引文檢核」 | **部分**：已偵測，未修正 |
| 8 | 11 項 UR 覆蓋問題 | 已用有效 DR 重算並分四類 | CSI080 預覽「覆蓋重算」 | **部分**：已重算，處置仍待研究者 |
| 9 | 證據來源三分類、表單為唯一入口 | CSI 已實作與測試 | `tests/test_csi_p0.py`、`test_csi_intake.py` | **已修正（開發試行）** |
| 10 | 重要度與關係分數的推理 | Run G 重要度為 AI 估計後整批接受，錨點未核定 | 決策紀錄 RD-G2G3-RUN-20261118 | **未解決**（屬研究者判斷） |
| 11 | DR18 SOC、DR21 社群分享 | 已唯讀覆核 | `docs/CSI_RUN_G_REVIEW_20261118.md` §6–7 | **未解決**（屬研究者判斷） |
| 12 | Excel 與 PDF 的品質標示 | 兩套各自的標示（舊的 REVIEW 淡橘列、CSI 工作表），沒有共用編號 | `exports/xlsx.py`、`decision_pages.py` | **未解決** |
| 13 | run／revision／export 識別 | 只有 run_id；重新匯出與新分析無法區分 | 匯出結果只有 run_id | **未解決** |
| 14 | 完整／部分／封鎖標籤 | 只有完整／部分，沒有「封鎖／診斷」；Run 停在 Gate 時無法產出任何報表 | `ExportNotReady` | **未解決** |
| 15 | 24 項 UR 個案例外 | CSI 已綁定個案決議與案例；新 Run 預設 `strict_20` | `workflow._bind_ur_limit_policy` | **已修正**（維持個案，不通用化） |
| 16 | Top DR 頁文字過密 | CSI 第 3 頁每列含關係理由與 SOC 理由全文節錄 | CSI080 預覽第 3 頁 | **未解決** |

## 本輪處理方式（對應 Phase 2–5）

| 問題 | 處理 | 位置 |
|---|---|---|
| 2 | 目前完整性另立（唯讀重新檢核），與歷史 Gate 並列；歷史通過不覆蓋目前的確認錯誤 | `smpf_mas/integrity.py` |
| 3、4 | 單一議題登錄：穩定編號、前後內容紀錄、人工決定、重檢結果、四種狀態；只有「有修正請求、內容確實改變、重檢不再出現」才算已修正並驗證 | `smpf_mas/issue_registry.py`；`quality._closure_state`（新 Run 的 Gate 報告） |
| 6 | 目前完整性以釘選計算模組重算 h、Q、S、M、P 並比對；覆蓋只用有效 DR；排序中有未評估 DR 會列為確認錯誤 | `integrity.calculation_findings` |
| 12、16 | 同一份登錄產生 Excel 儲存格標記與 PDF 標記（紅字＝確認錯誤；亮黃底＝需要覆核）；第 3 頁降低文字密度 | `exports/annotate.py`、`decision_pages.py` |
| 13、14 | run_id／revision_id／export_id；完整／部分／封鎖-診斷；停在 Gate 的 Run 可產出 `*_DIAGNOSTIC` 檔 | `smpf_mas/versioning.py`、`exports/diagnostic.py`、`exports/runner.py` |
| 1、5、7、8、10、11 | Run G 是歷史紀錄，不可改寫：逐項提出修正方案，交研究者決定 | `docs/QF_RUN_G_P1_EXAMINATION_20261119.md` |

# R01–R14 實作進度（可中斷續作）

- 開始：2026-11-22。基準：引擎 0.11.1（含另一工作階段未提交的 ranking_policy.py 等，已保留）、手冊 v0.10.9-dev。
- 備份：`backups/pre_r01r14_20261122/`（code_docs_configs.tgz、GIT_HEAD、GIT_STATUS、working_tree.diff）。
- 不 commit、不 push；公式不改；沙盒 DEVELOPMENT。

## 進度
| 步驟 | 狀態 | 備註 |
|---|---|---|
| 0 備份與檢視 | 完成 | |
| 1 `rules_v01010.py`（R01–R14 純函式：生命週期、G2 條件放行、風險種子、失效矩陣、k 審查政策、覆蓋四軌、階段 A/B、拆分檢查、整合 HoQ 範圍） | 完成 | |
| 2 R13 選擇性失效：`dependency.LAYOUT`、G3 以 DR 內容（非 Q）為依據；`changed_items` | 完成 | 舊核准維持舊 layout |
| 3 `rules_overlay` 設定與 `sandbox.apply_rules_overlay` | 完成 | schema 已加 |
| 4 R14：算術平均（用釘住的整數計算器逐受測者計算再平均）、離散度、無自訂門檻 | 完成 | 測試已更新 |
| 5 R09 九態生命週期掛到 issue registry | 完成 | 只有 QC 明確驗證才算 VERIFIED |
| 6 `audit_v01010.py` 與 g2_audit 擴充（risk_screen、coverage_tracks、split_review、need_tension、驗證封包） | 完成 | |
| 7 PRC 新紀錄型：split_candidate / risk_record / coverage_track / need_tension | 完成 | |
| 8 動態強制審查（R12） | 完成 | |
| 9 prc_proposal 新紀錄、eligibility（R06/R11/R14 凍結）、匯出（Excel/PDF/check）、代理提示、手冊、測試、第五輪 | 進行中 | |
| 9a prc_proposal 新紀錄、eligibility（R06/R11/R14 凍結）、匯出（Excel 5 張新表、PDF 附頁 R1/R2、check）、代理提示（7 個代理 md＋prompts/rules_v01010.md） | 完成 | 待測試 |
| 9b 手冊 v0.10.10-dev、單元測試 tests/test_v01010.py、全套測試 | 進行中 | |
| 10 第五輪 DEV2 重跑 R5（fork → overlay → 重播到 G4 → 代理稽核 → 模擬決定 → 驗證 → 匯出 → 與第四輪比較） | 未開始 | |

## 第五輪（R5）進度
- R5 沙盒：`runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5`（從正式 Run RUN-20261121T080323-802c96 分岔，決定編號 RD-SIM-V01010-R5-20261122；已套用 rules_overlay v0.10.10）。
- 已送出：模擬 SOC（67 格，簽章 f277c96fb3088581，與第四輪起點相同）、均等權重（研究者規則 RD-DEV2-V0108-SOCW-20261121，沿用）。
- 下一步：G3 語意 QC（子代理）→ G3 決定 → G4 方法決策（模擬）→ g2-audit packets → 三個稽核代理 → ingest → prc_proposal → PRC（模擬決定）→ audit_verify → revalidate → 匯出 → 與第四輪比較。
- 暫存腳本：scratchpad/r5/r5_step.py。

## 最終狀態（2026-11-22）
- R01–R14：程式、代理指示、Schema、驗證、Gate 治理、匯出、測試、手冊 v0.10.10-dev 全部完成。
- 全套測試：937 項，OK（略過 5）。
- 第五輪 R5：`RUN-20261121T080323-802c96-SBX-V01010-R5`（分岔）→ `…__PRC-20261122-01`（更正；G3 DR04、G4 重新驗證）→ `…__PRC-20261122-02`（模擬強制審查批次＋驗證 ingest；最終）。四個 Gate 目前有效；匯出檢查通過；日誌雜湊鏈驗證通過。
- 完整報告：`docs/V01010_IMPLEMENTATION_REPORT_20261122.md`（含 docx）。桌面：`/Users/adat/Desktop/SMPF_v01010_fifth_round/`。
- 未 commit、未 push。待研究者決定事項見報告 §14。

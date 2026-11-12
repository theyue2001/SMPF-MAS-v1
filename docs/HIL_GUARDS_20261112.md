# 專案權限防護與人工介入減量工具（2026-11-12）

研究者授權（「我授權給你做，你可以做」）。不改 SMPF 方法學、公式、權重、Gate 門檻、資料包。

## `.claude/settings.json`（新增）
Claude Code 在本專案：
- 不得執行 `python -m smpf_mas decide`（人工決定只由研究者本人用自己的終端機或 UI 記錄；腳本審核人只存在於合成案例的測試碼）。
- 不得讀寫 `data/restricted/`。
- 不得用 Edit／Write 工具修改 v0.10 資料包檔案（00–08 資料夾、`DECISION_REGISTER.md`、`CLAUDE.md`、`README.md`、兩份 CHANGELOG、`PACKAGE_COMPLETENESS.json`）。引擎、測試、`docs/`、`tools/`、`configs/` 不受影響。
- 研究者本人的終端機不受這些規則限制。要放寬，直接編輯該檔。

## P1 新增（皆為標示與呈現，零 LLM，不改 Gate 判定）
- `smpf_mas/authority.py`、`configs/decision_authority.v1.json`：議題 L1／L2／L3 分流（表中沒有的代碼一律 L3）。
- `smpf_mas/decision_package.py`：單一審查包與回覆展開（只展開畫面列名的 issue_id，不自動接受）。
- `smpf_mas/hil_cli.py`：唯讀指令 `python -B -m smpf_mas.hil_cli triage|decision-package RUN_DIR [--gate G2]`。
- `tools/methodology_manifest.py`（方法學不變雜湊清單）、`replay_snapshot.py`（歷史 Gate 重放）、`replay_calc.py`（QFD／SOC 計算重放）、`baseline_metrics.py`。
- 合成案例 `SYN_F_LIBRARY_COMPLETE_V1`（`tools/make_synthetic_case_f_v1.py`；工程測試資料，非研究證據）與 `tools/f1_driver.py`（F 案專用 TEST ONLY 腳本審核人）。

## 驗證
- 專案內新增測試 74 項（1 項因需 R44 備份副本而 skip）通過；方法學雜湊清單 METHODOLOGY INVARIANT，資料包 72／72 與原資料夾相同；`validate-spec` 通過。
- 69 份歷史 Gate 報告重放：新舊引擎結果 100% 相同。
- B1：F 案以真子代理走完 G1–G4 並匯出（副本內，結果見 `backups/candidates/hil_p1_baseline/B1_F1_RESULT.md`）。

# 試行測試 DEVPILOT-TESTG15-AB1B2-V0113-20261123

- 案例：`TEST_G_INTERVIEW15`（real），輸入雜湊 `84db8d0d9bea79d0…`
- 建立：2026-11-23T00:59:59.798+00:00；引擎 0.11.3；程式指紋 `fd7c51d31f6b6e6e…`
- 目的：Development pilot (DEVELOPMENT PILOT TESTING, not formal evaluation), engine 0.11.3, commit 9445373: A vs B1, then B2 memory ablation, on TEST_G_INTERVIEW15 (authentic course-based interview-derived data organized and synthesized by the researcher; RD-PROVENANCE-TESTG15-20261123). Fresh runs; no historical G1 approvals or 25-UR output reused. Supersedes DEVPILOT-TESTG15-AB1-V0113-20261122 (kept untouched as debugging evidence).

## 變體

- **A**（引擎條件 A）：條件 A：單一 LLM 基準（無獨立 QC、Gate、協調治理與條件式人工升級）
- **B1**（引擎條件 B1）：條件 B1：完整 SMPF–MAS（七代理、獨立 QC、G1–G4、協調治理、條件式人工介入）
- **B2**（引擎條件 B2）：條件 B2：B1 僅關閉補充性跨階段記憶查詢（已預定之機制消融）

## 操作

```
python -m smpf_mas pilot start /Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123 --variant <V> --backend claude_code
python -m smpf_mas pilot next /Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123        # 待派送的子代理封包與待人工決策
python -m smpf_mas pilot advance /Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123     # 子代理回答後推進所有執行
python -m smpf_mas pilot record-usage /Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123 --packet <task.json> --total-tokens N --tool-uses N --duration-ms N
python -m smpf_mas pilot collect /Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123     # 快照、指標、公平／消融檢查與報告
python -m smpf_mas pilot verify /Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/DEVPILOT-TESTG15-AB1B2-V0113-20261123      # 完整性與隔離檢查
```

人工決策一律由研究者在本機介面（`python -m smpf_mas ui --runs-dir <variants/V/repNN/runs>`）或自行執行 `python -m smpf_mas decide` 完成；Claude 不代為決定。

## 旗標

- `CONFIG_NOT_FROZEN`：pilot / development comparison, not a formal evaluation (08/03)

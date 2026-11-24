# 試行測試 DEV2-R9-20261123

- 案例：`DEV2_AC_INTERVIEW8`（real），輸入雜湊 `ed238d8a3ee59673…`
- 建立：2026-11-23T09:02:00.267+00:00；引擎 0.12.1；程式指紋 `0581017fd5895e1a…`
- 目的：Round 9: matched A / B1 / B2 development pilot on DEV2_AC_INTERVIEW8 with the committed Round 9 code (branch dev/round9-rootcause-dev2, simulated decisions RD-R9-SIM-*); simulated reviewer decisions only when labelled

## 變體

- **A**（引擎條件 A）：條件 A：單一 LLM 基準（無獨立 QC、Gate、協調治理與條件式人工升級）
- **B1**（引擎條件 B1）：條件 B1：完整 SMPF–MAS（七代理、獨立 QC、G1–G4、協調治理、條件式人工介入）
- **B2**（引擎條件 B2）：條件 B2：B1 僅關閉補充性跨階段記憶查詢（已預定之機制消融）

## 操作

```
python -m smpf_mas pilot start /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123 --variant <V> --backend claude_code
python -m smpf_mas pilot next /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123        # 待派送的子代理封包與待人工決策
python -m smpf_mas pilot advance /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123     # 子代理回答後推進所有執行
python -m smpf_mas pilot record-usage /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123 --packet <task.json> --total-tokens N --tool-uses N --duration-ms N
python -m smpf_mas pilot collect /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123     # 快照、指標、公平／消融檢查與報告
python -m smpf_mas pilot verify /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123      # 完整性與隔離檢查
```

人工決策一律由研究者在本機介面（`python -m smpf_mas ui --runs-dir <variants/V/repNN/runs>`）或自行執行 `python -m smpf_mas decide` 完成；Claude 不代為決定。

## 旗標

- `CONFIG_NOT_FROZEN`：pilot / development comparison, not a formal evaluation (08/03)

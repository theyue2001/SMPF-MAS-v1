# 試行測試 DEV2-FRESH-R6B2-20261123

- 案例：`DEV2_AC_INTERVIEW8`（real），輸入雜湊 `ed238d8a3ee59673…`
- 建立：2026-11-23T01:21:26.016+00:00；引擎 0.12.1；程式指紋 `18b024633a4dbd6f…`
- 目的：Round 6B-2: second fresh DEVELOPMENT run with human SOC rating review enabled; simulated decisions only, labelled

## 變體

- **B1**（引擎條件 B1）：條件 B1：完整 SMPF–MAS（七代理、獨立 QC、G1–G4、協調治理、條件式人工介入）

## 操作

```
python -m smpf_mas pilot start /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123 --variant <V> --backend claude_code
python -m smpf_mas pilot next /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123        # 待派送的子代理封包與待人工決策
python -m smpf_mas pilot advance /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123     # 子代理回答後推進所有執行
python -m smpf_mas pilot record-usage /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123 --packet <task.json> --total-tokens N --tool-uses N --duration-ms N
python -m smpf_mas pilot collect /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123     # 快照、指標、公平／消融檢查與報告
python -m smpf_mas pilot verify /Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123      # 完整性與隔離檢查
```

人工決策一律由研究者在本機介面（`python -m smpf_mas ui --runs-dir <variants/V/repNN/runs>`）或自行執行 `python -m smpf_mas decide` 完成；Claude 不代為決定。

## 旗標

- `CONFIG_NOT_FROZEN`：pilot / development comparison, not a formal evaluation (08/03)

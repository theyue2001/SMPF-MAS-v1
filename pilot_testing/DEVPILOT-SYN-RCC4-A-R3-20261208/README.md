# 試行測試 DEVPILOT-SYN-RCC4-A-R3-20261208

- 案例：`SYN_R3_LAUNDRY_RCC4`（synthetic），輸入雜湊 `29cdb61bb06a2dd6…`
- 建立：2026-12-08T01:32:31.296+00:00；引擎 0.30.0；程式指紋 `50b42c151fa5f68b…`
- 目的：DEVELOPMENT synthetic condition-A development test (single LLM baseline, R3 v3, R-A1); not formal; no B1

## 變體

- **A**（引擎條件 A）：條件 A：單一 LLM 基準（無獨立 QC、Gate、協調治理與條件式人工升級）

## 操作

```
python -m smpf_mas pilot start /Users/adat/SMPF-MAS-v1/pilot_testing/DEVPILOT-SYN-RCC4-A-R3-20261208 --variant <V> --backend claude_code
python -m smpf_mas pilot next /Users/adat/SMPF-MAS-v1/pilot_testing/DEVPILOT-SYN-RCC4-A-R3-20261208        # 待派送的子代理封包與待人工決策
python -m smpf_mas pilot advance /Users/adat/SMPF-MAS-v1/pilot_testing/DEVPILOT-SYN-RCC4-A-R3-20261208     # 子代理回答後推進所有執行
python -m smpf_mas pilot record-usage /Users/adat/SMPF-MAS-v1/pilot_testing/DEVPILOT-SYN-RCC4-A-R3-20261208 --packet <task.json> --total-tokens N --tool-uses N --duration-ms N
python -m smpf_mas pilot collect /Users/adat/SMPF-MAS-v1/pilot_testing/DEVPILOT-SYN-RCC4-A-R3-20261208     # 快照、指標、公平／消融檢查與報告
python -m smpf_mas pilot verify /Users/adat/SMPF-MAS-v1/pilot_testing/DEVPILOT-SYN-RCC4-A-R3-20261208      # 完整性與隔離檢查
```

人工決策一律由研究者在本機介面（`python -m smpf_mas ui --runs-dir <variants/V/repNN/runs>`）或自行執行 `python -m smpf_mas decide` 完成；Claude 不代為決定。

## 旗標

- `SYNTHETIC_CASE`：engineering smoke test only, not research evidence
- `CONFIG_NOT_FROZEN`：pilot / development comparison, not a formal evaluation (08/03)

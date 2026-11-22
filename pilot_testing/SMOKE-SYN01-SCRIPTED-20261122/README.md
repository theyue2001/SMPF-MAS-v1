# 試行測試 SMOKE-SYN01-SCRIPTED-20261122

- 案例：`SYN_A_SLEEP`（synthetic），輸入雜湊 `1dc5a962e4dd389a…`
- 建立：2026-11-22T03:06:56.908+00:00；引擎 0.10.1；程式指紋 `272c92f1fd1a86d0…`
- 目的：technical smoke test of the pilot environment (synthetic, scripted answers)

## 變體

- **A**（引擎條件 A）：條件 A：單一 LLM 基準（無獨立 QC、Gate、協調治理與條件式人工升級）
- **B1**（引擎條件 B1）：條件 B1：完整 SMPF–MAS（七代理、獨立 QC、G1–G4、協調治理、條件式人工介入）
- **B2**（引擎條件 B2）：條件 B2：B1 僅關閉補充性跨階段記憶查詢（已預定之機制消融）
- **X_semantic_qc_off**（引擎條件 B1）：探索性變體：B1 僅關閉「語意品質審查（smpf-quality-checker，G1–G3）」（非預定消融，結果僅供探索）

## 操作

```
python -m smpf_mas pilot start /Users/adat/SMPF-MAS-v1/pilot_testing/SMOKE-SYN01-SCRIPTED-20261122 --variant <V> --backend claude_code
python -m smpf_mas pilot next /Users/adat/SMPF-MAS-v1/pilot_testing/SMOKE-SYN01-SCRIPTED-20261122        # 待派送的子代理封包與待人工決策
python -m smpf_mas pilot advance /Users/adat/SMPF-MAS-v1/pilot_testing/SMOKE-SYN01-SCRIPTED-20261122     # 子代理回答後推進所有執行
python -m smpf_mas pilot record-usage /Users/adat/SMPF-MAS-v1/pilot_testing/SMOKE-SYN01-SCRIPTED-20261122 --packet <task.json> --total-tokens N --tool-uses N --duration-ms N
python -m smpf_mas pilot collect /Users/adat/SMPF-MAS-v1/pilot_testing/SMOKE-SYN01-SCRIPTED-20261122     # 快照、指標、公平／消融檢查與報告
python -m smpf_mas pilot verify /Users/adat/SMPF-MAS-v1/pilot_testing/SMOKE-SYN01-SCRIPTED-20261122      # 完整性與隔離檢查
```

人工決策一律由研究者在本機介面（`python -m smpf_mas ui --runs-dir <variants/V/repNN/runs>`）或自行執行 `python -m smpf_mas decide` 完成；Claude 不代為決定。

## 旗標

- `SYNTHETIC_CASE`：engineering smoke test only, not research evidence
- `CONFIG_NOT_FROZEN`：pilot / development comparison, not a formal evaluation (08/03)

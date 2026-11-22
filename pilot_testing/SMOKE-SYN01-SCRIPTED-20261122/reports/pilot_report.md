# 試行測試報告：SMOKE-SYN01-SCRIPTED-20261122

- 案例：`SYN_A_SLEEP`（synthetic）；輸入雜湊 `1dc5a962e4dd389a…`
- 產生時間：2026-11-22T03:06:58.143+00:00；引擎 0.10.1；程式指紋 `272c92f1fd1a86d0…`
- 主對話宣告模型：claude-opus-5-5；子代理宣告：inherit
- 性質：pilot / development testing; not a formal evaluation and not empirical validation

> 本報告只描述各執行的狀態與指標，不判定哪個條件較好；正式指標依 08/03 預先登錄。專家評分另行處理，目前**尚未施測**。

## 1. 變體與執行狀態

| 變體 | 引擎條件 | 角色 | run_id | 狀態 | 階段 | 失敗階段 |
|---|---|---|---|---|---|---|
| A r1 | A | single_llm_baseline | `RUN-20261122T030656-ca1aef` | completed | completed | — |
| B1 r1 | B1 | full_mas | `RUN-20261122T030656-f90c57` | completed | completed | — |
| B2 r1 | B2 | preregistered_ablation | `RUN-20261122T030656-341139` | completed | completed | — |
| X_semantic_qc_off r1 | B1 | exploratory_ablation | `RUN-20261122T030657-c9be1e` | completed | completed | — |

## 2. 輸出數量與證據可追溯性

| 變體 | UR | DR | SOC | 排序 DR | 可追溯（嚴格） | 可追溯（寬鬆） | 連結層級 | 無有效證據項目 |
|---|---|---|---|---|---|---|---|---|
| A r1 | 3 | 3 | 3 | 3 | 9/9 (1.000) | 9/9 (1.000) | 19/19 (1.000) | 0/9 (0.000) |
| B1 r1 | 3 | 3 | 3 | 3 | 9/9 (1.000) | 9/9 (1.000) | 19/19 (1.000) | 0/9 (0.000) |
| B2 r1 | 3 | 3 | 3 | 3 | 9/9 (1.000) | 9/9 (1.000) | 19/19 (1.000) | 0/9 (0.000) |
| X_semantic_qc_off r1 | 3 | 3 | 3 | 3 | 9/9 (1.000) | 9/9 (1.000) | 19/19 (1.000) | 0/9 (0.000) |

項目範圍：B＝目前有效的 Gate 核准快照；A＝最終階段輸出（08/03 操作定義見 metrics.json）。

## 3. 治理、拒答與人工介入

| 變體 | Gate 檢查 | 升級人工 | 人工決策 | 退回代理 | 預先登錄紀錄 | UR abstain | 關係 null | SOC 構面 null | k 候選 abstain | 錯誤事件 |
|---|---|---|---|---|---|---|---|---|---|---|
| A r1 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 |
| B1 r1 | 7 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 0 | 0 |
| B2 r1 | 7 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 0 | 0 |
| X_semantic_qc_off r1 | 7 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 0 | 0 |

條件 A 依設計沒有 Gate 與人工升級（08/04），其欄位為 0 不代表缺陷；拒答是否適當需人工標註（08/03）。

## 4. 執行時間與資源

| 變體 | 牆鐘（秒） | 後端呼叫 | 等待子代理（秒） | 等待人工（秒） | 已轉錄 token | 轉錄涵蓋 | 成本 |
|---|---|---|---|---|---|---|---|
| A r1 | 0.6 | 5 | 0.5 | 0.0 | 0 | 5/5 | 不計算 |
| B1 r1 | 1.0 | 8 | 0.8 | 0.1 | 0 | 8/8 | 不計算 |
| B2 r1 | 1.1 | 8 | 0.8 | 0.1 | 0 | 8/8 | 不計算 |
| X_semantic_qc_off r1 | 0.6 | 5 | 0.5 | 0.1 | 0 | 5/5 | 不計算 |

Token 只記錄 Claude Code 對每次子代理呼叫回報、由主對話轉錄的數值（`pilot record-usage`），引擎執行日誌的 token 欄位維持 null，任何缺漏都不估算（OD-17）；訂閱方案沒有逐次計價，成本不計算。牆鐘包含等待子代理派送與等待人工的時間。

## 5. 公平比較與消融完整性

- **公平比較（A／B1／B2）**：`fair_with_flags`
  - 標記：in_run_importance: importance ratings (k_i) were added by a human during a MAS run; condition A has no such channel (OD-13)
  - 標記：importance_k_sources: the k_i that entered QFD come from different sources across conditions (e.g. AI candidates accepted by a person in B vs used unreviewed in A, or user ratings in only some runs); the comparison is not like-for-like on importance
  - 標記：ai_importance_unvalidated: some k_i are AI candidates from an unratified rubric; their validity against real research data has not been tested (RD-G2IMP-20261113)
  - 標記：config_frozen: config is not frozen: engineering / pilot comparison only, not a formal evaluation (08/03)
  - 標記：model_identity: only the declared subagent model ('inherit') is recorded; Claude Code does not report the exact model version (OD-9)
  - 標記：synthetic_data: synthetic case and/or synthetic test reviewer decisions: engineering test only, not research evidence
- **機制消融完整性（B1 vs B2，僅補充性記憶查詢不同）**：`pass`
- **探索性變體 X_semantic_qc_off**（關閉 semantic_qc；研究者決議 synthetic-case engineering test (no researcher decision needed)）：`pass`；非預定消融，只供探索

## 6. 跨執行指標

- A_vs_B1：未計算（不同 LLM 執行的 UR/DR 編號不代表同一項目，需人工對齊檔）。
- B1_vs_B2：未計算（不同 LLM 執行的 UR/DR 編號不代表同一項目，需人工對齊檔）。

## 7. 預先登錄狀態與旗標

- SOC 權重：已預先登錄；α/β：已預先登錄；最終方法決策：已預先登錄
- `SYNTHETIC_CASE`：engineering smoke test only, not research evidence
- `CONFIG_NOT_FROZEN`：pilot / development comparison, not a formal evaluation (08/03)

## 8. 條件之間依設計存在的差異

- A 由同一個 smpf-single-llm 子代理依序完成全部任務；B 由六個領域／品質子代理分工（08/04）。
- A 的任務封包不含 MAS 角色規格（04_Agent_Roles_and_Permissions），其餘指令、規則段落、輸入與輸出 Schema 相同。
- A 沒有獨立 QC、Stage Gate、協調治理與條件式人工升級；交接或計算失敗即記為 failed，不重試（OD-12）。
- A 的 k_i 只採用狀態為 valid 的 AI 候選（標示 ai_candidate_unreviewed），B 預設由人逐筆接受（OD-28、OD-25）。
- A 不經 G1 核准，交給第二階段的是自身非 abstain 的 UR；B 交的是 G1 核准集合。
- B 的 SOC 候選分數在 G3 需人工核准（預設 all_candidates，OD-3）；A 直接使用候選分數。
- 每個封包都是新的子代理對話；兩條件都只靠 Shared Memory 與結構化交接取得前階段結果。
- 子代理宣告 model: inherit，實際模型取決於派送子代理的主對話；無法設定 temperature／seed（OD-9、OD-18）。

## 9. 專家評估

- 狀態：**尚未施測**（`expert_evaluation/` 佔位檔維持空白；系統不填寫、不估計任何專家分數）。

## 10. 檔案

- 每個執行的完整快照：`collected/<變體>/repNN/snapshot.json`（各階段輸出原文與雜湊、關係矩陣、SOC、h/Q/S/M/P 與三種排序、證據引用、Gate 報告、人工決策、錯誤、任務時間、token 轉錄）
- 表格（UTF-8，可直接以 Excel 開啟）：`collected/tables/*.csv`
- 檢查結果：`reports/fairness_primary.json`、`reports/ablation_B1_B2.json`、`reports/exploratory_variant_checks.json`
- 凍結紀錄：`pilot_manifest.json`、`environment/`、`pilot_ledger.jsonl`、`usage/usage_ledger.jsonl`

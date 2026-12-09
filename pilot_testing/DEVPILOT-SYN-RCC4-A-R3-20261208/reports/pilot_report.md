# 試行測試報告：DEVPILOT-SYN-RCC4-A-R3-20261208

- 案例：`SYN_R3_LAUNDRY_RCC4`（synthetic）；輸入雜湊 `29cdb61bb06a2dd6…`
- 產生時間：2026-12-08T02:17:24.029+00:00；引擎 0.30.0；程式指紋 `50b42c151fa5f68b…`
- 主對話宣告模型：claude-opus-5-5；子代理宣告：inherit
- 性質：pilot / development testing; not a formal evaluation and not empirical validation

> 本報告只描述各執行的狀態與指標，不判定哪個條件較好；正式指標依 08/03 預先登錄。專家評分另行處理，目前**尚未施測**。

## 1. 變體與執行狀態

| 變體 | 引擎條件 | 角色 | run_id | 狀態 | 階段 | 失敗階段 |
|---|---|---|---|---|---|---|
| A r2 | A | single_llm_baseline | `RUN-20261208T013505-eab4dd` | stopped | stage1_selfcheck | — |

## 2. 輸出數量與證據可追溯性

| 變體 | UR | DR | SOC | 排序 DR | 可追溯（嚴格） | 可追溯（寬鬆） | 連結層級 | 無有效證據項目 |
|---|---|---|---|---|---|---|---|---|
| A r2 | 13 | 0 | 0 | 0 | 13/13 (1.000) | 13/13 (1.000) | 15/15 (1.000) | 0/13 (0.000) |

項目範圍：B＝目前有效的 Gate 核准快照；A＝最終階段輸出（08/03 操作定義見 metrics.json）。

## 3. 治理、拒答與人工介入

| 變體 | Gate 檢查 | 升級人工 | 人工決策 | 退回代理 | 預先登錄紀錄 | UR abstain | 關係 null | SOC 構面 null | k 候選 abstain | 錯誤事件 |
|---|---|---|---|---|---|---|---|---|---|---|
| A r2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |

條件 A 依設計沒有 Gate 與人工升級（08/04），其欄位為 0 不代表缺陷；拒答是否適當需人工標註（08/03）。

### 模擬值標示（與訪談證據分開）

| 變體 | 人工決策 | 其中模擬決策 | 模擬 SOC 格 |
|---|---|---|---|
| A r2 | 0 | 0 | 0 |

模擬決策（reviewer_role＝simulated_*）與模擬 SOC 格只為測試技術流程：不是訪談資料、不是研究者核准、也不是依證據的評分；含模擬格的 S／M／P 排序只是開發固定件。訪談證據本身與此無關。（舊版快照沒有這項紀錄時顯示「—」。）

## 4. 執行時間與資源

| 變體 | 牆鐘（秒） | 後端呼叫 | 等待子代理（秒） | 等待人工（秒） | 已轉錄 token | 轉錄涵蓋 | 成本 |
|---|---|---|---|---|---|---|---|
| A r2 | 2535.5 | 7 | 2503.1 | 0.0 | 716332 | 7/7 | 不計算 |

Token 只記錄 Claude Code 對每次子代理呼叫回報、由主對話轉錄的數值（`pilot record-usage`），引擎執行日誌的 token 欄位維持 null，任何缺漏都不估算（OD-17）；訂閱方案沒有逐次計價，成本不計算。牆鐘包含等待子代理派送與等待人工的時間。

## 5. 公平比較與消融完整性

- 公平比較：少於兩個主要條件已執行，未檢查。

## 6. 跨執行指標

- 無可比較的執行配對。

## 7. 預先登錄狀態與旗標

- SOC 權重：已預先登錄；α/β：已預先登錄；最終方法決策：已預先登錄
- 排序政策（R3，D01／D02；研究者預登錄）：Step 12 乘法式 M 為主要且最終排序；Step 13 加權加法式 P 為補充，基準 α/β＝50/50，另固定產生五組敏感度 10/90、30/70、50/50、70/30、90/10（α 為 QFD 權重）；QFD-only 為比較排序；SOC 權重由研究者依案例事前核定，A 與 B1 相同。執行中無人選擇方法或更改權重。
- 資料來源標示（研究者宣告）：未宣告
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

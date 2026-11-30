# 事故證據保全副本｜v0.11.3 TEST_G pilot（2026-11-23）

**DEVELOPMENT 證據；僅限本機，不得推送到任何遠端；不得提供給正式分析代理。**
內含 TEST_G_INTERVIEW15 的去識別訪談衍生文字（真實課程訪談來源）與模擬決定。

## 來源
- 原件位置：`/Users/adat/SMPF-MAS-v1-pilot-v0113p2/pilot_testing/`。這是鎖定的 worktree，原件位於 detached HEAD `9445373`（引擎 0.11.3），從未納入 git。
- 複製日期：2026-11-30。依使用者同意，以 `cp -Rp` 只讀複製，原件未修改。
- `SOURCE_SHA256SUMS.txt` 是在原件上計算的雜湊，共 259 個檔案。複製後已在 `original/` 逐檔核對，全部一致。

## 對應的已知風險（R3 Phase A §5.1）
| 風險 | 證據 |
|---|---|
| 1 未准副檔：verifier 未偵測 | `original/DEVPILOT-TESTG15-AB1B2-V0113-20261123-R2/variants/B1/rep01/runs/TEST_G_INTERVIEW15/B1/RUN-20261123T020811-32a2ed/agent_tasks/soc_evaluator__evaluate_soc__a1__2c43e4bf/output.json.tmpnote` |
| 4 已消耗輸出被覆寫：verify 仍回報 ok | `original/INCIDENT-PILOT-CONCURRENCY-20261123.md`；受影響 pilot 為 `original/DEVPILOT-TESTG15-AB1B2-V0113-20261123/`（A `RUN-20261123T010002-258ccb`、B1 `RUN-20261123T010003-330245`，已標 PROVENANCE_COMPROMISED） |

## 使用限制
- 這份副本只作為歷史證據，不可續跑，也不可作為比較結果。`run.json` 內的絕對路徑仍指向原件位置。
- 驗證方式：
  ```
  cd original && shasum -a 256 -c ../SOURCE_SHA256SUMS.txt
  ```
- R3 驗收（T05、T06–T08）必須在新引擎上用合成 fixture 實測，**不能**以這份歷史紀錄代替。

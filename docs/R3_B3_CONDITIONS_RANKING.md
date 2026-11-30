# R3 B3｜條件與排序政策（引擎 0.15.0）

2026-11-30｜DEVELOPMENT｜分支 `dev/r3-integration`｜依據 `RD-R3-SHEET-20261130`（D1-1：B3–B8 全部核准）

**規格**：
- 實驗二控制規範 v0.5-R3，`02_實驗控制/06` 的 D01、D02。
- v0.5 範圍決議：取消實驗三，也沒有 B2 正式條件。
- `05` 的 T13。

**沒有改動**：公式（`smpf_scoring.py` 雜湊仍為 `c2edfc6a…`）、量尺、SOC 權重值、Gate 門檻。`allow_formal_run=false`。

## 1. 怎麼啟用

R3 是逐 run 選用的規則修訂。設定檔寫 `rule_revision: "R3"`，建立 run 時連同設定存進 `run.json`，執行中不再變動。舊規則集建立的 run 維持原本行為（LEGACY），不會被改寫。

R3 設定必須同時符合以下條件，否則在建立任何東西之前就拒絕：

| 欄位 | 要求 | 原因 |
|---|---|---|
| `handbook_rules`、`rules_overlay` | `v0.10.8`、`v0.10.10` | R3 疊加在最新規則集之上 |
| `evaluation_mode` | 必須宣告 `DEVELOPMENT` 或 `FORMAL` | 避免落入「未宣告」狀態 |
| `soc_weights_approval` | 必填 | D02：SOC 權重由研究者依案例事前核定，A 與 B1 相同 |
| `ranking_policy_registration` | 必填：`registration_id`、`policy_id`（`R3-RANKING-D01-D02-v1`）、`registered_by_role`（`researcher`；合成案例可用 `synthetic_test_reviewer`）、`registered_by`、`registered_at`，可加 `note` | 研究者預登錄的排序政策紀錄，取代設計團隊的方法決策 |
| `method_decision`、`integration_weights_approval`、`sensitivity_alphas` | **不可出現** | 由登錄紀錄推導，或由 D02 固定 |

登錄紀錄不能含其他欄位，例如方法、α/β、敏感度組合；這些都由 D01、D02 固定，不是每個 run 各自登錄。

合成案例的開發設定在 `configs/synthetic_r3_engineering_test.json`，只供工程測試。

## 2. R3 下的行為

**條件**：
- 只有 A 與 B1。R3 的 run 或 pilot 要用 B2，一律拒絕。
- 宣告為正式（`formal_evaluation` 或 `evaluation_mode: FORMAL`）的 run，即使不是 R3，也拒絕 B2。
- 舊規則集的開發設定仍可明確指定 B2，供歷史比較用。
- `experiment --conditions`、`pilot init --variants` 以及函式庫 `init_pilot` 的預設，都由 A,B1,B2 改為 **A,B1**。

**實驗三**：新 pilot 的專家評估佔位檔不再建立 `interaction_review_ess`（ESS）空槽。舊 pilot 的佔位檔不變，`pilot verify` 仍以建立時的雜湊比對。

**排序（D01、D02）**：

| 項目 | R3 的做法 |
|---|---|
| 主要且最終排序 | Step 12 乘法式 M |
| Step 13 加權加法式 P | 補充排序，基準 α/β＝0.5/0.5 |
| 敏感度 | 固定五組 α＝0.1、0.3、0.5、0.7、0.9（β＝1−α），A 與 B1 都會產生 |
| 比較排序 | QFD-only |
| 最終方法由誰決定 | 建立 run 時，引擎依研究者的登錄紀錄寫入兩筆紀錄：Step 13 基準權重（0.5/0.5），以及最終方法（M）。兩筆都標明是研究者預登錄的排序政策，不是設計團隊決策 |

**執行中**：
- 沒有人選擇方法：G4 不再出現 `METHOD_SELECTION_REQUIRED`。
- 拒絕提交 `method_decision`、`integration_weights_approval`、`soc_weights_approval`。
- 預登錄的政策不指向任何特定排序結果，所以上游變更使 G4 失效時，也不會被標成 `METHOD_DECISION_STALE`。

**標示**：
- `stage4/prioritization` 的狀態寫為 `final_method_from_preregistered_ranking_policy`，不再寫 `final_method_selected_by_design_team`。
- `run_created` 事件與報告中的排序政策紀錄，是 R3 版本，含政策編號、登錄編號、基準與五組敏感度。

**α 與 β 的讀法**：沿用釘選計算程式的定義 P＝α·Q＋β·S，α 為 QFD 權重。五組 10/90 到 90/10 是對稱的，無論哪一邊在前，產生的五組都相同，只影響標示方式。

## 3. 驗收（`tests/test_r3_b3.py`，10 項，真實引擎、合成案例）

| 驗收 | 內容 | 結果 |
|---|---|---|
| T13：設定與主要排序不一致 | 以下設定都在建立任何東西之前被拒絕：附設計團隊方法決策（M 或 P 都拒）、附其他 α/β、改動敏感度組合、登錄紀錄夾帶方法或基準、`policy_id` 不符、缺登錄、缺 SOC 權重、沒疊加 v0.10.8 與 v0.10.10、未宣告模式、合成角色用在非合成設定、登錄者角色不在允許清單、非 R3 設定夾帶登錄紀錄 | PASS |
| T13：載入 B2 | R3 的 B2 run 被拒，且沒有建立任何 run；R3 的 pilot 指定 B2 被拒，且 pilot 資料夾沒有建立；正式模式也拒絕 B2；舊開發設定仍可用 B2 | PASS |
| B1 端到端 | run 完成；所有 Gate 檢查都沒有方法選擇、方法不符、過期、權重不符等問題，也沒有方法選擇的人工請求；最終方法 M 來自登錄紀錄，版本只有 1；P 基準 0.5/0.5；執行中提交方法、α/β、SOC 權重都被拒 | PASS |
| A 端到端 | A 帶著同一份登錄紀錄完成；最終方法 M；P 基準 0.5/0.5；五組敏感度齊全 | PASS |
| 獨立重算 | 測試檔以純算術重算 QFD-only、M、P（0.5/0.5）的競賽排名，以及五組敏感度的 P 排名；全部與引擎儲存的結果一致，最終順序與 M 相同。A、B1 各做一次 | PASS |
| 預設與實驗三 | CLI 與 pilot 預設為 A,B1；新 pilot 沒有 ESS 空槽；R3 pilot 的預登錄檢查沒有缺項 | PASS |

**T13 的其他部分**：
- **改規則、公式、設定被拒**：執行套件內由權限 deny 規則與工具守門擋下，已在 B2 驗收（T02、T04）。
- **正式入口不啟動**：仍由 `allow_formal_run=false` 擋住。

**回歸**：共 1185 tests OK（skipped=5）。

## 4. 不在 B3 範圍（之後的工作包處理）

| 工作包 | 內容 |
|---|---|
| B4 | R3 的 run 目前仍沿用 v0.10.10 的 k 與 SOC 流程（AI 候選、人工審查）。改為使用者共識評分、`WAITING_USER_RATING`、A7 的模擬共識產生器，屬 B4 |
| B7 | 匯出檔（PDF、Excel）與報告中「設計團隊選擇方法」的文字與框架 |
| B8 | skills、CLAUDE.md、代理定義中的 B2 預設與選法敘述（文件同步） |
| — | `smpf_scoring.select_final_order` 屬釘選計算程式，錯誤訊息仍寫 design team，不改；R3 傳入的是登錄紀錄 |

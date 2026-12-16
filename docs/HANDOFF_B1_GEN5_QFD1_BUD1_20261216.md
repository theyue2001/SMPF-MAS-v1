# 交接：引擎 0.42.0（QFD1 共同規則＋B1-GEN5＋BUD1）— 2026-12-16

分支 `dev/g2-budget-0420-20261216`（自 `dev/cov1-gen4-20261216` @ca10c86 分出；未推送、未併入 main）。DEVELOPMENT；沒有凍結；沒有正式實驗。

## 這一版做了什麼（全部 opt-in；沒有新 config 鍵的設定與 0.41.0 位元組相同）
| 鍵 | 值 | 適用 | 內容 |
|---|---|---|---|
| `r3_qfd_rule` | `QFD1` | A、B1 共同 | 屋頂不確定、0 分、一般負向影響、未驗證一般技術假設只留紀錄、不開真人請求；DR 超過 20 項時 AI 自選並以 `NOT_CARRIED_DR｜標題｜證據 ID｜理由` 記錄未選取者。強制審查標籤 DR 的假設確認、負向影響／技術假設、第 4 類阻擋、證據支持、硬上限不動。 |
| `r3_b1_general_routing` | `B1-GEN5` | 只 B1 | 含 GEN4 全部；G2 修訂範圍＝整份輸出（不再有 R3_REVISION_OUT_OF_SCOPE／R3_SCOPE_EXPANSION_REQUEST）；代理判斷差異（AGENT_REPORTED_CONFLICT）不被同一 DR 的 QFD 紀錄項拖去真人。 |
| `r3_stage_budget` | `BUD1` | 只 B1 | G1 6／G2 6／G3 2／G4 0，全流程 14，階段獨立、不轉移；舊 10／12 上限不再擋；不提供延長；QC 不耗修訂預算；每階段最後版本必補一次 QC（修訂因預算／停滯隔離而結束、且該版沒有完成的語意檢核時），每版只補一次。 |

程式：`smpf_mas/r3_qfd_rule.py`、`r3_stage_budget.py`、`prompts/rules_r3_qfd1.md`、`rules_r3_gen5.md`；修改處見 commit。測試：`tests/test_r3_qfd1_bud1_0420.py`（50 項）＋全回歸 OK（數字見交付報告 04）。

## 還沒做／要研究者做
1. 手冊（受保護資料夾，Claude 不能寫）：`docs/r3_qfd1_bud1_proposed/` 三份提案＋`apply_qfd1_bud1_manual.sh`，由研究者在自己的終端機執行並提交。
2. 套件：`docs/b1_gen5_prep_20261216/build_b1_gen5_package.sh`（`ISO-DEV3-AC-B1-20261216G`），須先套手冊並提交，再由研究者在自己的終端機執行。
3. 新 B 組完整測試要等研究者確認；config：`configs/r3_dev_b1_ac_gen5_20261216.json`；A 對應 config：`configs/r3_dev_ac_cov1_qfd1_20261216.json`（不建新 A 套件，除非研究者要求）。

## 局部重播
`tools/replay/g2_bud_replay.py`：唯讀、不呼叫 LLM、不改歷史輸出。run `RUN-20261216T053920-391599` G2 第 5 次：記錄 49 項待處理（47＋2）→ 新規則下 17 項（最終 QC 後 16）仍需真人，皆為強制審查標籤 DR 的假設確認（7）、其標籤 DR 的技術假設（5）與負向影響（4）。預算：G2 4／6、全流程 10／14（舊：10／10 停止）。

## LLM 使用量
`tools/usage/usage_ledger.py`：execution_log＋headless stream-json 工作階段 → 呼叫數、token、牆鐘時間。兩組比較時用同一方法產生。

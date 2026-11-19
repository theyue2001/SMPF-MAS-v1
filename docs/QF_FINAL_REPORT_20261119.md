# 品質修正與新開發試跑：最終報告（RD-QF-20261119 Phase 8）

日期：2026-11-19｜引擎 0.8.0 → 0.9.0｜所有變更都未 commit
地位：開發試行。只有一次試跑（而且停在 G1），**不構成實證驗證，也不能證明方法較優**。

## 1. 程式變更與修改檔案

新增：
- `smpf_mas/integrity.py`：目前完整性（唯讀）、歷史 Gate、分析狀態、釘選計算重算比對。
- `smpf_mas/issue_registry.py`：單一議題登錄、四種狀態、標記。
- `smpf_mas/versioning.py`：revision_id、export_id、匯出紀錄。
- `smpf_mas/exports/annotate.py`：Excel 儲存格標記、議題登錄、目前完整性工作表。
- `smpf_mas/exports/diagnostic.py`：停在 Gate 時的診斷匯出。
- `tests/test_qf_regression.py`
- `configs/qf_trial_TEST_G_INTERVIEW15.json`

修改：
- `smpf_mas/agents/quality.py`：新 Run 的 Gate 摘要結案判定 `_closure_state`；重檢帳不再使用單獨的「resolved」。
- `smpf_mas/exports/model.py`：`add_quality`
- `smpf_mas/exports/runner.py`：export_id、檔名、`--diagnostic`、匯出紀錄。
- `smpf_mas/exports/xlsx.py`、`pdf.py`：分析狀態取代 FINAL、表格標記、頁尾 ID。
- `smpf_mas/exports/decision_pages.py`：第 2 頁歷史 Gate 與目前完整性、關鍵議題；第 3 頁降低密度；第 4、5、8 頁標記。
- `smpf_mas/csi_reporting.py`、`smpf_mas/exports/xlsx_csi.py`：「已解決」改為「重檢不再出現（未必已修正）」。
- `smpf_mas/cli.py`：`integrity`、`export --diagnostic`。
- `smpf_mas/__init__.py`：0.9.0。
- `tests/test_csi_p0.py`：版本常數。
- `docs/DECISION_REGISTER_SUPPLEMENT.md`：新增 RD-QF 一列。

不變：公式、計算模組（雜湊相同）、七代理、四階段、G1–G4 與大項、提示詞凍結段落、v0.10 資料包（72／72 逐位元組相同）、Run G（52 個檔案雜湊相同）。

## 2. 自動測試

724 項通過（跳過 1 項），其中本輪新增 22 項，涵蓋 12 項必要檢查。詳見 `docs/QF_TEST_RESULTS_20261119.md`，包括開發中失敗過、已修正的 21 項。

## 3. 舊、新議題狀態比較（Run G，同一份資料）

| | 0.8.0 議題帳（CSI080 預覽） | 0.9.0 議題登錄 |
|---|---|---|
| 「已解決」 | 96（重檢時不再出現就算） | 已修正並驗證 46：有修正請求、內容改變、重檢不再出現 |
| 不再出現但修正未證實 | （沒有這一類，全部算已解決） | 48，例如重要度 AI 候選整批接受、語意檢核未再出現但內容沒變 |
| 核准例外 | 97 | 94 |
| 未解決 | 0（四道 Gate 都通過） | **21**（紅 12：DR16 引用 3、引文 9；黃 9：DR12–DR16 SOC 棄權 5 等） |
| 不可豁免卻被豁免 | 3（另列） | 併入「未解決＋紅字」 |
| 結果標籤 | 開發測試｜已決策｜部分結果 | 開發測試｜已決策｜**封鎖／診斷結果**（檔名 `_DIAGNOSTIC`） |

說明：0.8.0 依 (代碼, 對象) 計數，0.9.0 依穩定編號計數，兩者不是一對一，但方向可以比較。0.9.0 不再把「沒再出現」當成「已修正」。

## 4. 是否真的修正（不只是偵測或揭露）

| 問題 | 系統層面（新 Run） | Run G 的資料 |
|---|---|---|
| DR 引用已排除的 DR | 已修正：不可豁免、目前完整性會封鎖、測試通過 | **未修正**：需研究者選方案 A（恢復 DR16）或 B（修訂 DR01、05、09） |
| 歷史 PASS 蓋過目前錯誤 | 已修正 | 已正確顯示：歷史通過、目前封鎖 |
| 議題結案沒有證據 | 已修正：四種狀態 | 已重新分類（46 項已驗證、48 項未證實） |
| SOC 棄權就排除 DR | 已修正（0.8.0 起需設計範圍依據；0.9.0 加上目前完整性檢核） | **未修正**：DR12–DR16 已排除，依據待補或重新處理 |
| 跨階段一致性 | 已修正：重算比對、有效 DR 覆蓋、未評估 DR 不得進排序 | Run G 重算一致 |
| 9 處引文不符 | 已修正：不可豁免、紅字 | **未修正**：已逐筆提出修正文字 |
| 11 項覆蓋問題 | 已修正：重算與四類保留 | **未修正**：已草擬判斷，處置屬研究者 |
| Excel 與 PDF 標示不一致 | 已修正：單一登錄、同一編號 | Run G 副本已重新匯出 |
| 版本識別與 FINAL 標籤 | 已修正 | Run G 副本有 revision／export ID |
| 重要度、關係理由、DR18、DR21 | 只標示，不判斷 | 待研究者 |

## 5. 新試跑

| 項目 | 內容 |
|---|---|
| run_id | `RUN-20261119T014433-72601b`（新的 ID） |
| revision_id | `REV-000-E0A8ECB9`（尚無重檢） |
| export_id | `EXP-20261119T022848-53C609`（診斷匯出） |
| 輸入 | 與 Run G、情境 B 相同的已確認表單與附件：input_hash `84db8d0d9bea79d0`，390 則受訪者原始證據，15 位受訪者 |
| 設定 | `configs/qf_trial_TEST_G_INTERVIEW15.json`，與情境 B 設定逐鍵相同（只差 config_id 與說明）；UR 數量沿用個案決議 RD-ULC-TIER-20261118，只適用本案，不通用化 |
| 規則／提示詞 | `v0.10.7+CSI-0.1-20261118`；`…@v3+csi01+…` |
| 停在 | G1 第 1 次檢核，等待人工決定 `REQ-G1-20261119T022827-7dc494` |
| 允許的決定 | accept、explicitly_not_evaluate、pause、provide_input（`limit_review`）、request_revision |
| G1 議題 | 32 項未解決，都是需要覆核（黃）：待審查 UR 13、語意 QC 14、代理回報衝突 3、情境分析待審 1、UR 數量審查 1。確認錯誤 0；引文、證據編號全部通過 |
| G1 大項 | G1-01 開放 6、G1-02 開放 5、G1-03 通過、G1-04 開放 21 |
| UR 數量 | 25 筆，落在試行規則 21–25 區間：須研究者逐項做 E／S／C／R／Q 審查，而且其他 G1 議題要先結案；不可直接 accept |
| 目前完整性 | 通過（紅 0、黃 0）；分析狀態：封鎖／診斷結果（Run 停在 G1） |
| 整批審查分組 | 24 組（依 UR／DR／共用證據）：`runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b/reports/G1_groups_REQ-G1-20261119T022827-7dc494.md` |

診斷輸出：
- `runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b/exports/SMPF_Quality_House_DIAGNOSTIC.pdf`（3 頁）
- `runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b/exports/SMPF_Results_DIAGNOSTIC.xlsx`

未產出正式的 `SMPF_Results.xlsx`／`SMPF_Quality_House.pdf`：四道 Gate 尚未通過。

## 6. UR 覆蓋、DR 有效性、SOC、排序的變化

| 項目 | Run G | 情境 B（0.8.0） | 新試跑（0.9.0） |
|---|---|---|---|
| 第一次 Stage 1 的 UR 數 | 26 | 28（G1 判為阻擋） | 25（G1 判為需審查） |
| 候選需求 | 52 以上 | 49 | 44 |
| 支持類型 | 9 項非 direct（經 6 輪修訂後） | 27 direct、1 inferred | 24 direct、1 inferred |
| G1 語意 QC 第一輪 | — | 11 項 | 14 項 |
| 引文不符 | 9（完成時仍在） | 0 | 0 |
| UR 覆蓋、DR 有效性、SOC、排序 | 見 `QF_RUN_G_P1_EXAMINATION` | 未到 G2 | **未到 G2，無法比較** |

同一模型、同一輸入跑三次，得到 26、28、25 筆 UR，顯示 Stage 1 的整合粒度有變異。這是單一案例的觀察，不是效度證據。

## 7. 執行時間與模型呼叫

新試跑：
- 牆鐘時間：01:44:33 → 02:28:27 UTC，共 43 分 54 秒，到 G1 請求開出為止。

| 子代理（Claude Code，非付費 API） | 次數 | token | 工具呼叫 | 時間 |
|---|---|---|---|---|
| 情境分析 | 1 | 134,518 | 4 | 417.5 秒 |
| 需求結構化 | 1 | 156,355 | 6 | 1,727.2 秒 |
| 語意 QC（G1） | 1 | 124,657 | 4 | 455.6 秒 |
| 合計 | 3 | 415,530 | 14 | 2,600.3 秒 |

情境 B 同樣三步：145,728／164,095／144,209 token；465.9／1,700.8／463.0 秒。代理退回 0 次，沒有重試。
紀錄：`runs/TEST_G_INTERVIEW15/QF_TRIAL_NOTES/model_calls_RUN-20261119T014433-72601b.json`

## 8. 仍未解決的問題與需要的人工決定

1. **新試跑 G1**：
   - UR 數量逐項審查（25 筆，E／S／C／R／Q）。
   - 14 項語意 QC。
   - 13 項待審 UR。
   - 3 項衝突：提醒強度、同儕可見性、S02 前後說法。
   - 情境分析待審。

   建議先依分組報告整批決定，每項 UR 至多局部修訂一次。
2. **Run G 的 DR16 引用**：選方案 A 或 B（`QF_RUN_G_P1_EXAMINATION_20261119.md` §2）。若選 A，DR16 意義感的處理方式也要決定（涉及 OD-4）。
3. **Run G 的 9 處引文、11 項覆蓋、DR12–DR16 排除依據**：研究者決定是否開 Run G 的修訂版（新 revision），或只作為歷史紀錄。
4. **重要度錨點、DR18 與 DR21 的意義感判準不一致、DR21 設計假設 B、C**：研究者判斷。
5. **規則核准**：CSI-0.1 與 RD-QF 0.9.0 都只是開發試行，尚未核准。
6. **commit**：尚未 commit，等指示。
7. **舊的待辦**：情境 B Run `RUN-20261118T092830-e0a59d` 停在 G1；情境 A 匯入仍待確認。研究者決定是否繼續，或以新試跑取代。

## 9. 是否需要再跑一次試跑

目前不需要另開新 Run。下一步是由研究者在新試跑 `RUN-20261119T014433-72601b` 做 G1 決定，同一個 Run 繼續跑 G2–G4。以下風險只會在 G2 之後出現，0.9.0 的檢核要到那時才能在真實輸出上驗證：DR 互相引用與排除、SOC 棄權、SOC 理由中的引文、計算重算、Excel／PDF 紅黃標記。

只有在 G2–G4 發現新的系統缺陷而修改程式後，才需要再開一個新 Run。

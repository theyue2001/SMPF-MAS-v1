# SMPF–MAS 測試歷程（2026-11-09～2026-11-20）

稽核日期：2026-11-21｜時間：Asia/Taipei

## 0. 判讀規則

- **儲存 log**：專案內有實際的 `unittest` 輸出檔（`Ran N tests …`），可直接查核。
- **文件陳述**：只有文件或 commit 訊息寫出數字，沒有原始輸出。
- **靜態計數**：稽核者以 `git show <commit>:tests/*.py` 計算 `def test_` 定義數，只用來交叉比對，**不代表執行結果**。繼承的測試類別會重跑，所以實際執行數常大於靜態數。
- 本稽核**沒有重新執行任何測試**（依任務指示，不為了產生證據而重跑耗時或會改狀態的流程）。
- 「Ran N tests — OK (skipped=1)」表示 **N−1 項通過、1 項略過**。
- 2026-11-12 的儲存 log 都在**隔離副本**中執行，副本含當時未 commit 的匯入測試（`tests/test_intake_pipeline.py` 38 項，要到 11-13 的 `5b50e23` 才進 git），所以總數不能一對一對應到某個 commit。

## 1. 逐版測試紀錄

| 時間（台北） | 引擎／程式狀態 | 執行範圍 | 結果 | 失敗／錯誤／略過 | 新增測試 | 來源 | 證據強度 | 靜態計數（commit） |
|---|---|---|---|---|---|---|---|---|
| 11-09 | 0.1.0 | 計分模組 | 11 項 | — | — | ENGINEERING_AUDIT.md:61 | 文件陳述 | — |
| 11-09 | 0.3.0 | — | **無紀錄**（Word 報告稱 76 項，任何紀錄皆查無） | — | test_acceptance_fixes | — | 查無 | — |
| 11-09 | 0.3.1 | — | **無紀錄**（Word 報告稱 89 項，查無） | — | test_acceptance_fixtures_v2 | — | 查無 | — |
| 11-09 | 0.4.0 整合 | 全套＋計分 | 257/257；計分 11/11 | — | — | PARALLEL_WORKSTREAMS.md:31 | 文件陳述 | — |
| 11-09 21:09 | 0.4.3 | — | — | — | — | — | — | 283（665e0d3） |
| 11-10 20:56 | 0.4.6 | 全套 | **328/328**，323 秒 | — | — | DEV_PROGRESS.html:194 | 文件陳述 | — |
| 11-11 | 0.4.7 | 全套 | 348 | — | runguard 11 等 | ENGINEERING_AUDIT.md:239 | 文件陳述 | — |
| 11-11 09:32 | 0.4.8 | 全套＋計分 | 362 OK；計分 11/11 | — | +79 定義 | 81540bd 訊息 | 文件陳述（與靜態數一致） | **362**（81540bd） |
| 11-11 09:38 | QC v6 候選副本 | 全套 | **Ran 368 — OK** | 0／0／0 | +6 | backups/candidates/qc_v6_0.4.9_20261111/eval/dev_suite_v6.txt:211-213 | **儲存 log** | — |
| 11-11 | QC-P1 候選副本 | 全套 | 369/369 | — | +7 | QC_P1_EVALUATION_20261111.md:20 | 文件陳述 | — |
| 11-11～12 | SOC 試行（引擎外） | pilot 套件 | 28、54、83、67、85、76、27（合計 420，1 skip） | — | — | SOC_PILOT_D3B_RESULTS_R42 等 | 文件陳述 | — |
| 11-12 15:05 | HIL 副本基準 | 全套 | **Ran 400 — OK** | 0／0／0 | — | backups/candidates/hil_p1_baseline_tests.log | **儲存 log** | — |
| 11-12 15:13 | HIL 副本 | 全套 | **Ran 469 — OK** | 0／0／0 | +69 | hil_p1_t1t2_full_tests.log | **儲存 log** | — |
| 11-12 15:33 | HIL 副本 | 全套 | **Ran 473 — OK** | 0／0／0 | +4 | hil_p1_final_tests.log | **儲存 log** | 436（df43fe6） |
| 11-12 15:41 | P2a 草稿 | 全套 | **Ran 477 — FAILED** | **failures=1**／0／1 | +4 | hil_p2a_tests.log:211-222；失敗項 `test_empty_output_gets_no_qc_and_orphan_is_withdrawn`（0 != 1） | **儲存 log** | — |
| 11-12 15:49 | P2a 修正 | 全套 | **Ran 477 — OK (skipped=1)** | 0／0／1 | — | hil_p2a_tests2.log；e84fb6e 訊息 | **儲存 log** | 440（e84fb6e） |
| 11-12 16:08 | P2b | 全套 | **Ran 482 — OK (skipped=1)** | 0／0／1 | +5 | hil_p1_baseline/p2b_tests.log | **儲存 log** | — |
| 11-12 16:14 | P2b＋P2c | 全套 | **Ran 489 — OK (skipped=1)** | 0／0／1 | +7 | hil_p2bc_tests.log | **儲存 log** | 452（22b5aa0） |
| 11-12 16:47 | 0.4.9 | 全套 | 「515 OK」 | — | — | 45441f4 訊息 | 文件陳述；**與該 commit 的 452 個定義不符**（515 等於 11-13 `5b50e23` 的定義數，表示在含未 commit 檔的工作樹執行） | 452（45441f4） |
| 11-12 | R51 狀態 | 全套 | 「380」，3 個 import 錯誤、1 個 UI 失敗（另一工作階段同時改 UI） | 1／3／— | — | FINAL_STATUS_R51_20261112.md:6 | 文件陳述 | — |
| 11-13 | 0.5.0 | 全套 | 基準 544；3 個模組不加 `-t .` 會失敗 | — | — | G3_EXCLUSION_FIX_20261113.md:43 | 文件陳述 | 515（11-13 10:16 commits） |
| 11-13 15:26 | 0.5.1 | 全套 | 562 OK（commit）；文件另記 561 pass、1 skip | —／—／(1) | test_g3_exclusion 5、test_g2_importance 31 | 2b75ee9 訊息；G3_EXCLUSION_FIX:44 | 文件陳述（與靜態數一致） | **562**（2b75ee9） |
| 11-13 16:06 | 0.5.2 | 全套 | 582 OK, 1 skipped | 0／0／1 | +20（trace 11、numeric 9） | 648c0d8 訊息；R1_TEST_REVIEW:174 | 文件陳述（與靜態數一致） | **582**（648c0d8） |
| 11-17 | 0.6.0 | 模組 | test_rules_v0107 21 | — | 21 | V0107_RULES_IMPLEMENTATION:81 | 文件陳述 | — |
| 11-18 | 0.6.1／0.6.2 | 模組 | g1_partial_revision 20；limit_review 9；pilot_sandbox 8；ur_sensitivity 7 | — | — | V0107…:49；UR_LIMIT_CALIBRATION_PROTOCOL_DRAFT:217 | 文件陳述 | g1_partial 18、ur_sens 8 |
| 11-18 15:10 | 0.7.0 | 全套 | 660 pass（1 skipped） | 0／0／1 | ur_limit_tier 10 | 9726552 訊息 | 文件陳述 | 657（9726552） |
| 11-18 | 0.8.0 | 全套 | 702（11-19 文件稱為 0.9.0 前基準） | — | csi 2／19／12／8 | QF_TEST_RESULTS_20261119.md:5 | 文件陳述 | — |
| 11-19 | 0.9.0 第一次 | 全套 | 702 項中 **8 失敗、13 錯誤**（皆匯出相關） | 8／13／— | — | QF_TEST_RESULTS_20261119.md:10 | 文件陳述 | — |
| 11-19 | 0.9.0 第二次 | 全套 | Ran 724 — OK (skipped=1) | 0／0／1 | +22 | QF_TEST_RESULTS_20261119.md:4,18 | 文件陳述 | — |
| 11-19 | 0.9.1 | 全套 | Ran 748 in 316.330s — OK (skipped=1) | 0／0／1 | +24 | QF_SUBASPECT_TEST_RESULTS_20261119.md:9-13 | 文件陳述 | — |
| 11-19 | 0.9.2 開發中 | 全套 | 3 項既有＋3 項新測試失敗 | 6／—／— | — | QF_G1_RECOVERY_TEST_RESULTS | 文件陳述 | — |
| 11-19 16:38 | 0.9.2 | 全套 | Ran 764 in 295.746s — OK (skipped=1) | 0／0／1 | +16 | QF_G1_RECOVERY_TEST_RESULTS:9；72c7cae 訊息 | 文件陳述 | 748（72c7cae） |
| 11-19 晚 | 0.9.3 | 全套 | 773 通過（skipped 1）；修改前 764 | 0／0／1 | test_post_run_review 7（另 2 項為繼承重跑） | PRR_FINAL_QUALITY_TRIAGE_20261119.md:56 | 文件陳述 | — |
| 11-20 09:52 | 0.9.4 | 全套 | 784 OK（1 skipped） | 0／0／1 | — | **只有** 1883fef 訊息 | 文件陳述 | 762（1883fef） |
| 11-20 上午 | 0.9.5（結案準備） | 全套 | 794 通過（skipped 1） | 0／0／1 | test_closure_prep_095 10 | CLOSURE_PREP_REV016_20261120.md:263-265 | 文件陳述 | — |
| 11-20 上午 | 0.9.5（結案實作） | 全套 | Ran 795 in 338.407s — OK (skipped=1)；另有 31 項局部重跑 | 0／0／1 | — | CLOSURE_IMPL_REV016_20261120.md:151,185 | 文件陳述 | — |
| 11-20 下午 | 0.9.6 | 全套 | Ran 796 — OK (skipped=1)，即 **795 通過、1 略過** | 0／0／1 | — | MR_REVIEW_PREP_REV017_20261120.md:128 | 文件陳述 | — |
| 11-20 17:12 | 0.9.7 | 全套 | 822 項全部通過、1 項略過；修改前 795，+26 屬 CSI-0.2 | 0／0／1 | test_amendment_csi02 | 4e145f4 訊息；CSI02_CHANGE_PLAN_TEST_REPORT:28 | 文件陳述 | 798（4e145f4） |
| 11-20 17:34 | 0.9.7＋Mac 修正 | 全套（macOS） | 824 OK（5 skipped） | 0／0／5 | runguard 2 | c53f83a 訊息 | 文件陳述 | 800（c53f83a） |

## 2. 測試類型對照

| 類型 | 有無 | 說明 |
|---|---|---|
| 單元測試 | 有 | 全部 `tests/test_*.py`；每次引擎修改通常附新測試檔 |
| 回歸測試 | 有 | 全套重跑；`methodology_invariance`、Gate 報告重放（69 份，11-12，文件陳述）、計算重放 |
| 整合測試 | 有 | `test_integration_fixes.py`、`test_g34_exports.py`、`test_qf_regression.py` 等 |
| 端到端測試（合成） | 部分 | 合成 F 於 11-12 在隔離副本完成 G1→G4＋匯出（腳本化 TEST ONLY 決定）；C／D／E 未完成 G4 |
| 端到端測試（TEST_G） | 有（實際執行，不是自動化測試） | 完成 G1–G4 的 Run：36305f、4707f6 副本（11-13）、0e964b（11-18）、72601b（11-19）；中止：fa0f00、e04934、e0a59d |
| 匯出檢核 | 有，全部 pass | 0e964b 17 項 → CSI080 21 → 72601b 21 → PRR 28 → PRC-01 30 → PRC-20261120-01 34；**pass 不等於內容正確**（見缺陷 TG-D62） |
| 雜湊鏈完整性 | 稽核者獨立重算 | 16 份 execution log 全部有效（見 EVIDENCE_INDEX.md §5） |
| 計算可重現性 | 有 | 兩次 `post_run_recheck` 記錄 h、Q 相同、QFD／SOC 未變、公式模組 SHA-256 `c2edfc6a…`；R1 審查文件稱 Q/S/M/P 重算完全一致 |

## 3. 效能與成本資料（只列有紀錄者）

| 項目 | 數值 | 來源 | 強度 |
|---|---|---|---|
| 72601b 第一階段 3 次模型呼叫 | 415,530 tokens | runs/TEST_G_INTERVIEW15/QF_TRIAL_NOTES/model_calls_RUN-20261119T014433-72601b.json（由任務通知轉錄） | 文件陳述 |
| CSI 情境 B 三步驟 | 145,728／164,095／144,209 tokens；465.9／1,700.8／463.0 秒；退回 0、重試 0 | QF_FINAL_REPORT_20261119.md:112 | 文件陳述 |
| 全套測試時間 | 295.7 s（764）、316.3 s（748）、338.4 s（795）；11-12 副本 184–305 s | 各測試文件與儲存 log | 文件陳述／儲存 log |
| QC 首次發現（他案 C v1） | v4 2/16、v5 7/16、v6 9/16、P1 8/16 | backups/candidates/*/aggregate.json、replay/metrics.json | 儲存 JSON |

execution log 的 `duration_ms`、`tokens_in`、`tokens_out` 欄位在 TEST_G 各 Run 中多為空值；本稽核**沒有**也**不能**據此計算每輪 API 成本、正確率或穩定性指標。

## 4. 結論

1. 唯一有原始輸出的測試紀錄集中在 11-11～11-12 的他案工作（368、400、469、473、477 失敗→477、482、489）。TEST_G 期間（11-13～11-20）的所有測試數字都是文件或 commit 訊息陳述。
2. 靜態計數與陳述數字在 0.4.8（362）、0.5.1（562）、0.5.2（582）完全一致；0.4.9 的「515」與該 commit 不符；0.7.0 以後陳述數高於靜態數，與繼承測試重跑一致，但無法逐項證明。
3. Word 報告的「796 通過／1 略過」應更正為「執行 796 項、795 通過、1 略過」；「794 通過」為結案準備文件數字，結案實作文件為「Ran 795」；0.9.4 的 784 項 Word 報告未列；0.3.0「76 項」、0.3.1「89 項」查無紀錄；0.4.6「325 項」與紀錄 328 不符。

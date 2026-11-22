# 證據索引（TEST_G_INTERVIEW15 首次開發試行稽核）

稽核日期：2026-11-21｜所有路徑相對於專案根目錄 `SMPF-MAS-v1/`｜時間：Asia/Taipei

## 1. Git 歷史（全部 21 個 commit；`main`，無 tag、無其他分支；工作樹乾淨）

| Commit | 時間 | 引擎（__init__.py） | 內容摘要 | commit 訊息所述測試 | 靜態 test 定義 |
|---|---|---|---|---|---|
| 665e0d3 | 11-09 21:09:26 | 0.4.3 | 初始 commit（v0.10 套件＋引擎） | — | 283 |
| 7e587f3 | 11-11 09:32:28 | 0.4.3 | 還原 DECISION_REGISTER.md；.gitattributes | — | 283 |
| 81540bd | 11-11 09:32:56 | 0.4.8 | 0.4.4–0.4.8 | 362 OK；計分 11/11 | 362 |
| 1ca807d | 11-12 10:33:09 | 0.4.8 | SOC 試行、合成 E v3、UI | — | 362 |
| df43fe6 | 11-12 15:37:48 | 0.4.8 | HIL 工具、合成 F、專案防護 | — | 436 |
| e84fb6e | 11-12 15:56:17 | 0.4.8 | P2a | 477 OK（隔離副本） | 440 |
| 22b5aa0 | 11-12 16:26:43 | 0.4.8 | P2b／P2c | — | 452 |
| 45441f4 | 11-12 16:47:54 | 0.4.9 | 版本號 | 「515 OK」（與樹不符） | 452 |
| 5b50e23 | 11-13 10:16:01 | 0.4.9 | 匯入單一入口 | — | 514 |
| 50143b9 | 11-13 10:16:01 | 0.4.9 | 非合成案例 SOC 人工評分防護 | — | 515 |
| 9ec9f7c | 11-13 10:16:01 | 0.4.9 | SOC 試行 R43–R53 文件 | — | 515 |
| 1f1dd35 | 11-13 10:16:02 | 0.4.9 | 狀態與決策文件 | — | 515 |
| 2b75ee9 | 11-13 15:26:29 | 0.5.1 | 0.5.0–0.5.1 | 562 OK | 562 |
| b79c5f1 | 11-13 15:26:29 | 0.5.1 | smpf-test-playbook 技能 | — | 562 |
| 648c0d8 | 11-13 16:06:40 | 0.5.2 | 0.5.2 候選（R1 審查） | 582 OK, 1 skipped | 582 |
| 9726552 | 11-18 15:10:04 | 0.7.0 | 0.6.0–0.7.0 | 660 pass（1 skipped） | 657 |
| 72c7cae | 11-19 16:38:23 | 0.9.2 | 0.8.0–0.9.2 | 764 OK（1 skipped） | 748 |
| 1883fef | 11-20 09:52:43 | 0.9.4 | 0.9.3–0.9.4 | 784 OK（1 skipped） | 762 |
| 4e145f4 | 11-20 17:12:27 | 0.9.7 | 0.9.5–0.9.7 | 822 OK（1 skipped） | 798 |
| f3ca1ce | 11-20 17:25:45 | 0.9.7 | 納入 runs/、backups/、data/intake/ | — | 798 |
| c53f83a | 11-20 17:34:44 | 0.9.7 | macOS 可攜性 | 824 OK（5 skipped，macOS） | 800 |

從未單獨 commit 的引擎版本：0.3.0–0.4.2（git 前）、0.4.4–0.4.7、0.5.0、0.6.0、0.6.1、0.6.2、0.8.0、0.9.0、0.9.1、0.9.3、0.9.5、0.9.6。各版內容以 `smpf_mas/__init__.py` 的版本註記為準（文件陳述）。

查詢指令：`git log --reverse --format='%h|%ad|%s' --date=iso`；`git show "<commit>:smpf_mas/__init__.py"`。

## 2. TEST_G Run 與副本

| 目錄（`runs/TEST_G_INTERVIEW15/`） | 建立時間 | 建立引擎 | config_id | 事件數 | 終點 | 人工決定（reviewer_id） |
|---|---|---|---|---|---|---|
| B1/RUN-20261113T012213-fa0f00 | 11-13 09:22:13 | 0.4.9 | interactive-default | 34 | G2 blocked | 2（Mmountain） |
| B1/RUN-20261113T025550-4707f6 | 11-13 10:55:50 | 0.5.0 | interactive-default | 78 | G3 卡住 | 8（mounatin 1、你的代號 7） |
| B1/RUN-20261113T025550-4707f6__FIX051_COPY | （同上；新事件 15:02–15:08） | 0.5.0→0.5.1 | 同上 | 107 | 完成＋匯出 | 11（另加 researcher 3） |
| B1/RUN-20261113T054951-36305f | 11-13 13:49:51 | 0.5.0 | interactive-default | 100 | 完成＋匯出 | 9（你的代號 7、researcher 2） |
| B1/RUN-20261113T082240-e04934 | 11-13 16:22:40 | 0.5.2 | round2-TEST_G_INTERVIEW15-20261113 | 18 | G1 升級後中止 | 0 |
| B1/RUN-20261117T075203-0e964b | 11-17 15:52:03 | 0.6.0 | round2-v0107-TEST_G_INTERVIEW15-20261117 | 246 | 完成＋匯出 | 24（1118_test01） |
| CSI080_PREVIEW/RUN-20261117T075203-0e964b-EXP | 0e964b 的匯出副本 | — | — | 252 | 3 次匯出 | — |
| QF090_PREVIEW/RUN-20261117T075203-0e964b-EXP | 0e964b 的匯出副本 | — | — | 250 | 2 次診斷匯出 | — |
| B1/RUN-20261118T092830-e0a59d | 11-18 17:28:30 | 0.8.0 | csi-scenario-B-TEST_G_INTERVIEW15-20261118 | 18 | G1 升級後未續 | 0 |
| B1/RUN-20261119T014433-72601b | 11-19 09:44:33 | 0.9.0 | qf-trial-TEST_G_INTERVIEW15-20261119 | 208 | 完成＋匯出 | 18（1119test） |
| B1/RUN-20261119T014433-72601b__PRR-20261119-01 | 副本 | — | 同上 | 216 | 4 次診斷匯出 | — |
| B1/RUN-20261119T014433-72601b__PRC-20261119-01 | 副本 | — | 同上 | 223 | PRC-01＋2 次匯出 | ＋事後更正 1（1119test） |
| B1/RUN-20261119T014433-72601b__PRC-20261120-01 | 由 PRC-01 副本分支 | — | 同上 | 228 | PRC-20261120＋1 次匯出 | ＋事後更正 1（1119test） |

每個目錄含 `run.json`、`execution_log.jsonl`、`memory.sqlite`、`agent_tasks/`；完成的 Run 另有 `exports/`、`export_checks/`、`reports/`；PRR／PRC 副本另有 `post_run_review.json`。

Run 目錄外的 TEST_G 工作檔：`runs/TEST_G_INTERVIEW15/` 最上層的 `G1_*`、`G2_*`、`G3_*`、`G4_*`、`method_decision_*`、`importance_review_*`、`targeted_revision*` 檔，以及 `QF_TRIAL_NOTES/`（含 `model_calls_RUN-20261119T014433-72601b.json`、`G1_adjudication_precheck_v4_against_092_72601b.json`）。

## 3. 匯出檔與 SHA-256

| 版本 | 路徑（`runs/TEST_G_INTERVIEW15/`） | SHA-256 |
|---|---|---|
| I-3 PDF | B1/RUN-20261113T025550-4707f6__FIX051_COPY/exports_devtest_engine051/SMPF_Quality_House.pdf | 3e70ced339b6b1521cf39ca5f7ee9372472ab5c0b0031b9191a86295993ab6f2 |
| I-3 XLSX | 同上 SMPF_Results.xlsx | 7498094b8df2a3070d69c4f1de1aa9d2b4ff51c6d5c3b15dea49cc1769bc8992 |
| I-1 PDF | B1/RUN-20261113T054951-36305f/exports/SMPF_Quality_House.pdf | 3d206d51d1b01ee09f84e637e0546b6952b545881e67b7b5d95b259955730374 |
| I-1 XLSX | 同上 SMPF_Results.xlsx | 032f5a22d8abe6cdfc5bc2739532c99b5da635c1379f93be1e47ff5fb2f417ce |
| I-2 PDF | B1/RUN-20261113T054951-36305f/exports_devtest_engine051/SMPF_Quality_House.pdf | 969a7b39db82764b5608e081924cd98c46e81162c9390340fd042370d0ea2d8a |
| I-2 XLSX | 同上 SMPF_Results.xlsx | 43cccf1c415dc2656dd84619a4e7164712bf9f77d5a81bb527235bca94531ade |
| I-4 PDF | B1/RUN-20261113T054951-36305f/exports_r1review_engine052/SMPF_Quality_House.pdf | 8e93896de79800346d9b310fb324fdf33a8f955ce6b089fb14626d066619fae9 |
| I-4 XLSX | 同上 SMPF_Results.xlsx | 0ff1281c08aab97e04369fd946f84d996d71adf5982bb8cd364a4ae25f60b077 |
| **PDF(1)** | B1/RUN-20261117T075203-0e964b/exports/SMPF_Quality_House.pdf | f2bc1aafe41cfbdcb730d8248f7578e084e60339b3683098ca268556a5f01999 |
| PDF(1) XLSX | 同上 SMPF_Results.xlsx | 84f39b8d149226542ee05e08c8107cc2f144a1c7dcbbb2f4b569c857232e82e7 |
| **PDF(2)** | CSI080_PREVIEW/RUN-20261117T075203-0e964b-EXP/exports/SMPF_Quality_House.pdf | c57e007f70bd936bb2e186801f6bd3516693150f1477ce4239efdfd742a08375 |
| PDF(2) XLSX | 同上 SMPF_Results.xlsx | aaf174ae04dc788a190d8a38b26b49c19e19b7a9c86b920295731eec447eeed9 |
| I-7 DIAGNOSTIC PDF | QF090_PREVIEW/RUN-20261117T075203-0e964b-EXP/exports/SMPF_Quality_House_DIAGNOSTIC.pdf | 1c4532c1b0e93db554a1a0771ec20b82c74e1f5de0388e3cc17935445592a56e |
| I-7 DIAGNOSTIC XLSX | 同上 SMPF_Results_DIAGNOSTIC.xlsx | 3f930a96daa9414a754277ae700c990b71efa14935b8a05c358e04f4dcf66933 |
| I-8 DIAGNOSTIC PDF | B1/RUN-20261119T014433-72601b/exports/SMPF_Quality_House_DIAGNOSTIC.pdf | 0875def1f8f80ae84f4ac7f73d20dfcf82b895a0217f880d46a5054aff15f511 |
| I-8 DIAGNOSTIC XLSX | 同上 SMPF_Results_DIAGNOSTIC.xlsx | a1b15c0d7cf494c49d1b95d3be412504b3041340885d716963a01a55324e84ae |
| **PDF(3)** | B1/RUN-20261119T014433-72601b/exports/SMPF_Quality_House.pdf | 589108df3adf06f635780dd20e9ff515c4984fd15014a492a6fab995edf5c9df |
| PDF(3) XLSX | 同上 SMPF_Results.xlsx | d28e3cef8d505022aec34effcc17c622012d660b2c537b3125d8838d9a89b6bb |
| I-10 DIAGNOSTIC PDF | B1/RUN-20261119T014433-72601b__PRR-20261119-01/exports/SMPF_Quality_House_DIAGNOSTIC.pdf | 0afd68f03c20416431a879996dcad55c83cf3f917783f23cf2932caf290689d5 |
| I-10 DIAGNOSTIC XLSX | 同上 SMPF_Results_DIAGNOSTIC.xlsx | 175494fce07b44d45bbee897bc94e85bc454c46d3a33f3c142130f567abd4bbe |
| **PDF(4)** | B1/RUN-20261119T014433-72601b__PRC-20261119-01/exports/SMPF_Quality_House.pdf | 5335e1614a6465b4e95db291b414759b66c0a8b7e78a6585ddc5934908612a5c |
| PDF(4) XLSX | 同上 SMPF_Results.xlsx | 3e3b5de607ad04c0f6b0069ca3f1bf356a7d20db5cf56fc3e719fb4ad286ceed |
| **PDF(5)** | B1/RUN-20261119T014433-72601b__PRC-20261119-01/exports_v095_unified_20261120/SMPF_Quality_House.pdf | 61980099a93a388d3a640d28552e5b259c56cb8d0ae7b4243617b22b991286dd |
| PDF(5) XLSX | 同上 SMPF_Results.xlsx | af126622ac18d6971fcd69d78faefe3427f6740a36b796bf3dc755fdb6fa83c4 |
| PDF(5) 複本 | B1/RUN-20261119T014433-72601b__PRC-20261120-01/exports_v095_unified_20261120/（PDF 與 XLSX） | 與 PDF(5) 相同 |
| **PDF(6)** | B1/RUN-20261119T014433-72601b__PRC-20261120-01/exports/SMPF_Quality_House.pdf | d9904a3ad6142260438aad06f6ccee5c5ce56bd4e3b1f4a0d7527a7336cba178 |
| PDF(6) XLSX | 同上 SMPF_Results.xlsx | 9f0e8cb40a10e5966a4dde6fb531372dc650d157d36b22441d99b8d7915a9300 |

每份 0.9.0 之後的匯出另有 `export_checks/export_record_<EXPORT_ID>.json`（含 revision_id、export_id、各檔 sha256、議題計數）與 `export_check_<時間>.json`（檢查項目、結果）。被覆蓋的匯出（I-6、I-9 三次）只剩 export_record 與 log 事件。

## 4. 關鍵 execution log 事件（Run＋seq）

| 事件 | Run | seq | 時間（台北） |
|---|---|---|---|
| G1 由 Mmountain 接受 | fa0f00 | 15 | 11-13 09:40:34 |
| IMPORTANCE_MISSING 阻擋 | fa0f00 | 27-34 | 11-13 09:45–09:49 |
| G3 排除死路 | 4707f6 | 74-78 | 11-13 13:45:03 |
| G3 排除回送 G2（0.5.1） | FIX051_COPY | 79-90 | 11-13 15:02:39 |
| 第一份完整 TEST_G 匯出 | 36305f | 99 | 11-13 14:36:52 |
| G2 語意 QC 只讀取部分證據 | 0e964b | 169 | 11-18 14:33 |
| DR12–DR16 明確不評估 | 0e964b | 205 | 11-18 14:49:23 |
| G2 重檢接受 DR16 引用與 UR14／UR16 無覆蓋 | 0e964b | 212 | 11-18 14:52:49 |
| G4 強制覆核清單（DR15 掉出） | 0e964b | 233 | 11-18 14:58:12 |
| limit_review RD-G1-LIMREV-20261118 | 0e964b | 149 | 11-18 14:14:55 |
| PDF(1) 匯出 | 0e964b | 245-246 | 11-18 15:01:24 |
| 診斷匯出 REV-000 | 72601b | 19 | 11-19 10:28:49 |
| 傳輸防護擋下 revise_needs ×3 | 72601b | 26、32、39 | 11-19 11:40:16–17 |
| g1_revision_context_restored | 72601b | 47 | 11-19 13:10:13 |
| LIMITREV-72601b-1119 | 72601b | 128 | 11-19 14:36:54 |
| UR21 k 由 Claude 起草 | 72601b | 157 | 11-19 15:39:51 |
| 強制覆核清單「本試行尚未另行覆核」 | 72601b | 195 | 11-19 16:34:11 |
| RD-G4-METHOD-20261119 | 72601b | 200 | 11-19 16:34:59 |
| PDF(3) 匯出 | 72601b | 207-208 | 11-19 16:35:16 |
| REV-015-0BC5FACB ×3、REV-015-83C9F64E | PRR-20261119-01 | 209-216 | 11-19 17:16–17:26 |
| PRC-20261119-72601b-01（14 項） | PRC-20261119-01 | 217-219 | 11-20 09:18:28 |
| PDF(4)、PDF(5) 匯出 | PRC-20261119-01 | 220-223 | 11-20 09:20:26、10:04:05 |
| PRC-20261120-72601b-01（11 項）、G4-RC-0.2 採用 | PRC-20261120-01 | 224-226 | 11-20 11:03:38 |
| PDF(6) 匯出 | PRC-20261120-01 | 227-228 | 11-20 11:03:44 |

## 5. 稽核者獨立執行的檢查

| 檢查 | 方法 | 結果 |
|---|---|---|
| execution log 雜湊鏈 | 以標準函式庫重寫 `smpf_mas/execlog.py` 的驗證（`sha256(prev_hash + canonical_json(body))`），未載入引擎 | 16 份全部有效（TEST_G 13 份、DEV2 2 份、合成 E 1 份） |
| 副本前綴 | 比對副本與來源 Run 的逐筆 hash | FIX051、PRR-01、PRC-01、PRC-20261120-01 皆為來源 log 的完全相同前綴；PRC-20261120-01 前 223 筆與 PRC-01 相同 |
| 計算模組 | `shasum -a 256 03_QFD_SOC_Scoring/smpf_scoring.py`；git log | `c2edfc6a…`；自 665e0d3 起未改；等於所有 Run 的 `scoring_sha256` 與三次重檢的 `formula_module_sha256` |
| 版本間資料差異 | 讀取 8 份 XLSX 的 UR、DR、QFD、k、SOC、三種排序、覆蓋、屋頂，逐格比對 | 見 VERSION_COMPARISON.md |
| PDF 文字 | PyMuPDF 擷取 16 份 PDF | 標頭標記、計數、阻擋欄位、引擎字串 |
| 匯入資料 | 讀取 bundle、summary、confirmation | 390 筆原始證據、15 份附件、Mmountain 確認 |
| 靜態測試計數 | 每個 commit 的 `def test_` | 見 §1 |

## 6. 主要文件來源

| 主題 | 文件 |
|---|---|
| 版本註記 | smpf_mas/__init__.py（0.3.0–0.9.7） |
| 研究者決定 | DECISION_REGISTER.md（v0.10 原檔）；docs/DECISION_REGISTER_SUPPLEMENT.md |
| 11-09～11-12 他案 | docs/ENGINEERING_AUDIT.md、ACCEPTANCE_REPORT_20261111.md、G2_ADJUDICATION.md、G3G4_EXPORT_TESTS.md、QC_*、HIL_GUARDS_20261112.md、STATUS_AUDIT_R43、AUDIT_FOLLOWUP_R44、FINAL_STATUS_R51、ARCH_REVIEW_HITL_GATES_R54、DEV_PROGRESS.html；backups/runs/*.zip（R44 備份，9 份雜湊已重驗）；backups/candidates/*.log |
| 11-13 第一輪 | docs/R1_TEST_REVIEW_20261113.md、docs/r1_review/*.json、G3_EXCLUSION_FIX_20261113.md、G2_IMPORTANCE_AI_CANDIDATE_20261113.md |
| 11-17～11-18 | docs/V0107_RULES_IMPLEMENTATION_20261117.md、G1_SEMANTIC_QC_CONVERGENCE_20261118.md、G1_UR_LIMIT_TIER_RULE_TRIAL_20261118.md、UR_LIMIT_CALIBRATION_PROTOCOL_DRAFT_20261118.md、CSI_*_20261118.md、OPERATIONS_MANUAL_CSI_20261118.md |
| 11-19 | docs/QF_*_20261119.md、PRR_FINAL_QUALITY_TRIAGE_20261119.md、PRC_DECISION_PROPOSAL_20261119.md、post_run_review_PRR-*.json、post_run_correction_PRC-20261119-72601b-01.json |
| 11-20 | docs/CLOSURE_PREP_REV016_20261120.md、CLOSURE_IMPL_REV016_20261120.md、MR_REVIEW_PACKAGE_REV016_20261120.md、MR_REVIEW_PREP_REV017_20261120.md、MR_REVIEW_FORMS_REV017_20261120.docx、docs/mr_review_forms/*、post_run_correction_PRC-20261120-72601b-01.json |
| 他案 DEV2（不得併入） | docs/RULE_AMENDMENT_CSI02_20261120.md、CSI02_CHANGE_PLAN_TEST_REPORT_20261120.md、HANDOFF_DEV2_CSI02_20261120.md、runs/DEV2_AC_INTERVIEW8/ |
| 既有 Word 報告 | `~/Downloads/20261108第一輪測試案例＿工業設計學習壓力與心理支持需求＿SMPF-MAS五輪系統修正歷程與品.docx`（SHA-256 c3a7406ab67ec90713a49166a212ea20a30a594794a9c821879f484c69899b31；本稽核只讀取副本，原檔未改） |

## 7. 驗證限制

1. Word 報告所引用的 `SMPF_Quality_House(1)～(6).pdf` 與「2026-11-20 Claude Code 對話截圖」（S09）不在本機，無法查核；對應關係依頁數與識別碼推定（見 VERSION_COMPARISON.md §0）。
2. 0.3.0–0.4.3 為 git 前版本；0.4.4 以後多數版本與其他版本一起 commit。所有 TEST_G 匯出都由當時**未 commit** 的程式產生，無法由 git 精確還原 PDF(5)、PDF(6) 使用的程式。
3. `runs/`、`data/intake/` 在 11-20 17:25 才進 git；檔案系統時間全為 checkout 時間。這些資料的真實性依賴內部雜湊鏈與 export_record 的 sha256 相符，而非 git 時間戳。
4. 執行環境為 Windows（tasks_dir 為 Windows 路徑），目前 repo 在 macOS；部分 `backups/` 文字檔因 CRLF→LF 轉換使 SHA256SUMS 不符，另有 2 份 VS Code log 原因不明（他案證據，見缺陷 OC-D20）。
5. 執行紀錄的 reviewer_id 為測試帳號或預留字串；紀錄無法證明實際操作者身分，也無法證明人工判斷深度。多份人工提交內容由 Claude 起草（G1 裁決 6 份與草稿位元組相同、limit review、PRC 提案），部分理由文字自行揭露。
6. 模型版本未記錄（model 欄為 inherit）。
7. 本稽核未重跑任何測試或工作流程，未修改任何 Run 資料。
8. 稽核的中間擷取（PDF 文字、XLSX 轉 TSV、比較腳本）存放於本次工作階段的暫存目錄，未納入專案；若需重現，可依 §5 方法重做。

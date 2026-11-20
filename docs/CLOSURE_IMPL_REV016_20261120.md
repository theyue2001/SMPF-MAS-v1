# REV-016 結案前實作與決定預覽（研究者選定方向 CP-01–CP-11）— 2026-11-20

Claude Code 起草。**研究者的決定與四項強制覆核都還沒經提交機制記錄**，所以 Run 資料沒有任何改變，也沒有核准、關閉或豁免任何議題。

## 1. 授權核對

| 方向 | 對話中選定 | 經提交機制記錄（`post-run-correction submit`，研究者本人 ID） | 本輪做了什麼 |
|---|---|---|---|
| CP-01 A（G4-RC-0.2，含 L4、L5） | 是 | **否** | 實作準則與 L4、L5；採用只在 D-CP01 提交後生效 |
| CP-02 A | 是 | 否 | 提案操作 D-CP02；DR03 #1 計畫加入 S10-0016（審查檔 -03，決定記錄後生效） |
| CP-03 A（DR07、DR18） | 是 | 否 | D-CP03-DR07、D-CP03-DR18；規格登錄列決定者與時機 |
| CP-04 A（有條件） | 是 | 否 | D-CP04-DR09／14／21／23；改列只在**決定已記錄且該覆核已通過**時生效 |
| CP-05 A | 是 | 否 | D-CP05；DR25 #1 計畫加入各生成類 DR 的準確度評定 |
| CP-06 A3（暫定） | 是 | 否 | C-UR26：只改 UR26 缺口文字，partial 不變，DR23 與 r 不變 |
| CP-11 B | 是 | 否 | D-CP11；DR03 預填值列為待定規格 |
| CP-07–CP-10 | **不核准** | — | 只備妥空白覆核表與資料包；覆核者、結果、核准欄全部空白 |

## 2. 提交機制的擴充（引擎 0.9.5）

研究者決定與覆核結果都走既有的 `post-run-correction submit`：本人 ID 與角色、記入 Shared Memory、雜湊鏈紀錄、新副本、原副本不變。新增兩種只記錄、不改 G2 欄位的操作：

| 操作 | 用途 | 防護 |
|---|---|---|
| `decision_record` | 研究者對 PRR-Dxx 的選擇；PRR-D14 可採用 G4-RC-0.2 並附 27 項規格登錄 | 規格登錄必須涵蓋全部設計團隊規格項，每項有決定者與時機 |
| `mandatory_review_result` | 具名覆核者的覆核結果 | 結果只能在指令列 `--review-outcome` 給定，表單預填會被拒；同一次提交不得含其他操作；附條件或要求修改必須寫條件；安全類條件期限只能是原型建置前或受測者參與前；通過時須處理風險相關規格 |

另外：
- 只寫在審查檔、未經提交的「已完成」覆核一律不算覆核，交付檔標示「未經提交，不算覆核」。
- 覆核者與提交研究者決定者同一人時，RC6 判為 `NOT_INDEPENDENT`，不通過。
- 先前的操作若被後續已驗證的更正取代（K07 被 C-UR26 取代），顯示「已由 … 取代（紀錄保留）」，不標紅也不刪除。
- UR26 缺口文字更正後，缺口仍是研究者核准的已知限制（不是「已修正」）；只有「缺口文字與 DR23 矛盾」這一項記為已修正並驗證。

## 3. G4-RC-0.2 完整版（含 L4、L5）

| 層次 | 準則 | 是否阻擋「開發試行分析完成」 |
|---|---|---|
| A 分析完整性 | RC1 無確認錯誤；RC2 計算可重現；RC3 覆蓋一致；RC4 人工判斷無未決質疑、研究者決定已決定；RC5 部分回應有處置；RC6 強制覆核由具名獨立覆核者經提交通過，風險相關規格已處理；RC7 方法決策 | 是 |
| B 原型驗證與待定規格 | RC8 設計假設（有反證者須連到風險）；RC9 **（L4）** 27 個設計團隊規格項，各有決定者與時機或負責的覆核；RC10 **（L5）** 覆核條件逐項追蹤 | 否；完成前不得宣稱產品已驗證或設計有效 |
| C 正式研究評估 | 不在本準則範圍；開發測試資料標「不適用」 | — |

採用條件：PRR-D14 的 `decision_record`（adopt＝G4-RC-0.2）已提交並驗證。未提交前，分析狀態仍依現行規則。

規格登錄（D-CP01，提交後生效）：

- 3 項風險相關規格交由強制覆核決定：DR14 的兩項交 MR-DR14，DR23 的語音範圍交 MR-DR23。
- 其餘 24 項由設計團隊決定。其中 4 項驗收門檻（DR03、DR19、DR24、DR25）在受測者參與前決定，20 項在原型建置前決定。
- DR18 的決定者寫「設計團隊（依所用設備與材料規格）」。

## 4. 決定預覽（只讀；以 REV-016 副本計算，沒有寫入）

| 項目 | 現在（REV-016） | 研究者提交 PRC-20261120-01 後 | 四項覆核由獨立覆核者通過後（DRYRUN 模擬） |
|---|---|---|---|
| 判定規則 | 現行規則 | G4-RC-0.2（已採用） | G4-RC-0.2 |
| 分析狀態 | 部分結果 | 部分結果 | **開發試行分析完成（非產品驗證、非正式研究評估）** |
| 未通過準則 | — | RC4（4）、RC6（9） | 無 |
| 待研究者決定 | 8 | 4（等覆核的假設） | 0 |
| 強制覆核待完成 | 4 | 4 | 0 |
| 待原型驗證（RC8） | 16 | 19（＋DR07、DR18、DR25） | 23 |
| 待定規格（RC9） | 未登錄 27 | 24（3 項交覆核） | 24＋覆核內處理 3 |
| 覆核條件（RC10） | 0 | 0 | 依覆核者實際填寫 |
| 紅字 | 0 | 0 | 0 |
| h、Q、S、M、P 與三種排序 | — | 不變（`h_identical`、`q_identical` true，無關係值改變） | 不變 |
| G2 重檢 | — | pass（紅字 0） | pass |

- RC6 的 9 項：4 項覆核、2 項附帶議題（QI-G2-048E0841、QI-G2-28A7E1A3）、3 個風險相關規格。
- DRYRUN 在暫存區副本上，以標明 `DRYRUN-*` 的測試身分與「DRYRUN 測試內容，非真實覆核」的表單執行，只用來證明程式路徑。那不是覆核，不能作為結案依據。DRYRUN 匯出檢查通過。

## 5. 受影響的檔案

**程式（未 commit）**

| 檔案 | 變更 |
|---|---|
| `smpf_mas/post_run_correction.py` | `decision_record`、`mandatory_review_result`、`--review-outcome`、規格登錄檢查、覆核結果檢查、被取代操作、`recorded_decisions`／`recorded_reviews` |
| `smpf_mas/post_run_review.py` | 分類「待定規格」、條件式分類（`conditional`）、只認提交過的覆核（`merge_mr_results`）、決策狀態計算 |
| `smpf_mas/issue_registry.py` | 覆核只依提交紀錄結案；條件式分類；新增項目可由更正結案；缺口文字更正仍為已核准限制 |
| `smpf_mas/release_criteria.py` | G4-RC-0.2 完整版（RC9 L4、RC10 L5、獨立性、風險相關規格、三層狀態、採用判定） |
| `smpf_mas/integrity.py` | 採用已記錄時，分析狀態依 G4-RC-0.2；確認錯誤或未完成 Run 仍封鎖 |
| `smpf_mas/exports/*` | PDF 第 10 頁（三層狀態、準則、規格、條件）；Excel「待定規格登錄」「覆核條件追蹤」「三層狀態」；結果狀態列出判定規則；新增匯出檢查 SPECS_VISIBLE、CONDITIONS_VISIBLE、LAYERS_VISIBLE、MANDATORY_REVIEW_SUBMITTED |
| `smpf_mas/cli.py` | `--review-outcome`；`release-criteria` 輸出採用狀態與三層 |
| `tests/test_closure_prep_095.py` | 改寫並新增：只寫在審查檔的覆核不算、提交路徑（非獨立、要求修改、獨立通過）、表單規則 |

**決定與覆核檔（草案，提交前不生效）**

- 研究者提案：`C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\docs\post_run_correction_PRC-20261120-72601b-01.json`，共 11 項操作。
- 事後審查檔 -03：`C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\docs\post_run_review_PRR-20261119-72601b-03.json`。
- 空白覆核表 4 份：`C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\docs\mr_review_forms\`。
- 覆核資料包：`C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS\docs\MR_REVIEW_PACKAGE_REV016_20261120.md`。

**沒有改動**：原 Run、PRR-01、PRC-01 副本、v0.10 資料包、公式、排序、Gate 紀錄。

## 6. 回歸測試

見 §9。

## 7. 研究者提交步驟（在專案根目錄，以你自己的身分執行）

1. **預覽**（只讀）：

```
python -m smpf_mas post-run-correction preview "runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b__PRC-20261119-01" --proposal docs/post_run_correction_PRC-20261120-72601b-01.json --review-file docs/post_run_review_PRR-20261119-72601b-03.json --approve D-CP01,D-CP02,D-CP03-DR07,D-CP03-DR18,D-CP04-DR09,D-CP04-DR14,D-CP04-DR21,D-CP04-DR23,D-CP05,D-CP11,C-UR26
```

2. **提交**。不同意的操作從 `--approve` 刪掉：

```
python -m smpf_mas post-run-correction submit "runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b__PRC-20261119-01" --proposal docs/post_run_correction_PRC-20261120-72601b-01.json --review-file docs/post_run_review_PRR-20261119-72601b-03.json --approve D-CP01,D-CP02,D-CP03-DR07,D-CP03-DR18,D-CP04-DR09,D-CP04-DR14,D-CP04-DR21,D-CP04-DR23,D-CP05,D-CP11,C-UR26 --reviewer-id 1119test --reviewer-role researcher --suffix PRC-20261120-01
```

3. **匯出**（新副本；狀態會是部分結果，原因只剩 RC4、RC6）：

```
python -m smpf_mas export "runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b__PRC-20261120-01"
```

4. **強制覆核**：四位（或四項）具名獨立覆核者各自填表並提交。覆核者 ID 不可為 1119test。提供覆核者 ID 後，我再給完整的預覽與提交指令。

## 8. 結案前仍待處理

| 阻擋項 | 準則 | 誰處理 |
|---|---|---|
| 研究者決定尚未提交（PRC-20261120-01） | RC3、RC4、RC9、採用 | 研究者 |
| MR-DR09、MR-DR14、MR-DR21、MR-DR23 未覆核 | RC6 | 具名獨立覆核者 |
| DR09 #1、DR14 #2、DR21 #1、DR23 #2 仍待決定（覆核通過後才會改列） | RC4 | 隨覆核 |
| QI-G2-048E0841（DR21 合併功能）、QI-G2-28A7E1A3（DR23 只用語音） | RC6 | MR-DR21、MR-DR23 |
| DR14 兩項、DR23 一項風險相關規格 | RC6 | 對應覆核者 |
| CP-06 為暫定 A3 | — | 研究者日後若確認 S04 原意，可再提交一次缺口文字更正 |

全部完成後，在最後一份副本上重跑 `integrity`、`release-criteria`、`export`，確認是否標「開發試行分析完成」。

**留待原型階段（B 層，不阻擋分析，但不得宣稱產品已驗證）**：
- 23 項設計假設。
- 24 個設計團隊規格值，以及 3 個交由覆核的規格。
- 覆核條件。
- 四項強制覆核的實作產品驗證。
- DR17、DR18 的技術可行性。
- UR25 的準確度評定。

**留待正式評估（C 層）**：
- 真實訪談資料。
- 正式權重。
- k、r 錨點與屋頂初篩的校準。
- UR 數量試行規則。
- A/B 比較與記憶查詢消融。

## 9. 驗證紀錄

**回歸測試**（2026-11-20，所有程式修改完成之後執行）

- 指令：`python -m unittest discover -s tests -t .`
- 結果：`Ran 795 tests in 338.407s — OK (skipped=1)`，沒有失敗。
- `tests/test_closure_prep_095.py` 11 項，以及事後審查、事後更正兩個模組的測試，都在其中。
- 用 `-s tests` 但不加 `-t .` 執行時，有 3 個模組（`test_backup_runs`、`test_integration_fixes`、`test_qc_rounds`）因相對匯入而載入失敗。這是執行方式造成的，不是程式失敗；改用上面的指令後 795 項全部載入。

**未改動確認**（逐位元組／目錄雜湊；雜湊計算方式：目錄內各檔 sha256 排序後再取 sha256 的前 16 碼）

| 對象 | 結果 |
|---|---|
| v0.10 資料包 vs 專案副本 | 72 檔相同；另 2 檔只出現在資料包的 `__pycache__`，與第一輪相同 |
| 原 Run `RUN-20261119T014433-72601b` | `d593af3fff52ca27`（不變） |
| PRR-01 副本 | `fa8a5c6a5f4e827d`（不變） |
| PRC-01 副本 | 最後寫入時間為 10:04，是第一輪的統一匯出（`exports_v095_unified_20261120/`）；本輪沒有寫入 |
| `__PRC-20261120-01` 副本 | 不存在；研究者尚未提交 |

## 10. 研究者提交結果核對（PRC-20261120-01）

研究者在 2026-11-20 11:03 提交。以下各項以唯讀方式核對：

| 項目 | 結果 |
|---|---|
| 提交紀錄 | `human_input_recorded`（seq 224）：reviewer 1119test，role researcher，核准 11 項，correction_id `PRC-20261120-72601b-01` |
| 新紀錄 | `human/G2/post_run_correction@v2`、`stage2/requirements@v3`、`gate/G2/post_run_recheck@v2`、`approved/G2@v3` |
| G2 重檢 | pass。紅字 0，黃 33（前後相同）；`h_identical`、`q_identical` 為 true；`relations_changed` 為空；QFD、SOC 不變 |
| 操作 | 11 項都已驗證；K07 標為「已由 C-UR26 取代」 |
| 判定規則 | G4-RC-0.2，具約束力（`adopted_by` 指向 D-CP01） |
| 分析狀態 | 部分結果。RC4 4 項：QI-G2-A9CB9DB0、47EA9BBA、7BDB2DE1、248F6B1B。RC6 9 項：4 項覆核、QI-G2-048E0841、QI-G2-28A7E1A3、3 個風險相關規格 |
| B 層 | 設計假設 19、待定規格 24（另 3 項交由覆核）、覆核條件 0 |
| 議題登錄 | resolved_verified 22、approved_exception 75、unresolved 27、closure_unverified 80；紅字 0 |
| 研究者決策表 | 14 列：已決定 10，部分決定 4（D04–D07，等覆核），待決定 0 |
| 匯出 | REV-017-FAD9E28B／EXP-20261120T030343-205145；PDF 13 頁（第 10 頁＝三層狀態）；Excel 有「待定規格登錄」（27 項）、「覆核條件追蹤」、「三層狀態」；匯出檢查 pass，0 警告 |
| 來源 | 原 Run `d593af3fff52ca27`、PRR-01 `fa8a5c6a5f4e827d`、PRC-01 `385bf475039277d9`，都和提交前相同 |

和 §4 的預覽一致。剩下的阻擋只有四項強制覆核（RC6），覆核通過後 RC4 會自動解除。

順帶修正：`release-criteria` 的說明文字原本寫「提案、不具約束力、分析狀態不變」，改為說明只有在 PRR-D14 採用經提交後才具約束力。這是文字修改；31 項事後審查與事後更正測試通過。

**本輪沒有做的事**

- 沒有提交任何決定或覆核。
- 沒有填寫覆核者、覆核結果或核准欄位。
- 沒有重跑 G1–G4，也沒有新增 UR 或 DR。
- 沒有 commit。

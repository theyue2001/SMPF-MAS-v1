# build15 引擎缺陷修正與受控重驗報告（引擎 0.29.1）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B15-ENG-20261203

**依據：**
- 研究者指示「Build15 Engineering Defect Correction and Controlled Revalidation」，逐字存於 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/BUILD15_ENG_CORRECTION_VERBATIM_20261203.txt`；
- 補充登記 2（818fe9d，在改動任何程式之前提交）。

**範圍：**
- 只做工程修正。v3 研究規則（P-2、P-4、D17-D1、P-1、P-3、OTHER）的判定內容與議題代碼都不變；
- 公式、量表、權重、修訂預算、核心準則、代理權限也都不變。
- build15 的套件、run、X05 與稽核紀錄都沒有改動：重驗前後原 run 的 135 個檔案雜湊相同。
- B1 仍停在 `REQ-G2-20261203T092330-337797`。本輪沒有做任何決定，包括模擬決定。

---

## 0. 摘要

| | 結果 |
|---|---|
| **修正** | 三個缺陷都在引擎 0.29.1 修正，改動 9 個檔案（+303／−61），集中在 `r3_lifecycle.py`、`r3_v3.py` |
| **回歸測試** | 修正前 1418 項通過。修正後 1444 項通過（新增 26 項；跳過 6 項、預期失敗 3 項，與修正前相同）。新增的 26 項中，有 23 項在 0.29.0 上失敗或出錯，修正後全部通過。`03_QFD_SOC_Scoring` 的 11 項也通過 |
| **ENG-B15-01** | 修正後的診斷匯出：合法成果階段 `stage1`；Stage 2 標為「進行中（未核准）」；仍是 in_progress，名次不公開，沒有 X05 |
| **ENG-B15-02** | 5 項遺失的 `coverage_effect`（UR01、UR02、UR04、UR05、UR06）全部重現。比較基準是第 2 版，即最近一個經 QC 的版本 |
| **ENG-B15-03** | 第 3 版的自動退回範圍由「全部」改為 `DR03`、`DR05`、`PAIR:DR03~DR05` 與 5 個依賴項。第 4 版對 DR08 的修改被判為範圍外（不可豁免的退回）。4 項範圍擴大請求全部重現並升級給人 |
| **G2 第 4 次檢核，修正後** | 不會交人，而是再自動退回一次（預算還有）。目前的請求（53 項）是在缺陷下才出現的 |
| **A** | 第一次第二階段自我修訂也受 ENG-B15-03 影響，被給了「全部」範圍。重驗顯示 A 的實際修改都在修正後的範圍內，P-2／P-4 項目也相同，A 的結果不變 |
| **接續方式** | 不能從檢查點接續（第 8 節）。建議以 0.29.1 新建隔離 build16，事前登記草稿已備，待研究者核可 |

---

## 1. 研究者對 H-1～H-7 的決定

| 編號 | 決定 | 處理 |
|---|---|---|
| H-1 | C-10c 確認延後 | 沒有指定具名人員，也沒有確認 |
| H-2 | 不整批接受 | 沒有接受任何議題 |
| H-3、H-4 | 保留取捨與部分覆蓋，待重驗 | 重驗後 UR03、UR11 的部分覆蓋都不變（第 5.2 節） |
| H-5 | 選 (b) | 記在確認單 v2，留待下一次修訂；本輪沒有轉錄進 run |
| H-6 | 在新引擎版本修正 | 0.29.1（第 2 節） |
| H-7 | 重新產生待決的範圍擴大請求，逐項交研究者決定 | 4 項（第 6 節，確認單 v2 第 2.4 節） |

---

## 2. 缺陷與修正

### 2.1 ENG-B15-01：進行中 run 的診斷匯出，合法階段顯示「無」

**原因：**
- 發布紀錄由 `r3_export.release_for` 產生，它只讀停止紀錄裡的 `legal_stages`，所以進行中的 run 一律是空的。
- 匯出內容由 `legal_of` 決定，它依閘門核准判定第一階段合法。兩者不一致。
- 階段狀態表把「停在閘門、尚未核准」的階段標成「未到達」。

**修正：**
- 進行中的 run 改由 `legal_of` 提供合法階段：B1 看閘門核准，A 看計算步驟。發布紀錄與匯出內容因此一致。
- 停在閘門的階段標為 `in_progress`（「進行中（未核准）」）：
  - 不標「通過」，也沒有最終版本 hash；
  - 分析完整度仍是 in_progress，名次不公開。
- 進行中的 run 不會封存 X05，所以 X05 的階段狀態值不變。
- 已停止、已完成、已失敗的 run，判定方式不變。

### 2.2 ENG-B15-02：P-2、P-4 用修訂範圍的基準當作 QC 驗證的基準

**原因：** P-2、P-4 拿輸出和它「直接改自的版本」比較，也就是 R04 修訂範圍的基準。第 3 版在 QC 之前就被引擎退回，第 4 版因此和沒經過 QC 的第 3 版比較，第 3 版引起的判讀項目就消失了。

**修正：** 兩種基準分開。
- **修訂範圍基準（R04）不變。**
- **QC 驗證基準是新加的 `r3_v3.validation_base`：**
  - 沿修訂鏈往回找，以最近一個經過檢核的版本為基準。B1 的「經檢核」：獨立 QC 對該版本完成，`status=completed`，full 或 impact 檢核都算。A 的「經檢核」：自我檢核完成。
  - 找不到經檢核的版本時，以修訂鏈的第一版為基準。
- **P-4 讀理由的範圍：** 除了目前版本的修訂紀錄，也讀中間未經檢核各版的修訂紀錄，所以中間版已寫的理由不會被丟掉。
- **判讀項目加註 `baseline_version`：** 讓檢核者看得到比較的對象。項目 ID 不變。
- **A 的讀取方式：**
  - A 的代理記憶權限只能寫、不能讀 `selfcheck/`，本輪不改這項權限；
  - 所以改由 run 狀態中的自我檢核歷程，提供「哪些版本已檢核」；
  - A 每一版都先自我檢核才修訂，所以 A 的基準與 0.29.0 相同（重驗確認，第 7 節）。

### 2.3 ENG-B15-03：對象辨識不全，修訂範圍默默變成「全部」

**原因：**
- P-4 對衝突紀錄用的對象是 `DRa~DRb`，R04 的 `subject_items` 認不得。
- 認不得的對象一律被當成「整份輸出」，自動退回的範圍就變成 ALL。
- 範圍是 ALL 時，範圍外修改不會被擋下，範圍擴大請求也不再升級給人。

**修正：** 新增 `r3_lifecycle.classify_subject`，把對象分成四類。

| 類別 | 對象 | 授權 |
|---|---|---|
| 項目 | DR、UR、`COV:UR`、`PAIR:`、`roof:`。P-4 的 `DRa~DRb` 正規化為 `PAIR:DRa~DRb`（順序不拘） | 該項目，加上既有的依賴規則 |
| 整份輸出 | 只有該階段輸出本身：`stage1/needs`、`stage2/requirements` | ALL，並在範圍紀錄寫明由哪個議題造成（`whole_output_by`） |
| 簿記欄位 | `stageN/uncertainties`：不是 R04 項目，修改它本來就不算範圍外 | 不需要授權 |
| 無法辨識 | 代理名稱、證據 ID、`semantic_qc`、未知名稱 | 不授權任何項目。列入 `unresolved_subjects`，記入封包與執行紀錄；代理需要修改時提出範圍擴大請求 |

**待決的範圍擴大請求：**
- 閘門報告中仍開著、這次退回沒有點名授權的請求，會帶到新的範圍紀錄（`pending_expansion_requests`）；
- 下一次檢查時，只要還沒落在範圍內，就以同一代碼、同一內容再次升級，議題 ID 也相同；
- 研究者點名 `request_revision` 就是授權；用既有機制可以婉拒。

**範圍外修改：** 照舊不採用（不可豁免的退回）。修正後範圍不會再意外變成 ALL，所以這類修改會被擋下。

**執行紀錄：** 每次綁定範圍時，會一併記下 `whole_output_by`、`unresolved_subjects`、`pending_expansion_requests`。

---

## 3. 回歸測試

| | 測試數 | 結果 |
|---|---|---|
| 修正前（0.29.0，e0ee324 + 補充登記） | 1418 | OK（跳過 6，預期失敗 3） |
| 新測試在 0.29.0 上 | 26 | 8 項失敗、15 項出錯，3 項通過（缺陷重現） |
| 修正後（0.29.1） | 1444 | OK（跳過 6，預期失敗 3） |
| `03_QFD_SOC_Scoring` | 11 | OK |

**指令：** `python -B -m unittest discover -s tests -t .`

**新增 `tests/test_r3_build15_eng_fixes.py`，對應研究者要求的測試面向：**

| 面向 | 測試 |
|---|---|
| 連續自動退回 | `test_consecutive_automatic_returns_keep_the_obligation`；`test_open_requests_are_carried_across_an_automatic_return_and_escalated_again`（兩次退回）；`test_return_after_out_of_scope_keeps_the_targeted_scope` |
| 待判讀項目保留 | `test_an_unreviewed_intermediate_version_cannot_erase_the_coverage_item`；`test_walks_back_to_the_latest_reviewed_version`；負向：`test_no_item_when_restored_or_already_reviewed` |
| 跨版本證據保留 | `test_removal_in_an_unreviewed_version_is_still_asked`（理由沿用）；`test_stage1_uses_the_same_baseline`；負向：`test_restored_counterevidence_is_not_asked` |
| 範圍授權 | `test_bare_conflict_pair_subject_is_the_pair_record`；`test_p4_scope_is_targeted_not_all`（範圍外被拒）；`test_unrecognised_subject_authorises_nothing_and_is_listed`；`test_only_the_stage_output_itself_is_the_whole_output`；`test_bookkeeping_subject_needs_and_authorises_nothing`；`test_coverage_and_candidate_subjects`；`test_a_request_the_person_names_or_the_scope_covers_is_no_longer_pending`；`test_a_changed_item_outside_the_scope_is_refused_not_escalated`；負向：`test_what_is_not_a_dr_pair_is_not_normalised` |
| A／B1 相容 | `test_a_reviews_every_version_so_its_items_do_not_change`；`test_b1_counts_only_a_completed_qc_of_that_version`；`test_a_counts_its_complete_self_check`；既有的 A 與 B1 v3 全流程測試 |
| 診斷匯出 | `test_the_stage_waiting_at_its_gate_is_in_progress_not_passed_nor_not_reached`；`test_terminal_runs_are_unchanged`；`test_release_and_export_agree_on_the_legal_stages`（B1 全流程，停在 G4 強制覆核時） |

**修正過程中，全套測試抓到一個問題：**
- 第一版修正讓 A 的代理去讀 `selfcheck/` 紀錄，被記憶權限拒絕，2 項 A 的 v3 全流程測試出錯。
- 改由 run 狀態提供已檢核版本，不改權限，之後全部通過。

---

## 4. 修正後的 G2 診斷結果（B1，在副本上用 0.29.1 重算）

**方法：** 原 run 複製到暫存區，複製後雜湊相同；以唯讀方式開啟。重算由 `analysis/b15_eng_replay.py` 進行，不寫入任何 run，也不詢問代理。

| 檢核 | 0.29.0（實際發生） | 0.29.1（重算） |
|---|---|---|
| 第 3 次（第 3 版） | P-4 退回，範圍 ALL | P-4 退回，範圍 `DR03`、`DR05`、`PAIR:DR03~DR05`。依賴項：`COV:UR02`、`COV:UR06`、`COV:UR08`、`PAIR:DR02~DR03`、`PAIR:DR03~DR04`。待決請求 3 項：`conflicts`、`PAIR:DR03~DR06`、`PAIR:DR03~DR07` |
| 第 4 次（第 4 版）：範圍檢查 | 沒有發現 | `R3_REVISION_OUT_OF_SCOPE` DR08（return，不可豁免）；`R3_SCOPE_EXPANSION_REQUEST` 4 項 |
| 第 4 次：v3 判讀項目 | 0 項（與第 3 版比較） | 5 項 `coverage_effect`（與第 2 版比較）；反證移除 0 項（E07、E06 都已恢復） |
| 第 4 次：決定 | 交人（`REQ-…337797`，53 項） | **再自動退回**：連續自動修訂用了 1 輪，上限 2 輪 |
| 第 4 次之後 | — | 範圍仍以第 3 版為基準；允許項目同上；DR08 不採用（`not_adopted`）；4 項請求繼續待決 |

**第 3 版、第 4 版的修改：**
- 第 3 版 → 第 4 版改了 `DR03`、`DR05`、`DR08`、`PAIR:DR03~DR05`。
- DR08 的修改只是 A3 殘餘風險刪掉「本身」兩字，但它在範圍外。

**第 3 版本身：** 0.29.0 與 0.29.1 的判讀項目相同（5 項 coverage_effect、3 項 counterevidence_removed），因為第 3 版的基準第 2 版本來就經過 QC。差異只發生在第 4 版。

---

## 5. 更新後的覆蓋判讀

### 5.1 5 項 coverage_effect（ENG-B15-02 的重現）

| 項目 | 觸發原因 | 第 2 版支持 DR（需求滿足） | 第 4 版支持 DR（需求滿足） |
|---|---|---|---|
| `coverage_effect:UR01` | 支持 DR 減少；DR02 降低 | DR01（3）、DR02（3）、DR07（2）、DR11（3） | DR01（3）、DR02（2）、DR11（3） |
| `coverage_effect:UR02` | DR02、DR03 降低 | DR02（3）、DR03（3） | DR02（2）、DR03（2） |
| `coverage_effect:UR04` | DR09 降低 | DR09（3） | DR09（2） |
| `coverage_effect:UR05` | DR10 降低 | DR10（3） | DR10（2） |
| `coverage_effect:UR06` | DR03 降低 | DR03（3） | DR03（2） |

需求滿足：3 = full，2 = partial，1 = none。

**現在的狀態：**
- 5 項覆蓋都還記為 full；
- 第 4 版既有的 QC 紀錄沒有這 5 項的判讀，所以都產生 `R3_COVERAGE_CORE_PARTIAL`（升級給人，可豁免）。

**判讀之後：** 判為 full 就清除；判為 partial，就和 UR03、UR11 一樣，成為核心需求部分覆蓋。

**誰判讀：** 只有修正後 run 裡的獨立 QC。本報告不代為判讀。若研究者要先看檢核者的看法，可另外做一份標示為診斷的判讀，不寫入任何 run，由研究者決定。

**需求滿足為何下降：** DR02、DR03、DR09、DR10 依研究者的合併修訂補上 safeguard，然後宣告 partial。這是照實記錄，不是錯誤。P-2 要求由檢核者確認核心需求是否仍完整覆蓋。

### 5.2 UR03、UR11（H-3、H-4）

不受修正影響：
- UR03 部分覆蓋（DR06，議題 `c04c745164ad5f24`）；
- UR11 部分覆蓋（DR11、DR07，議題 `005b949a0a3ce12c`）。

依研究者決定，兩項取捨保留。

---

## 6. 更新後的範圍擴大請求（H-7）

修正後的引擎在第 4 次檢核會把這 4 項升級給人。逐項內容與選項見確認單 v2 第 2.4 節。

| # | 項目 | 第 3 版已提出 | 說明 |
|---|---|---|---|
| 1 | `conflicts` | 是 | 頂層衝突描述，不是 R04 項目，修改它本來就不算範圍外。引擎認不得這個名稱，所以升級；授權它沒有實際作用 |
| 2 | `PAIR:DR03~DR06` | 是 | 目前沒有配對紀錄，所以不是 DR03 的依賴項，需要授權 |
| 3 | `PAIR:DR03~DR07` | 是 | 同上 |
| 4 | `PAIR:DR07~DR11` | 否 | QC `18dcc5f6cce56e23` 也指出 |

**本輪不做任何決定。** 這 4 項只在研究者選擇接續 build15 時才會用到；改跑新 build 的話，它們只是 build15 的紀錄。

---

## 7. A（`RUN-20261203T065926-969fc9`）

| 自我修訂 | 0.29.0 範圍 | 0.29.1 範圍 | 修正後會被拒的修改 |
|---|---|---|---|
| 第一階段第 1 次 | UR12 | UR12 | 無 |
| 第一階段第 2 次 | UR11、UR12 | UR11、UR12 | 無 |
| 第二階段第 1 次 | **ALL**（對象 `stage2/uncertainties`） | DR01、DR03、DR04、DR06、DR11、PAIR:DR04~DR06，加上 19 個依賴項 | 無：實際修改了 COV:UR11、DR01、DR03、DR04、DR06、DR11、PAIR:DR04~DR06、PAIR:DR10~DR11，都在範圍內 |
| 第二階段第 2 次 | 7 項 | 相同 | 無 |

**P-2／P-4 項目：** A 第二階段三個版本，在兩種基準下完全相同。

**A 的終止結果：** 不變，也沒有被改動。

**唯一的差別：** A 第二階段第 1 次修訂時，封包寫的是「全部」；修正後會是具體清單。代理拿到的輸入不同，所以不能斷定它會寫出同樣的答案。

---

## 8. 接續方式的評估與建議

**「合法、另行登記的檢查點接續」需要四個條件：**
1. 引擎能從某個檢查點接續，而不改寫紀錄；
2. 接續點的狀態，是修正後的引擎也會產生的狀態；
3. 一個 run 只用一個引擎版本；
4. A 與 B1 在同一個引擎下比較。

| 條件 | build15 B1 | 結果 |
|---|---|---|
| 1 | 沒有這種機制：記憶與執行紀錄只追加，`pilot-fork` 只能分叉目前的狀態。要回到第 3 版退回之前，只能手動截斷紀錄 | 不符 |
| 2 | 目前的暫停點在修正後根本不會出現：第 4 次檢核會再自動退回。而且第 4 版的範圍紀錄是 ALL，用 0.29.1 接著跑仍會採用 DR08 的修改 | 不符 |
| 3 | run 與套件都是 0.29.0 | 接續就會混用版本 |
| 4 | A 用 0.29.0，而且第二階段第 1 次修訂受過同一缺陷影響 | 需要兩個條件都重跑 |

**結論：** 不支持從檢查點接續。

**建議：** 以 0.29.1 建立新的隔離 A／B1 build（build16）。
- 案例、設定、種子、模擬決定原則都與 build15 相同；
- 只有引擎版本與新增的描述性觀察項目不同。

**事前登記草稿：** `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/build16_preregistration_DRAFT_20261203/PREREGISTRATION_DRAFT.md`。研究者核可之前，不建立套件、不執行。

**草稿列出待研究者決定的三件事：**
1. 是否核可建立 build16；
2. H-5 (b) 是否比照用於 build16 的模擬原則（草稿預設不改）；
3. build15 B1 的處置：維持暫停，或比照 build13～14 停止。

---

## 9. 證據位置

**repo：** `/Users/adat/SMPF-MAS-v1-r3int`，分支 `dev/r3-integration`，沒有推送。

**以下 `<P>` 代表 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130`。**

- **逐字指示：** `<P>/researcher_g2_revision_20261202/proposal_c8_c10/BUILD15_ENG_CORRECTION_VERBATIM_20261203.txt`
- **補充登記 2：** `<P>/build15_preregistration_20261203/ADDENDUM_ENG_correction_20261203.md`
- **回歸測試輸出：** 同資料夾的
  - `REGRESSION_SUITE_before_0.29.1.txt`
  - `REGRESSION_SUITE_after_0.29.1.txt`
  - `NEW_TESTS_on_0.29.0_expected_failures.txt`
- **重驗程式與結果：**
  - `<P>/build15_engine_0.29.0_v3_rcc4/analysis/b15_eng_replay.py`
  - 同資料夾的 `B1_A_eng_replay_0.29.1.json`
- **修正後的診斷匯出（沙盒，不是交付物）：** `<P>/build15_engine_0.29.0_v3_rcc4/person_side/eng_revalidation_0.29.1/`
  - `B1_export_IN_PROGRESS_corrected/`
  - `EXPORT_CHECK_RECORD.json`
  - 原 run 雜湊 `ORIGINAL_HASHES_before/after_revalidation.sha256`（相同）
- **確認單 v2：** `docs/R3_BUILD15_G2_C10C_CONFIRMATION_SHEET_v2_20261203.md`
- **build16 草稿：** `<P>/build16_preregistration_DRAFT_20261203/PREREGISTRATION_DRAFT.md`

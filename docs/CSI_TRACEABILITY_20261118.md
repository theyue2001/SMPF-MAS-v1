# CSI-0.1 追溯表：議題 → 程式變更 → 測試 → 結果

日期：2026-11-18｜引擎 0.7.0 → 0.8.0｜決議代碼 RD-CSI-20261118（研究者整合改善指示；開發試行實作，未核准為正式規則）
差距分析：`docs/CSI_GAP_ANALYSIS_20261118.md`｜操作手冊增補：`docs/OPERATIONS_MANUAL_CSI_20261118.md`｜Run G 覆核：`docs/CSI_RUN_G_REVIEW_20261118.md`

結果欄說明：**已實作＋測試**＝程式與自動測試完成；**部分**＝程式完成但仍需人工或後續工作；**人工決定**＝程式只能提供資料，判斷屬研究者。豁免或關掉警告不算解決。

## P0 輸入忠實度與系統完整性

| # | 議題 | 程式變更 | 測試 | 結果 |
|---|---|---|---|---|
| P0-1 | 表單為唯一入口，附件選填 | `intake/pipeline.py`（`JOB_REQUIRED` 只剩表單與對應設定；`_form_only_inputs` 空附件清單／同意登錄；沒附件時 `NO_EVIDENCE_INCLUDED` 降為警告；`DATA_CLASSIFICATION_REQUIRED`）；`intake/cli.py` `--data-classification` | `tests/test_csi_intake.py`（2） | 已實作＋測試 |
| P0-2 | 區分受訪者原始證據／研究團隊綜整／AI 推論 | `csi.provenance_class`、`csi.need_clue_evidence`（表單需求線索→`E-FORM-*`，研究團隊綜整）；`workflow.init_run` 於 CSI Run 加入；報表「證據來源類型」 | `test_csi_p0.TestProvenance`（2）、`TestCSIRun.test_form_need_clues_…` | 已實作＋測試 |
| P0-3 | 不得捏造引文或證據 | `csi.quote_findings`（逐字比對、短編號解析、省略號、系統自身措辭排除）；`quality._csi_quote_issues`（G1／G2／G3）；`QUOTE_NOT_IN_EVIDENCE` 不可豁免 | `test_csi_p0.TestQuotes`（6）、`test_fabricated_quote_returns_…` | 已實作＋測試；Run G 有 10 處不符（覆核報告 §4） |
| P0-4 | SOC 資訊不足→保留未評估並請求覆核，不自動排除 | G3 `explicitly_not_evaluate` 須 `exclusion_basis`（`workflow.submit_decision`）；`SOC_ABSTAIN` 訊息附診斷與前進路徑（`quality._csi_g3`）；`abstain_diagnoses` schema；決策包說明改寫 | `test_csi_p0.TestCSIG3`（2）、`test_decision_package` | 已實作＋測試；OD-4（M/P 需完整 S）未變 |
| P0-5 | DR 變更後自動重檢 UR 覆蓋、相依、QFD、排序 | `csi.coverage_impact`、`quality._csi_dr_change_impact`（G2 摘要 `dr_change_impact`：受影響 UR、Min–Max 錨點前後、Q 變動 DR）；下游 G3／G4 由既有機制作廢重算 | `TestReferencesAndImpact.test_coverage_impact…`、`TestCSIRun.test_g2_exclusion_rechecks…` | 已實作＋測試 |
| P0-6 | 偵測無效引用（DR01、DR05、DR09→DR16） | `csi.reference_findings`（DR 文字＋全部 dr_details 欄位＋`depends_on`）；`DR_REFERENCE_INVALID`／`DR_DEPENDS_ON_INVALID` 不可豁免 | `test_reference_to_excluded…`、`test_g2_exclusion…`；Run G 唯讀重算命中 DR01／05／09 | 已實作＋測試 |
| P0-7 | 區分已解決／核准例外／未解決；關鍵錯誤不得豁免 | `csi.NON_WAIVABLE_CODES`＋`quality._finish` 強制不可豁免；`summary.csi.issue_states`；`csi_reporting.issue_ledger`；決策包 `approved_exception` 欄 | `test_decision_package`、`test_g2_exclusion…`（accept 後相依錯誤仍開放、覆蓋議題記為核准例外） | 已實作＋測試 |
| P0-8 | 人工介入後 100% 重檢爭議項，回原 Gate | `quality._recheck_ledger`（上一份請求每項議題在新報告的狀態，`complete`） | `test_fabricated_quote_returns_…`（ledger 完整、項目數＝請求議題數） | 已實作＋測試 |

## P1 證據、需求轉譯與評估品質

| # | 議題 | 程式變更 | 測試 | 結果 |
|---|---|---|---|---|
| P1-1 | Evidence→UR→DR→QFD 語意一致 | `RELATION_EVIDENCE_NOT_FROM_UR`；語意 QC 提示詞 CSI 條目 | `TestEvidenceChain` | 確定性部分已實作；語意判斷仍由語意 QC＋研究者 |
| P1-2 | 直接需求／合理推論／證據不足 | `UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE`；提示詞 | `test_form_need_clues_…` | 已實作＋測試 |
| P1-3 | 無依據功能、虛構規格、重複 DR、一 DR 多解方 | `SPEC_VALUE_WITHOUT_BASIS`、`DR_RELATION_PROFILE_DUPLICATE`、`DR_NO_PRIMARY_RESPONSE`；規格 `basis`；提示詞 | `TestDRQuality`（3） | 確定性部分已實作；多解方判斷屬語意 QC |
| P1-4 | 只用有效 DR 重算覆蓋；四類 | `csi.effective_coverage`、`COVERAGE_GROUP`；報表「覆蓋重算」 | `test_coverage_impact…`、`test_partial_coverage_is_never_upgraded` | 已實作＋測試 |
| P1-5 | 重要度依錨點；合併 UR 重評 | `IMPORTANCE_ANCHOR_MISMATCH`、`IMPORTANCE_STALE_AFTER_MERGE`（人工重要度審查後自動消失） | `TestImportance`（2）、`TestCSIRunP1` | 已實作＋測試 |
| P1-6 | r 量尺、未評估≠0、負向不進 QFD | 既有（schema、`RELATION_NOT_EVALUATED`、`NEGATIVE_IN_MAIN_MATRIX`）；補測試 | `TestScaleAndNull`（3） | 已驗證（無需改程式） |
| P1-7 | SOC 以理論機制重評，不要求 SOC 術語 | `dimension_rationales` schema、`SOC_RATIONALE_INCOMPLETE`、提示詞 `rules_csi.md ## evaluate_soc` | `TestSOCRecords`（2）、`TestPackets.test_prompts` | 已實作＋測試；新評分需新 Run |
| P1-8 | DR12–DR16／UR12–UR16 為何無法評估 | 棄權診斷欄位；Run G 唯讀覆核 | 覆核報告 §5 | 人工決定（草擬：DR12／14／15 推理不足、DR13 證據不足、DR16 評估限制） |
| P1-9 | DR18 SOC 4/4/3 | 提示詞「不因看似支持心理而加分」 | 覆核報告 §6 | 人工決定（未見加分；與 DR21 判準不一致） |
| P1-10 | DR21 視為設計解方 | `dr_type`、`design_assumptions` schema 與報表 | `TestDRQuality`、`test_decision_pdf…` | 已實作；Run G 判斷見覆核報告 §7 |
| P1-11 | UR26 部分覆蓋保留 | 覆蓋重算不升級 partial；PDF 第 4 頁固定列缺口 | `test_partial_coverage…`、`test_decision_pdf…` | 已實作＋測試 |
| P1-12 | 區分設計解方／跨功能要求／專案限制 | `dr_type`；報表第 5、7 頁 | `test_cross_functional_role…` | 已實作＋測試 |

## P2 穩健性、屋頂矩陣與報表

| # | 議題 | 程式變更 | 測試 | 結果 |
|---|---|---|---|---|
| P2-1 | 保留 Min–Max 與乘法 | `scoring.py`、`calc.py`、`sensitivity.py` 未改（方法學清單比對） | `test_scoring_module_is_still_pinned`、方法學不變性檢查 | 已驗證 |
| P2-2 | 正規化、DR 集合、加權加法敏感度 | `supp_sensitivity.py`（錨點、逐一移除 DR、放回排除 DR、明確 α 清單） | `TestSupplementarySensitivity`（4） | 已實作＋測試 |
| P2-3 | 相對零的正確解讀 | `RELATIVE_ZERO_ZH`；PDF 第 5、6 頁、Excel | `test_normalization_and_relative_zero`、`test_decision_pdf…` | 已實作＋測試 |
| P2-4 | 屋頂全配對狀態 | `csi_reporting.roof_states`（未評估／已初篩／已深審／已由人確認） | `test_roof_states` | 已實作＋測試 |
| P2-5 | 跨功能條件與數值排序分開（DR17、DR18） | `csi_reporting.dependencies`（類型或文字引用推定）；PDF 第 7 頁 | `test_cross_functional_role…` | 已實作；Run G 推定 DR17、DR18 為跨功能 |
| P2-6 | PDF 依決策流程重排 | `exports/decision_pages.py`；`pdf.write_pdf` 版型切換；`--layout` | `test_decision_pdf_sheets_and_status`、`test_legacy_layout_still_available` | 已實作＋測試 |
| P2-7 | Excel 保留完整紀錄 | `exports/xlsx_csi.py`（9 個新工作表），既有工作表不動 | 同上 | 已實作＋測試 |
| P2-8 | 區分完整／暫定／部分／開發測試 | `csi_reporting.result_status`；PDF 每頁標示；匯出檢查 3 項新增 | 同上；Run G 副本匯出為「開發測試｜已決策｜部分結果」 | 已實作＋測試 |

## 架構與其他約束

| 約束 | 處置 | 驗證 |
|---|---|---|
| 七代理、四階段、G1–G4、G1 四大項、G2 五大項 | 新代碼全部歸入既有大項（`csi.GATE_ITEM`） | `test_csi_codes_sit_under_the_existing_major_items` |
| 不改公式、不新增代理、不引入未核准門檻 | 計算模組雜湊不變；檢核皆為結構事實 | 方法學清單 `tools/methodology_manifest.py`、資料包 72/72 逐位元組比對 |
| UR 數量例外維持個案決議 | 新 Run 預設 `strict_20`；試行規則須寫個案決議編號與案例 | `test_ur_limit_tier.test_new_runs_default_to_strict…` |
| 舊 Run 不變 | CSI 只在建立時寫入 `csi_rules` 的 Run 生效；舊提示詞與輸出契約不變 | `TestPackets`、既有 660 項回歸 |
| 不覆寫既有 Run | Run G 只讀；匯出用副本 | Run G 52 檔逐檔 SHA-256 前後相同 |

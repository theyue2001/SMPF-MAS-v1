# R3-CANDIDATE-RULES-v2 實作說明（引擎 0.27.0）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜依據：
- RD-R3-B12C-R7-20261203：DX-1～DX-6 條件核准，R-8 (a)。
- RD-R3-B12C-S-20261203：V2-1～V2-8，附第 10 節的六項修正。
- RD-R3-B12C-T-20261203：規劃文件連同第 10 節作為實作依據。
- RD-R3-B12C-TERM-20261203：build12c 終止後實作 v2，另加範圍擴大的婉拒機制。

規格見 `docs/R3_CANDIDATE_RULES_V2_PLAN_20261203.md`，兩處不一致時以第 10 節為準。

## 1. 怎麼啟用、什麼不變

- **啟用方式：** v2 要逐 run 選用，設定 `r3_ruleset: "v2"`，範例在 `configs/synthetic_r3_engineering_test_v2.json`。v2 保留 v1 的全部規則（C-8～C-11），再加上本文件的規則。
- **既有 run：** v0、v1 的 run 與封包都不變。
  - 封包標籤：v1 是 `+GOV1`，v2 是 `+GOV1+GOV2`。
  - v2 的欄位只出現在 v2 封包的輸出合約裡。
  - 已有的 v1 run 不遷移。
- **不改的部分：**
  - QFD、SOC 公式，量表，權重，排序政策；
  - 代理權限，強制覆核，C-10c，C-11；
  - `allow_formal_run`。
- **人方紀錄：** 人方紀錄區新增三個鍵：`human/criterion_clarifications`、`human/design_inference_authorizations`、`human/scope_declines`。只有人方角色可以寫，任何代理的讀寫權限都沒改。

## 2. 規格對照

| 規格 | 內容 | 位置 |
|---|---|---|
| R-8、C2 | UR 與子面向文字切成片段，逐段對應證據；片段依序串起來（去標點空白）必須等於原文 | `r3_v2.map_findings`；`stage1_output` 的 `r3_text_map` |
| 4.2 (2) | `supported` 片段：所引證據必須是該 UR 有引用的授權證據，引文必須是該證據原文的子字串 | 同上，`R3_UR_QUOTE_INVALID` |
| 4.2 (4) | 含 `inferred` 或 `design_inference` 片段時，支持類型不得是 `direct` | `R3_SUPPORT_TYPE_INCONSISTENT` |
| C1 | 引文只是必要條件。檢核者逐段判讀 `supports`、`partially_supports`、`does_not_support`，缺判讀就是無效答案 | `r3_v2.g1_items`、`validate_assessments`、`assessment_findings_g1` |
| R-8 (a)、P5 | 判準用語判讀：只由判準支持時不可豁免；證據原文也這樣說而且判讀為支持時，不觸發 | `R3_CRITERION_WORDING_UNSUPPORTED`；資訊 `R3_CRITERION_WORDING_SUPPORTED` |
| C3 | 沒有證據支持的主張不可豁免，也不能由人確認。只有三種方式可以清除：移除主張、研究者授權為設計推論、加入新的授權證據。改標籤清不掉 | `r3_v2.carried_claims`；`r3_audit.NON_WAIVABLE`，且不在 `PERSON_CONFIRMABLE` |
| C4 | 研究者只能用兩種 payload 處理 UR 內容：`criterion_clarifications`、`design_inference_authorizations`；新證據走資料匯入。其他寫法拒收。核心依據可以是 `registered_criterion_clarified` | `r3_v2.validate_ur_content_payload`、`core_problem_v2`；`r3_gov_flow._v2_plan` |
| D-22（E1～E10）、C5 | 重新設計出口；`addressed_reasons` 必須等於原有的全部第 4 類原因；引擎對所有後繼假設重新判定類別 | `r3_v2.redesign_exit`、`apply_exits`、`lowered_after_return`、`redesign_items` |
| 第 3 節 | 「移除能力」三重驗證 | `r3_v2.removed_capabilities` |
| 第 5 節 | `keep_assumption_unverified` 與出口：原 ID 修訂可以走出口；被取代時不適用 | `redesign_exit` 的 E10 |
| C6 | 假設沿革：原 ID 修訂、取代、消失、ID 重複使用 | `r3_v2.lineage_findings`、`lineage_record`；`stage2_output` 的 `supersedes`、`redesign` |
| P1 | B1 由獨立 QC 判讀，A 由自我檢核判讀；兩者用同一組判讀項目與同一套確定性條件 | `quality.semantic_review`（B1）；`domain.SelfCheck.check`、`baseline._v2_after_check`（A） |
| 2026-12-03 第 3 節 | 研究者婉拒範圍擴大 | `r3_v2.validate_scope_declines`、`decline_items`、`decline_effects`；`quality._v2_declines`；`workflow`（婉拒後重新跑 QC） |
| 匯出 | X05 的假設列標示「重新設計後列第 3 類（原第 4 類，第 n 版）」與「取代 …」；活頁簿的研究者決定頁加 v2 決定、出口與沿革 | `r3_gov.x05_rows`、`r3_export`、`exports/xlsx_r3.py` |

## 3. 範圍擴大的婉拒（只有 B1，只有研究者）

研究者用 `accept` 點名 `R3_SCOPE_EXPANSION_REQUEST` 議題，並在 payload 附 `scope_declines`：

```
[{issue_id, rationale, coverage_gap {need_ids, gap, improvement}, risk_statement, affected_need_ids}]
```

| 研究者條件 | 引擎的處理 |
|---|---|
| 不是滿足核心需求所必需 | 受影響的 UR 包括研究者寫的，以及引擎推得的：UR 本身、覆蓋紀錄的 UR、既有 DR 有關聯的 UR。只要其中有核心或判不出的 UR 沒有完整覆蓋，或有開著的核心覆蓋議題，就拒收 |
| 明確記錄覆蓋缺口 | `coverage_gap.gap` 必填，記入紀錄、閘門報告（`R3_SCOPE_EXPANSION_DECLINED`）、匯出 |
| 不引入不可接受的重大風險 | 必須填 `risk_statement`。同一項目上有開著的 R05 第 4 類、R08 高衝突或嚴重度下限、安全覆核阻擋、傷害標籤缺漏時，拒收 |
| 證據忠實與強制覆核仍然滿足 | 婉拒只會清掉自己那一項請求，其他議題一律不碰；QC 也逐項判讀 |
| 由獨立 QC 重驗 | 婉拒記錄後，引擎要求 QC 在**同一版本**上重跑，判讀項目是 `scope_decline:<項目>`。四項條件都成立才生效。QC 沒有確認以前，議題是 `R3_SCOPE_DECLINE_PENDING_QC`；QC 不認可時是 `R3_SCOPE_DECLINE_CONTESTED`。這兩個議題都不可豁免，也不能由人確認 |
| 沒有授權的修訂，輸出就不能有實質改變 | 婉拒不產生新版本，也不算一輪修訂預算。被婉拒的項目之後仍在修訂範圍之外 |

其他：
- 模擬決定一律拒收。
- 婉拒也拒收以下情況：附在 `request_revision` 上，或沒有在 `issue_ids` 點名該議題。
- 預算用完時，婉拒照樣可以使用，因為它不是修訂；一般退回仍然被拒。

## 4. 工程詮釋（研究者確認前為候選）

規格沒有寫到、由開發端決定的地方：

| # | 詮釋 | 理由 |
|---|---|---|
| I-1 | `partially_supports` 另立不可豁免的退回議題 `R3_UR_CLAIM_PARTIALLY_SUPPORTED` | C1 寫「必須縮窄文字，或改標 inferred」，但沒有指定議題代碼 |
| I-2 | v2 的 A 自我檢核也可以回報 v1 的 QC 代碼，例如 `SAFEGUARD_*` | E7 要「沒有相反意見」，A 和 B1 才有對等的依據；v1 的 A 沒有這些代碼 |
| I-3 | `R3_ASSUMPTION_LINEAGE_MISSING`：消失的假設帶有傷害，或有驗證類型時，是退回；屬於已確定的推論時，只記為資訊 | 避免低風險的整理被反覆退回，同時不讓風險紀錄無聲消失 |
| I-4 | `supported` 片段引用的證據，必須是該 UR 有引用的 Evidence ID | 對應必須能追溯到 UR 自己的證據 |
| I-5 | C3 以「正規化後的片段文字」追蹤主張；改標成 `inferred` 不算清除 | C3 列出的三種清除方式不包括改標籤 |
| I-6 | E9：同一出口（同一 DR、同一假設、同一原版本）在後續版本重新檢查時，不算第二次 | 出口會隨每一版重驗；E9 要防的是同一 DR 第二次降類 |
| I-7 | E7 計入 QC 對該 DR、DR 的假設、DR 的關聯格提出的相反意見 | 保守的讀法：寧可回到要人確認 |
| I-8 | E6 只檢查覆蓋紀錄中由該 DR 單獨支撐的 UR | 有多個 DR 支撐時，引擎判斷不了是哪一個 DR 造成缺口；由檢核者的 need_effect 判讀 |
| I-9 | 第 3 節的「關鍵片段」：被移除項目的原文切成子句，長度 4 字以上的子句不得仍出現在新版的需求文字中 | 規格只寫「正規化後比對」 |
| I-10 | 婉拒的效果記為 `waived_by_human`，並在 detail 加 `resolved_by: researcher_scope_decline` | 閘門報告的 resolution 列舉值沒改，以免影響既有的匯出與統計 |
| I-11 | 有婉拒在等 QC 重驗時，即使確定性檢查會退回，QC 仍照跑 | 預算用完時退回不會發生，婉拒會卡住 |
| I-12 | C4 的判準釐清只在 G1；文字不得提到 E、UR、DR 編號；只有研究者能做（模擬決定拒收） | 規格 10.1：「一般性描述，不點名證據」 |
| I-13 | v2 的開關（`redesign_exit` 等）是固定值，不能在 run 設定中調整 | 這些是規則，不是參數 |

## 5. 代理規則改寫稿（依 D-17 送研究者審閱）

`smpf_mas/prompts/rules_r3_gov_v2.md`，只附在 v2 封包，A 與 B1 收到逐字相同的內容。規則凍結前要研究者審閱。

| 任務 | 新增的規則 |
|---|---|
| common | 判準、判準的例子、研究者的釐清與決定都不是證據；不得當成證據引用，也不得把它們的用語寫進 UR |
| structure_needs（A 的 self_revise_needs 共用） | 寫 `r3_text_map`，片段分四種；核心判定只依判準；B1 可依研究者的釐清判定（`registered_criterion_clarified`） |
| revise_needs | 修訂時同步更新 text map；被判為沒有證據支持的主張，改標籤清不掉 |
| translate_qfd（A 的 self_revise_requirements 共用） | `supersedes`、`redesign` 紀錄；沿革規則；重新設計出口的條件；`keep_assumption_unverified` |
| revise_requirements | 照抄 `supersedes` 與 `redesign`，除非這次的決定涉及它們 |
| semantic_qc | 四類判讀項目的答法 |
| self_check | 同 semantic_qc，並要求自我檢核從嚴 |

## 6. 回歸測試

完整測試指令：`python -m unittest discover -s tests -t .`

- `tests/test_r3_gov_v2.py`：函式層級 50 項。
- `tests/test_r3_gov_v2_flows.py`：A、B1 流程 7 項。

| 規格測試 | 測試 |
|---|---|
| T22-01、T-C5-P、T-C6-P1 | `test_t22_01_substantive_redesign_exits` |
| T22-02、T-C6-N1 | `test_t22_02_t_c6_n1_gone_without_supersedes` |
| T22-03、T22-16 | `test_t22_03_and_16_label_or_assumption_structure_only` |
| T22-04 | `test_t22_04_wording_or_cannot_judge` |
| T22-05 | `test_t22_05_harm_category_dropped` |
| T22-06 | `test_t22_06_need_response_is_out_of_scope` |
| T22-07 | `test_t22_07_researcher_constraints_exclude_the_exit` |
| T22-08 | `test_t22_08_contrary_checker_finding` |
| T22-09 | `test_t22_09_one_exit_per_dr_and_gate` |
| T22-10 | `test_t22_10_core_partial_coverage_still_escalates`、`test_e6_lower_fulfilment_needs_partial_coverage` |
| T22-11 | `test_t22_11_returning_to_the_old_design_is_s1` |
| T22-12、T22-19 | `test_t22_12_19_same_inputs_same_deterministic_verdict`；流程 `test_b1_and_a_packets_carry_v2_and_the_checks_answer_it` |
| T22-13、T-R8-06、T-REG-v1 | `test_t22_13_v1_run_has_no_exit`；`RegressionV1`（3 項）；以及既有的全部 v0、v1 測試 |
| T22-14 | `test_t22_14_no_assessment_no_objection_is_not_enough` |
| T22-15 | `test_t22_15_changed_elements_outside_the_diff`、`test_old_vs_new_must_be_verbatim` |
| T22-17、T22-18 | `test_section3_capability_removal` |
| T22-20、T22-21 | `test_t22_20_21_keep_assumption_unverified` |
| T-R8-01、T-C1-N1 | `test_c1_n1_correct_quote_judged_not_supporting` |
| T-R8-02 | `test_r8_02_p5_criterion_wording_also_in_the_evidence` |
| T-R8-03 | `test_r8_03_quote_must_be_verbatim` |
| T-R8-04 | `test_r8_04_direct_ur_with_an_inferred_segment` |
| T-R8-05、T-C3-N1、T-C3-N2 | 流程 `test_neither_researcher_nor_simulation_clears_an_unsupported_claim`（預算用完後，研究者與模擬的 accept 都清不掉） |
| T-C1-P | `test_c1_positive_quote_and_supports` |
| T-C1-N2 | `test_c1_n2_correct_quote_without_assessment_is_an_invalid_answer`；流程 `test_a_self_check_without_v2_assessments_is_invalid` |
| T-C2-P、T-C2-N | `test_c2_positive_segments_join_back`、`test_c2_negative_unmapped_part`、`test_c2_sub_aspects_are_mapped_too` |
| T-C3-P | `test_c3_carried_claim_cleared_only_by_removal_authorisation_or_new_evidence` |
| T-C4-P1 | `test_c4_p1_core_by_a_clarified_criterion` |
| T-C4-P2 | `test_c3_carried_claim_…`（授權的設計推論那一段） |
| T-C4-N1 | `test_c4_researcher_payloads` |
| T-C4-N2 | `test_c4_n2_clarification_cited_as_evidence` |
| T-C5-N1、T-C5-N2 | `test_t_c5_n1_only_one_reason_addressed`、`test_t_c5_n2_claimed_but_a_reason_still_holds` |
| T-C6-P2、T-C6-N2、T-C6-N3 | `test_t_c6_p2_one_replaced_by_two`、`test_t_c6_n2_id_reused_for_a_different_assumption`、`test_t_c6_n3_lost_safeguard_dependency` |
| 婉拒：正向 | `ScopeDecline.test_positive_…`、`test_effect_only_after_qc_…`；流程 `test_decline_clears_only_the_expansion_after_qc_without_a_revision`（預算用完時：只清除該項請求，QC 在同一版本重跑，版本數與預算都不變，不相關的阻擋仍開著） |
| 婉拒：負向 | `test_negative_core_requirement_needs_the_expansion`、`test_negative_gap_risk_role_and_target`、`test_negative_open_material_risk_on_the_item`；流程 `test_qc_contests_the_decline`、`test_refusals_under_the_exhausted_budget`、`test_budget_exhausted_plain_return_refused` |

結果：見第 7 節。

## 7. 結果

**測試：**
- 完整測試套件 **1379 項通過**（跳過 5 項，與 0.26.2 相同）。0.26.2 是 1322 項，新增 57 項：函式層級 50 項、流程 7 項。
- 既有測試只改一處：`test_r3_gov_v1` 原本斷言 `r3_ruleset: "v2"` 會被拒收；現在 v2 是合法的規則集，改為斷言 `v3` 被拒收。
- 決策權限表 `configs/decision_authority.v1.json` 補上 v2 的議題代碼：
  - 證據忠實與沿革的退回議題列 L2；
  - 婉拒等待或被質疑列 L3；
  - 出口、婉拒成立、P5 列為資訊。

**v0、v1 不變的核對：**
- 比較了 385 項，全部逐位元組相同：
  - 5 種規則標籤下的 55 份封包輸出合約；
  - 330 份組合後的提示文字。
- 比較的是 0.26.2（14b3d6a）與 0.27.0，紀錄在 `docs/r3_v2_regression/V1_PACKET_IDENTITY_20261203.json`。
- 核對中發現一個差異並已修正：關閉 `supersedes` 時，v1 假設物件被多加了一個空的 `required` 清單。意思相同，但位元組不同，所以改掉，並加測試。

**實作中的發現：**
- 確定性檢查若會把輸出退回代理，QC 不跑（P2a 的既有行為）。預算用完時，這會讓研究者的婉拒永遠等不到 QC 重驗。
- 已改為：有婉拒在等重驗時，QC 照跑（I-11）。

## 8. 下一步

- 代理規則改寫稿（第 5 節）與工程詮釋（第 4 節）送研究者審閱。
- 新的 A／B1 洗衣開發測試：案例 `SYN_R3_LAUNDRY_RCC2`（研究者確認的 CC04），規則 v2，事前原則在建套件前提交。

## 9. 引擎 0.27.1：修正 ENG-B13-01（2026-12-03）

**發現經過：** build13 的 B1 實跑發現這個缺陷，完整紀錄見 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/build13_engine_0.27.0_v2_rcc2/ENG-B13-01_DEFECT_RECORD.md`。

**缺陷：** v2 的輸出結構要求子面向帶 `r3_text_map`，v0.10.7 的 G1-01 子面向檢查卻只准四個欄位。這項議題不可豁免，所以：
- B1 的 v2 輸出只要有子面向，就一定被退回；
- 語意 QC 永遠不會執行；
- A 走另一條檢查，不受影響。

**修正：**
- `r3_v2.subaspect_extra(config)` 只在 v2 回傳 `("r3_text_map",)`。
- `rules_v0107.subaspect_problems` 與 `g1_findings` 改為接受額外欄位，G1 檢查與裁決預覽都會傳入。
- v0、v1 的檢查與訊息不變。
- 其他未知欄位仍然拒收。
- text map 的內容由 `map_findings` 檢查。

**回歸測試：** 新增 2 項（`SubAspectTextMapENGB1301`）。在 0.27.0 上兩項都不通過（失敗 1、錯誤 1），失敗時出現的議題代碼與實跑相同；在 0.27.1 上兩項都通過。

**沒有改動：** 公式、量表、權重、排序政策、代理權限、閘門放行條件。

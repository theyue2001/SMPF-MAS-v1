# 測試結果：UR 結構化子面向（引擎 0.9.1，RD-SUBASPECT-20261119）

日期：2026-11-19｜狀態：開發試行，規則尚未核准｜所有變更都未 commit

## 1. 全套測試

```
python -m unittest discover -s tests -t .
Ran 748 tests in 316.330s
OK (skipped=1)
```

748 項 = 0.9.0 的 724 項加上本次新增的 24 項。既有測試全部通過，沒有修改任何既有測試。

## 2. 新增測試（`tests/test_subaspects.py`，24 項）

| 類別 | 測試 | 驗證內容 |
|---|---|---|
| Schema 相容性 | `test_stage1_ur_details_without_and_with_sub_aspects` | 舊紀錄（沒有子面向）仍然有效；正確的子面向有效；只有 1 項、多出 weight 欄位、編號格式錯誤都會被拒絕 |
| | `test_stage2_coverage_without_and_with_aspect_coverage` | 沒有 `aspect_coverage` 仍然有效；狀態值不合法會被拒絕 |
| | `test_packets_offer_the_optional_fields_but_do_not_require_them` | 代理任務包的輸出 schema 有提供新欄位，但不是必填 |
| | `test_new_codes_have_items_and_authority` | 新代碼都對應到 G1-01 或 G2-03，也都登錄在決策權限表 |
| G1 檢核 | `test_sound_sub_aspects_pass_and_the_inferred_part_stays_visible` | 正確的子面向通過；direct UR 中的推論子面向會列出資訊 |
| | `test_no_sub_aspects_no_change` | 沒有子面向時，G1 檢核結果與先前相同 |
| | `test_invalid_sub_aspects_go_back_to_the_agent` | 證據不屬於該 UR、證據為空、支持類型不合法、只有 1 項，都會退回代理 |
| | `test_a_direct_ur_cannot_have_only_inferred_parts` | UR 層級的支持類型必須等於最強的子面向 |
| 研究者決定 | `test_revise_may_set_sub_aspects` | `correct_details` 可以指定子面向；證據不屬於該 UR、或推論型 UR 底下有 direct 子面向，都會被拒絕 |
| | `test_split_parts_may_carry_their_records` | split 的部分可以帶自己的紀錄；預檢會預覽，保留原編號的部分保留原紀錄 |
| | `test_fidelity_compares_sub_aspects_as_data` | 順序不同但內容相同時視為一致；推論子面向被改成 direct、或子面向被刪除，都會判為「未照決定執行」 |
| G2 逐子面向覆蓋 | `test_both_parts_covered` | 兩個子面向都被覆蓋時，不產生任何議題 |
| | `test_one_covered_part_never_makes_the_ur_full` | 只覆蓋一個子面向卻標 full，會退回代理 |
| | `test_partial_ur_lists_each_part` | 部分覆蓋的 UR，其覆蓋缺口議題會逐項列出子面向的支持類型與狀態 |
| | `test_missing_or_unknown_aspect_coverage` | 缺子面向判斷、出現不存在的子面向、UR 沒有子面向卻填了子面向，都會退回代理 |
| | `test_a_part_without_a_valid_dr` | 子面向的支撐 DR 必須對該 UR 有 r>0 |
| | `test_exclusion_of_a_parts_only_dr_goes_to_a_person` | 子面向唯一的 DR 被研究者排除時，交研究者決定（escalate、可豁免） |
| | `test_effective_coverage_after_dr_changes` | 有效 DR 改變後逐子面向重算；只要有子面向不是 full，UR 就不會是 full；沒有子面向時行為不變 |
| | `test_coverage_impact_sees_a_dr_named_only_for_a_part` | 只出現在子面向的 DR 被移除時，也會要求重判覆蓋 |
| Stage 1 → Stage 2 交接（完整 Run） | `test_sub_aspects_travel_from_stage1_to_stage2_and_g2_judges_each` | Stage 1 寫入的子面向通過 G1，原樣出現在 QFD 轉譯代理的輸入中；其他 UR 的交接內容不變；G2 的覆蓋缺口議題逐項列出子面向 |
| | `test_a_ur_claimed_full_with_one_uncovered_part_is_returned` | 完整 Run 中，轉譯代理只覆蓋一個子面向卻標 full，G2 會退回；代理修正後，再交研究者決定覆蓋缺口 |

測試使用合成案例的複本（`07_Pilot_Cases/synthetic_01` 會先複製到暫存資料夾），沒有執行 `07_Pilot_Cases/run_synthetic_cases.py`。

## 3. 其他檢查

| 檢查 | 結果 |
|---|---|
| `python -m smpf_mas validate-spec` | `engine_version: 0.9.1`、`scoring_sha256_ok: true`（計算模組沒有變動） |
| v0.10 資料包逐位元組比對 | 72／72 相同 |
| 原 Run `RUN-20261119T014433-72601b` | 14 個檔案的 SHA-256 前後相同 |
| G1 草稿 v4 預檢（在 Run 副本上執行） | 有效；32 項議題都有決定；UR 25 → 25；級距為 review |
| CSI 引文檢核（研究者指定的紀錄文字） | 0 筆；v3 留下的 5 處「標籤加引號」已在 v4 拿掉 |

## 4. 限制

- 這是單一個案的開發試行，不構成實證驗證。
- 以下三項提案沒有實作，所以 UR18 的 S05-0008 仍要在 G2 人工確認：
  - 只保留在紀錄中、不算支持的證據欄位（`context_only_evidence_ids`）；
  - 關係理由對應到哪個子面向（`relation_notes[].aspect_ids`）；
  - Excel／PDF 匯出的子面向欄位。
- 在真實 Run 中，子面向能否被逐項判斷，要到本 Run 的 G2 才能驗證。

# G1 決定草稿 v5（定稿候選）：審閱說明（RUN-20261119T014433-72601b）

**狀態：定稿候選，尚未送出。** 本版依研究者 2026-11-19 的十點指示修改，並採用選項 A：引擎先升到 0.9.1，加入結構化子面向。決定由研究者自行送出，送出前都不生效。UR 數量例外不會自動核准，也不會自動進入 G2。

- 目前要回應的請求：`REQ-G1-20261119T034017-87fddb`（空輸出造成的 G1 請求，**不要回應它的議題，只用來重開局部修訂**）
- 原本的 32 項議題：`REQ-G1ADJ-20261119T033921-438568`（失敗的裁決請求，歷史保留）
- 草稿檔（v5）：`runs/TEST_G_INTERVIEW15/G1_adjudication_draft_RUN-20261119T014433-72601b.json`
- 前版保留對照：同資料夾的 `….v1／v2／v3.json` 與 `….v1／v2／v3.md`
- 產生腳本與預檢結果：`runs/TEST_G_INTERVIEW15/QF_TRIAL_NOTES/make_g1_draft_v5_72601b.py`、`G1_adjudication_precheck_v5_72601b.json`
- 修復紀錄：`docs/QF_G1_RECOVERY_20261119.md`、`docs/QF_G1_RECOVERY_TEST_RESULTS_20261119.md`
- 引擎變更與測試：`docs/QF_SUBASPECT_SCHEMA_PROPOSAL_20261119.md`（已更新為實作紀錄）、`docs/QF_SUBASPECT_TEST_RESULTS_20261119.md`

## 0. 為什麼有 v5：送出 v4 後被傳輸防護擋下

v4 送出後，Stage 1 局部修訂在傳給代理前被擋下，**代理沒有被派出**，Run 停在 G1。完整經過、原因與修復見 `docs/QF_G1_RECOVERY_20261119.md`。

- **原因**：UR13 的決定理由寫了「語意 QC 86300727」（QC 議題編號前 8 碼，剛好全是數字）。防護規則把連續 8 位數字視為可能的識別碼。執行紀錄第 26、32、39 筆都是 `long_digit_sequence`。
- **v5 相對 v4 的唯一修改**：把 UR13 理由中的「語意 QC 86300727」改成「語意 QC SEMANTIC_QC_SOLUTION_AS_NEED@UR13」（用代碼與對象引用）。議題編號本身仍留在 `advisory_responses`（不會傳給代理）。逐欄比對，其他內容與 v4 完全相同。
- **引擎升到 0.9.2**：預檢與送出都會跑防護自己的檢核；被擋、失敗或空的代理呼叫算執行失敗，不寫成 Stage 1 輸出、不觸發 G1 檢核與人工請求；若 G1 請求檢核的是空輸出，局部修訂改以最後一份非空的提案（v1，25 筆 UR）為基準，並採用原本的 32 項議題。防護規則沒有放寬。
- **目前的資料狀態**：
  - 原本 25 筆 UR（`stage1/needs` v1）與證據完整保留。
  - 三份空輸出（v2–v4）、對它們的 G1 報告、失敗的裁決請求和你送出的 v4 裁決紀錄，全部保留為歷史，沒有改寫。
  - 失敗那次裁決曾寫入「UR22 排除」。新裁決送出時，這個排除會被新的決定取代，所以你可以改變主意。
  - 目前的 G1 預覽顯示「24 → 25」，是因為 UR22 暫時處於已排除狀態；送出新裁決後會重新計算，最終仍是 25 筆。

## 1. v4 相對 v3 的修改（v5 沿用，未再變動）

### 1.1 UR24／UR26 分類（研究者決定）

| UR | 需求文字 | 第一層（次） | 第二層（次） |
|---|---|---|---|
| UR24 | 減少睡眠不足與疲累（多與熬夜趕工有關）對精神狀態、做事效率與品質的影響 | behavioral（—） | use（emotion） |
| UR26 | 減輕長時間打字與使用滑鼠造成的手腕痛 | visceral（behavioral） | use（—） |

- UR24 的次要面向保留 emotion。證據是 S13-0025「容易陷入憂鬱情緒」，以及 S12-0025「實在很不健康」。
- v3 曾提議 UR24 的次要經驗層次為 reflective。研究者沒有指示保留，本版先不列入，改列為第 5 節的待決事項。

### 1.2 S04-0024、S04-0025 的證據片段

兩則同時連到 UR24 與 UR26，但各自只以對應的片段支持，S04 只算一位受訪者。

| 證據 | UR24（睡眠與疲累） | UR26（手腕痛） |
|---|---|---|
| S04-0024 | 「睡眠跟身體狀況也會影響」 | 「像滑鼠、鍵盤用久手腕會痛」 |
| S04-0025 | 「有時候睡眠不足和身體不好會影響效率」 | 「每次打字和握滑鼠都會手腕痛」 |

- UR24 的證據來自 6 位受訪者：S01、S04、S05、S12、S13、S15。
- UR26 的證據只來自 1 位受訪者（S04）的 2 則陳述，`support_note` 明寫「不可視為兩位受訪者」。
- 兩項的 `ur_details`（支持類型 inferred、片段、拆分來源）都由研究者在 split 的 `correct_details` 指定，代理必須逐字寫入，引擎會核對。

### 1.3 結構化子面向（引擎 0.9.1）

| UR | 子面向 | 支持類型 | 證據數 |
|---|---|---|---|
| UR09 | UR09-A 完成小步驟的成就感與獎勵 | direct | 3 |
| | UR09-B 看見長期累積的進展而建立信心 | direct | 6 |
| | UR09-C 與同儕或過去的自己比較時不陷入自我懷疑 | **inferred** | 3 |
| UR11 | UR11-A 看見同學朋友的狀態、互動與分享進度 | direct | 4 |
| | UR11-B 知道別人也在承受壓力而不覺得孤單 | **inferred** | 2 |
| UR14 | UR14-A 建模與實體模型製作（含提升自身製作能力的學習途徑） | direct | 14 |
| | UR14-B 渲染、場景修圖與展板排版 | direct | 3 |

- UR09、UR11 的 UR 層級仍標 direct。G1 會另外列出一筆資訊，寫明「direct 只涵蓋直接陳述的子面向；UR09-C／UR11-B 是 inferred」，推論部分不會被 direct 蓋掉。
- UR14 維持一項。A、B 是否應為獨立需求仍待後續校準，這件事寫在 `integration_note` 與決定理由中。

### 1.4 引號修正（文字內容不變）

送出前用 CSI 引文檢核比對，發現有幾處引號標的不是證據原文：
- UR18 的 `support_note` 有 2 處「標籤加引號」。G1 重檢時會被判為**紅字**（引文不在證據中），而且不可豁免。
- UR09、UR14 的 `integration_note` 另有 3 處，會列為資訊。

本版只拿掉這些引號，文字內容不變。UR18 的決定本身是研究者已核准的；修改後，所有引號內的文字都能在證據原文中找到。

## 2. 引擎 0.9.1 實作摘要（選項 A）

| 項目 | 內容 |
|---|---|
| Stage 1 欄位 | `ur_details[].sub_aspects`（選填）：`aspect_id`、`text`、`support_type`、`evidence_ids` |
| 交接 | `views.approved_needs()` 把子面向附在 UR 上交給 Stage 2；沒有子面向的 UR 交接內容不變 |
| Stage 2 欄位 | `coverage[].aspect_coverage`（UR 有子面向時必填）：每個子面向各有 `status`、支撐 DR、`gap` |
| G1 檢核 | `UR_SUBASPECT_INVALID`（return）：少於 2 項、編號錯誤、證據不屬於該 UR、UR 層級支持類型不是最強的子面向 |
| G2 檢核 | `COVERAGE_ASPECT_MISSING`（return）：子面向缺覆蓋判斷 |
| | `COVERAGE_ASPECT_INCONSISTENT`（return）：只有部分子面向被覆蓋，UR 卻標 full；或子面向的支撐 DR 對該 UR 沒有 r>0 |
| | `COVERAGE_ASPECT_GAP`（escalate）：子面向唯一的 DR 被研究者排除 |
| | 未完整覆蓋的 UR，其覆蓋缺口議題會逐項列出各子面向的狀態 |
| 完整性重算 | 有效 DR 改變後逐子面向重算；只要有一個子面向不是 full，UR 就不會被算成 full |
| G1 決定 | `correct_details` 可以指定 `sub_aspects`；split 的每個部分也可以帶 `correct_details`。引擎會核對代理是否逐字寫入，預檢也會預覽 |
| 不變 | 公式與計算模組（`validate-spec`：`scoring_sha256_ok: true`）、七代理、四階段、G1–G4 大項、UR 計數（子面向不計入）、證據紀錄、v0.10 資料包 |
| 未實作 | 提案中的 `context_only_evidence_ids` 與 `relation_notes[].aspect_ids` 不在研究者列的最小範圍內，沒有實作。UR18 的 S05-0008 仍要在 G2 人工確認，不能被當成「組員延誤」的支持 |

## 3. 測試與預檢

- 新增測試 `tests/test_subaspects.py` 共 24 項，涵蓋：Schema 相容性、G1 子面向檢核、研究者決定的驗證與逐字核對、Stage 1 → Stage 2 交接（完整 Run 流程）、逐子面向覆蓋，以及「只覆蓋一個子面向卻標 full 會被退回」的完整 Run 流程。
- 全套測試結果見 `docs/QF_SUBASPECT_TEST_RESULTS_20261119.md`。
- 預檢（在 Run 副本上執行，原 Run 14 個檔案的雜湊前後相同）：

| 項目 | 結果 |
|---|---|
| 格式 | 有效，沒有錯誤 |
| 議題覆蓋 | 32 項全部有決定 |
| 預計 UR 數 | **25**（25 − UR22 + UR26） |
| 數量級距 | `UR-LIMIT-TIER-TRIAL-0.1`，tier = review（21–25） |
| 預覽發現 | UR 數量（G1-04）；資訊 4 筆：UR09、UR11 各有推論子面向，UR24、UR26 為推論型。UR26 的紀錄已由研究者指定，不再缺漏 |
| 子面向 | UR09、UR11、UR14 全部通過 G1 子面向檢核 |
| 引文 | 研究者指定的所有紀錄文字，CSI 引文檢核 0 筆 |

## 4. UR 數量（三件事分開看）

1. **開發目標 UR ≤ 20**：25 筆沒有達到。照實回報，不為此合併或刪除需求。
2. **21–25 筆的試行審查**（RD-ULC-TIER-20261118，只適用本案）：25 筆必須由研究者逐項做 E／S／C／R／Q 審查（`limit_review`），而且要在其他 G1 議題結案之後。不能用 accept 放行，Claude 也不會代為核准。
3. **Run G 的 24 筆個案例外**（RD-G1-LIMREV-20261118）不適用於本 Run。

## 5. 送出前仍需研究者確認

| # | 事項 | 草稿 |
|---|---|---|
| 1 | 核准本草稿 v5 的全部決定（與 v4 只差 UR13 的 QC 引用格式） | — |
| 2 | UR24 是否加列次要經驗層次 reflective（依據 S13-0025） | 不加（依研究者指示只保留 emotion） |
| 3 | 決定理由開頭的「（Claude 起草…）」 | 建議改成研究者自己的確認文字 |

## 6. 送出後仍未解決

1. **UR 數量審查**：25 筆逐項 E／S／C／R／Q。要等修訂後的 UR 文字確定才起草，由研究者送出。
2. **重做語意 QC**：修改過的 UR 有 UR01、05、08、09、11、13、14、16、18、19、24、26，可能出現新的發現。UR14 可能再被標成複合需求，UR09、UR11 可能因同時有 direct 與推論子面向被標出。
3. **UR14 獨立性**：留待後續校準。
4. **G2 需要人工確認**：UR18 的關係理由如果只引用 S05-0008，不能寫成「組員延誤」。

## 7. 送出步驟（研究者在自己的終端機執行，Claude 不會執行）

審查人代號已填入 `1119test`（研究者 2026-11-19 指定）。執行第 3 步前，先把 `REQ-G1ADJ-XXXX` 換成第 2 步查到的編號。PowerShell 會把 `<`、`>` 當成重新導向符號，所以指令中不能保留角括號。

先在專案根目錄 `C:\Users\YueLiao\Downloads\mountain\SP\SMPF MAS` 確認引擎版本：
```
python -m smpf_mas validate-spec
```
輸出中應該看到 `"engine_version": "0.9.2"` 與 `"scoring_sha256_ok": true`。

（選擇性）修改草稿後重新預檢，請在 Run 的副本上執行：
```
python -m smpf_mas adjudication-check <Run 副本路徑> --payload runs/TEST_G_INTERVIEW15/G1_adjudication_draft_RUN-20261119T014433-72601b.json --out <輸出檔>
```

第 1 步：對空輸出造成的 G1 請求，重開局部修訂。引擎會以最後一份非空的提案（25 筆 UR）和原本的 32 項議題開出新的逐項裁決請求。**不要對這個請求選 accept。**
```
python -m smpf_mas decide runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b --request REQ-G1-20261119T034017-87fddb --decision request_revision --target-stage stage1 --reviewer-id 1119test --reviewer-role researcher --rationale "G1 局部修訂：依逐項裁決處理 32 項議題" --payload runs/TEST_G_INTERVIEW15/targeted_revision_RUN-20261119T014433-72601b.payload.json
```

第 2 步：查出新開出的 `REQ-G1ADJ-…` 編號（會和 `REQ-G1ADJ-20261119T033921-438568` 不同）。
```
python -m smpf_mas next-actions runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b
```

第 3 步：送出逐項裁決。
```
python -m smpf_mas decide runs/TEST_G_INTERVIEW15/B1/RUN-20261119T014433-72601b --request REQ-G1ADJ-XXXX --decision provide_input --reviewer-id 1119test --reviewer-role researcher --rationale "G1 逐項裁決（已審閱草稿 v5）" --payload runs/TEST_G_INTERVIEW15/G1_adjudication_draft_RUN-20261119T014433-72601b.json
```

第 3 步送出後，請告訴 Claude 繼續。如果送出被拒絕，會看到拒絕原因，而且什麼都不會被記錄，請求維持開啟，改正後可以再送。Claude 會依序：
1. 派送需求結構化代理執行局部修訂；
2. 跑 G1 重檢與語意 QC；
3. 停在下一個需要研究者決定的地方（預期是語意 QC 的新發現，或 UR 數量審查）。

Claude 不會核准數量例外，也不會自動進入 G2。

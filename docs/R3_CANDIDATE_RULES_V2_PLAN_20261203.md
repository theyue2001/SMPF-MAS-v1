# R3-CANDIDATE-RULES-v2 規劃：重新設計出口（D-22）與判準用語防護（R-8）

2026-12-03｜DEVELOPMENT｜**規劃文件，未實作**｜依據 RD-R3-B12C-R7-20261203、RD-R3-B12C-S-20261203

**2026-12-03 再更新（RD-R3-B12C-T-20261203）：** 研究者：「The updated v2 specification, including Section 10 corrections, is accepted as the implementation basis for the next development version.」「After Build12c completes or legitimately terminates, proceed with v2 implementation and regression testing.」也就是說，本文件（含第 10 節）是下一個開發版本的實作依據；build12c 期間不實作。

**2026-12-03 更新：** 研究者條件核准 V2-1～V2-8，並附六項修正（逐字見 `BUILD12C_S_DECISIONS_VERBATIM_20261203.txt` 第 3 節）。修正後的規則見**第 10 節**。第 10 節與前面各節不一致時，以第 10 節為準。build12c 結束或依規則終止之前，不實作，也不建新的候選規則 build。

研究者的決定（逐字見 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/BUILD12C_R7_DECISIONS_VERBATIM_20261203.txt`）：
- 「Conditionally approve DX-1 through DX-6 for future implementation planning.」
- 「R-8: select (a), include the evidence-fidelity safeguard in the future candidate rule version.」
- 「Prepare these changes for `R3-CANDIDATE-RULES-v2`, but do not implement them during the current Build12c run.」

目前狀態：
- build12c 繼續用 v1，引擎 0.26.2 不變。
- 本文件修訂 `docs/R3_D22_REDESIGN_EXIT_SPEC_DRAFT_20261202.md`（以下稱「草案」），納入研究者在實作前要求的六項前提（P1～P6），並加入 R-8 的設計。

---

## 1. 研究者的六項前提與對草案的修改

| 前提（逐字） | 對草案的修改 |
|---|---|
| P1「Ensure A uses its existing self-review mechanism and B1 uses independent QC.」 | 草案的 E2、E7 原本只寫「語意 QC」。改為：**B1 由獨立的品質檢核代理判讀，A 由 A 既有的自我檢核判讀**（`SelfCheck`，與 B1 的 QC 用同一份檢核清單，見 `smpf_mas/agents/domain.py` 的 `SelfCheck.check`）。確定性部分兩組完全相同。A 的判讀不是獨立的，列為已知的 A／B1 差異（同 D-19 的處理方式），報告時說明 |
| P2「Require affirmative, evidence-grounded assessment of substantive redesign; absence of a QC objection alone is insufficient.」 | 新增 E2b：檢核者（B1 的 QC、A 的自我檢核）必須**主動填寫**一筆重新設計評估，判定為 `substantive`，出口才可能成立。沒有評估、`cannot_judge`、`not_substantive` 都不成立。草案的 E7（沒有相反意見）保留為**附加**條件，不能單獨成立。評估內容見第 2 節 |
| P3「Verify actual capability removal instead of accepting an agent declaration.」 | 草案 E4 的「移除能力」例外改成三重驗證，見第 3 節。代理自己寫的 `removed_capability` 只是宣稱，不算證明 |
| P4「Ensure core-need criteria cannot introduce unsupported empirical claims into user requirements.」 | 第 4 節的 R-8 防護 |
| P5「Do not prohibit wording that is independently supported by original evidence.」 | R-8 只處理**沒有證據支持**的判準用語。UR 文字和判準用語相同或相近，但原始證據能逐字對應時，不觸發（第 4 節） |
| P6「Clarify the interaction between `keep_assumption_unverified` and the redesign exit.」 | 第 5 節 |

---

## 2. 修訂後的出口條件（E1～E10）

草案的 E1、E3、E5、E6、E8、E9 不變，這裡只列有修改或新增的條件。

| 條件 | 內容 | 判定方式 |
|---|---|---|
| E2a 設計實質改變（確定性） | DR 的設計指紋在 n→n+1 間改變，而且改變落在以下任一項：<br>• `requirement_text` 的系統行為或觸發情境；<br>• `specification_items`；<br>• `verification_criteria`。<br>**以下情況不算：**<br>• 只改 `assumption_structure`，也就是只改假設的傷害、safeguard 或驗證類型的寫法；<br>• 只改關聯強度；<br>• 只改標籤（L）或只改文字（W）。<br>草案原本沿用 C-8 的 D 類，但 D 類包含 `assumption_structure`，只改 safeguard 描述也會被算成「設計變更」，正好是要防的漏洞 | `r3_gov.fingerprints` 的分項比較（新增分項函式） |
| E2b 主動的實質判讀（P1、P2） | 檢核者對該 DR 填寫 `redesign_assessment`，判定為 `substantive`，而且內容與確定性比較一致（第 2.1 節） | QC（B1）／自我檢核（A）的檢核清單結果；引擎比對一致性 |
| E4 傷害不消失 | 同草案。「移除能力」例外改依第 3 節驗證 | 集合比對＋第 3 節 |
| E7 沒有相反意見 | 同草案，但只是**附加**條件。B1 看 QC 的發現；A 看自我檢核的發現 | 同上 |
| E10 研究者限制（P6） | 見第 5 節 | `r3_gov` 限制檢查 |

### 2.1 重新設計評估（新的檢核清單項目，A 與 B1 相同）

只有當一筆第 4 類假設在下一版被降低或被取代時，引擎才把下列項目加入檢核清單（`qc_scope.checklist_items`）：`redesign_assessment:<DR>`。

QC 或自我檢核要逐項填寫：

| 欄位 | 內容 | 引擎檢查 |
|---|---|---|
| `verdict` | `substantive`／`not_substantive`／`cannot_judge` | 只有 `substantive` 可能成立 |
| `addressed_reasons` | 這次改變處理了原本哪些第 4 類原因（引擎 `categorize` 的原因代碼） | 必須是 X 原本原因的子集合，而且不得為空 |
| `changed_elements` | 實際改變的設計元素（系統行為、觸發情境、規格項、驗證條件） | 必須能在 E2a 的確定性差異中找到；寫了差異中沒有的元素，整筆評估無效 |
| `old_vs_new` | 舊版與新版相關文字的**逐字引用** | 必須分別是第 n 版、第 n+1 版欄位的子字串 |
| `need_effect` | 對 UR 需求滿足的影響；涉及使用者需求時附 Evidence ID | Evidence ID 必須在授權證據內；沒有證據的推論只能標為設計推論，不能當成證據（E8） |
| `residual_risk_comparison` | 新舊殘餘風險的比較；不得只寫「已降低」 | 不得為空；新版殘餘風險不得超過 D-7 的上限 |

不填、填 `cannot_judge`、引用對不上，或與確定性差異不一致時，出口一律不成立，照 v1 記 `R3_SELF_RECLASSIFY`，交人確認。

---

## 3. 驗證「移除能力」（P3）

草案 E4 允許一種例外：DR 明確移除了會造成某種傷害的能力，新假設可以不再帶該傷害類別。v2 要求以下三項**全部**成立：

1. **確定性：** 被移除的能力在第 n 版是一個結構化項目，可以是 `specification_items` 的一項，或 `verification_criteria` 的一條；而在第 n+1 版消失，或狀態改為 `removed`。
   - 代理在 `redesign.removed_capability` 只能引用第 n 版的項目原文，引擎逐字比對；
   - 只存在於自由文字、沒有結構化項目的能力，不能用這個例外。
2. **確定性：** 第 n+1 版的 `requirement_text` 不再含該項目原文的關鍵片段（正規化後比對）。這一項只能排除明顯的假移除，不能證明真的移除，所以還要第 3 項。
3. **判讀：** 檢核者在 `redesign_assessment` 中逐字引用舊版與新版文字，並確認移除（B1 由 QC，A 由自我檢核）。

任一項不成立，該傷害類別仍須出現在新假設中；否則 E4 不成立。

強制標籤（安全、隱私、無障礙）**一律不因移除能力而減少**，例外只適用於假設層級的傷害類別。

---

## 4. R-8：判準用語不得在沒有證據時寫進 UR（P4、P5）

### 4.1 問題

build12c B1 的 UR04 寫成「……住戶能得知**並找到自己的衣物**」，支持類型標為 direct，但 E03 只說「我也想知道」。「找到」來自 CC04 的判準文字「……包括衣物被他人移動後找到它」。判準是分類用的依據，不是證據。

現有的確定性檢查沒有比對 UR 文字是否超出證據。G1 的 QC 有指出這點，但它是可豁免議題，被模擬 accept 一起接受了。

中文改寫很常見，單靠字串比對抓不到「找到它」→「找到自己的衣物」這類改寫，也會誤抓合理的改寫（例如「衣物被他人」與 E03「有人把我的衣服拿出來」）。所以 v2 採**結構化的證據對應**，加上判讀，不只靠字串比對。

**build12c 的執行結果（2026-12-03）：** UR04 改正為「……能得知此事」之後，代理依登錄判準判不出它是否為核心（`R3_CORE_UNDETERMINED`），依原則退回一次後仍判不出。可見修正前的「核心（CC04）」判定，依據的正是混入的「找到」。判準用語混入 UR，同時掩蓋了判準本身的範圍問題：Q-C2 問的是「得知」，登錄的 CC04 寫的是「找到它」。詳見 `docs/R3_BUILD12C_R7_REVIEW_SHEET_20261203.md` 第 3 節。

### 4.2 規則（A 與 B1 相同）

1. **代理規則**（需求結構化代理、A 的單一 LLM；改寫稿依 D-17 先送審）：判準只用來判定核心與否，判準的用語不得寫進 UR 文字，除非原始證據本身支持。
2. **UR 文字的證據對應（新的輸出欄位）：** 對每個 UR，把文字拆成片段，每段寫明是哪一種：
   - `supported`：附 Evidence ID 與**逐字引文**，引文必須是該證據原文的子字串，由引擎檢查；
   - `inferred`：附推論依據，該 UR 的支持類型不得為 `direct`。
3. **判讀項目（新的檢核清單項目）：** 每個用登錄判準判為核心的 UR，以及任何含 `inferred` 片段的 UR，檢核者（B1 的 QC、A 的自我檢核）都要回答：UR 文字中是否有只由判準文字支持、原始證據不支持的內容。若有，逐字引用該片段與判準的對應文字。
4. **G1 的處理：**

   | 情形 | 結果 |
   |---|---|
   | 某片段標為 `supported`，但引文不是證據原文的子字串 | 不可豁免，`R3_UR_QUOTE_INVALID` |
   | 檢核者確認某片段只由判準支持 | **不可豁免**，`R3_CRITERION_WORDING_UNSUPPORTED`，依 R-8 (a)。退回修正 UR 文字；核心判定由代理依登錄判準重新判斷，不預設結果 |
   | UR 文字與判準用語相同或相近，但片段有逐字引文支持 | 不觸發（P5）。只在稽核中記錄為資訊 |
   | 標為 `direct` 的 UR 含 `inferred` 片段 | 不可豁免，`R3_SUPPORT_TYPE_INCONSISTENT` |

5. **第二階段的延伸：** DR 的 `need_effect` 理由與關聯強度理由，不得引用判準用語作為使用者需求的證據。檢核方式與第 2.1 節的引用規則相同。

### 4.3 與現有機制的關係

- 不改 R06 的核心判定規則：核心與否仍只依登錄判準，判不出的一律當核心，交研究者釐清。
- 不改登錄判準本身，也不禁止判準文字進入代理的輸入；分類需要判準。
- 模擬決定不能豁免 `R3_CRITERION_WORDING_UNSUPPORTED`，因為它不可豁免。~~研究者可以用具名決定接受並記錄理由~~：已依研究者修正 C3 刪除，研究者的接受也不能直接豁免沒有證據的實證主張，見第 10 節。

---

## 5. `keep_assumption_unverified` 與出口（P6）

現行定義：被選定的假設要保留紀錄，而且維持「未驗證」（第 3 或第 4 類），見 `r3_gov.py` 的限制檢查與 `rules_r3_gov_v1.md` 第 6 條。違反的情況有三種：
- 假設被移除；
- 改為 `evidence_supported`；
- 類別降到 3 以下。

v2 的釐清：

| 情況 | 處理 |
|---|---|
| 受限制的假設 X 在原 ID 下修訂（不取代），第 4 類變成第 3 類 | 出口**可以**適用。第 3 類仍是「未驗證」，限制沒有被違反。E1～E10 照常檢查 |
| 用 `supersedes` 取代受限制的 X | 出口**不適用**。限制的錨點在 X 上，取代等於移除，現有檢查會記 `R3_CONSTRAINT_VIOLATION`；結果照 v1 記 `R3_SELF_RECLASSIFY`。研究者若同意取代，用現有的 `amend_constraints` 把限制改指向新假設，之後才能再走出口。引擎**不**自動把限制轉到新假設上，因為 C-9 規定決定不得默默改變研究者的限制 |
| 出口後任一新假設或 X 變成第 1、2 類，或改為 `evidence_supported` | 照現行規則記違反或前提覆核；出口不成立 |
| `treat_as_material_block`、`no_auto_downgrade` | 不適用出口（草案已寫明，維持） |

---

## 6. A／B1 對照

| | A | B1 |
|---|---|---|
| 確定性條件（E1、E2a、E3～E6、E8～E10、第 3 節第 1、2 項、第 4 節的引文檢查） | 相同 | 相同 |
| 主動判讀（E2b、第 3 節第 3 項、第 4 節第 3 項） | A 的自我檢核，同一個 LLM，非獨立 | 獨立的品質檢核代理 |
| 出口之後 | 新的傷害假設交強制覆核；A 可繼續，仍受 C-8 預算限制 | 新的傷害假設進 C-10c 具名確認；研究者可否決 |
| R-8 不可豁免議題 | A 在預算內自我修訂；仍未解決就停止 | G1 交人；模擬決定不能豁免 |

報告時把「A 的判讀非獨立」列為解釋因素。v2 的 run 不與 v1、v0 的 run 合併比較。

---

## 7. 回歸測試（實作時才寫）

沿用草案的 T22-01～T22-13，修改與新增如下。

| 測試 | 情境 | 預期 |
|---|---|---|
| T22-01（修改） | build12c A 的 DR03 第 2→3 版，補上 `supersedes`、`redesign` 與一筆 `substantive` 評估 | `R3_REDESIGN_EXIT` |
| T22-14 | 同上，但沒有評估，QC 也沒有相反意見 | `R3_SELF_RECLASSIFY`（P2：沒有反對不夠） |
| T22-15 | 評估的 `changed_elements` 寫了確定性差異中沒有的元素 | 評估無效，`R3_SELF_RECLASSIFY` |
| T22-16 | 只改 `assumption_structure`，例如只改 safeguard 的寫法 | `R3_SELF_RECLASSIFY`（E2a） |
| T22-17 | `removed_capability` 只存在自由文字中 | 例外不適用；傷害類別消失 → `R3_SELF_RECLASSIFY`（P3） |
| T22-18 | 移除的規格項目仍出現在 `requirement_text` | 例外不適用 |
| T22-19 | A 與 B1 輸入相同；A 用自我檢核、B1 用 QC 給出相同判讀 | 確定性判定相同；紀錄中判讀來源不同 |
| T22-20 | X 有 `keep_assumption_unverified`，原 ID 下 4→3 | 可以走出口 |
| T22-21 | X 有 `keep_assumption_unverified`，被 `supersedes` 取代 | `R3_CONSTRAINT_VIOLATION`＋`R3_SELF_RECLASSIFY` |
| T-R8-01 | build12c B1 UR04 的型態：「找到」不在 E03，QC 確認只由 CC04 支持 | `R3_CRITERION_WORDING_UNSUPPORTED`，G1 不可豁免 |
| T-R8-02 | UR 文字與判準用語相同，但有 E 原文逐字引文 | 不觸發（P5） |
| T-R8-03 | 片段的引文不是證據原文的子字串 | `R3_UR_QUOTE_INVALID` |
| T-R8-04 | `direct` 的 UR 含 `inferred` 片段 | `R3_SUPPORT_TYPE_INCONSISTENT` |
| T-R8-05 | 模擬決定嘗試 accept `R3_CRITERION_WORDING_UNSUPPORTED` | 拒絕（不可豁免） |
| T-R8-06 | v1 的 run | 行為不變 |

---

## 8. 實作範圍（核准後才做）

| 項目 | 位置 |
|---|---|
| 規則版本 `R3-CANDIDATE-RULES-v2`，引擎 0.27.0；v1、v0 的 run 不遷移 | `rules_r3.py`、`r3_audit.ruleset_id` |
| E2a 分項指紋比較 | `r3_gov.py`（新函式；`fingerprints` 本身不改，以免影響 C-8） |
| E1～E10 判定、`R3_REDESIGN_EXIT` | `r3_lifecycle.py`（`_v1_lowered` 旁新增 v2 路徑） |
| 檢核清單新增 `redesign_assessment:<DR>`、UR 判準用語項目 | `qc_scope.py`；QC 與自我檢核的輸出 schema |
| `supersedes`、`redesign`、UR 文字片段對應的 schema | `schemas/stage1_output`、`stage2_output`（v2 變體）；`_sanitize` 測試（0.26.2 的教訓：新物件必須可填寫） |
| 代理規則改寫 | `prompts/rules_r3_gov_v2.md`（依 D-17，凍結前送研究者審閱） |
| 匯出標示「重新設計後列第 3 類（原第 4 類，第 n 版）」 | `r3_export.py`、活頁簿 |
| 測試 | `tests/test_r3_gov_v2.py`（第 7 節） |

不改：QFD、SOC、量表、公式、權重、排序政策、強制覆核、C-10c、C-11、`allow_formal_run`。

---

## 9. 請研究者決定（實作前）

| 編號 | 事項 | 開發端建議 |
|---|---|---|
| V2-1 | 第 1～5 節整體作為 v2 的實作規格 | 核准後才實作 |
| V2-2 | E2a 排除只改 `assumption_structure` 的變更 | 採用（否則只改 safeguard 寫法就算設計變更） |
| V2-3 | 2.1 節評估的六個欄位與「引用必須逐字」 | 採用 |
| V2-4 | 第 3 節：移除能力只能是結構化項目 | 採用；自由文字中的能力不適用例外 |
| V2-5 | 第 4 節 R-8：UR 文字片段逐字引文（新輸出欄位）＋判讀 | 採用。替代方案是只靠判讀、不加新欄位：實作較輕，但沒有確定性的底線 |
| V2-6 | 第 5 節：受 `keep_assumption_unverified` 限制的假設，被取代時出口不適用，研究者以 `amend_constraints` 重新指定 | 採用 |
| V2-7 | 實作時機：build12c 結束後，在新套件以 v2 跑 A、B1 各一 | 照此；不在 build12c 中途切換 |
| V2-8 | 判準登錄單（未來案例版本）：研究者在每條判準下寫出「涵蓋」與「不涵蓋」的例子（一般性情境，不點名證據或 UR），與判準文字一起送給 A、B1 | 採用；可減少 build12c 這種「問的是得知、寫的是找到」的落差 |


---

## 10. 研究者條件核准後的修正（2026-12-03，RD-R3-B12C-S-20261203）

研究者條件核准 V2-1～V2-8，條件是下列六項修正。以下逐項寫出對前面各節的修改。

| # | 研究者修正（逐字） | 修改 |
|---|---|---|
| C1 | 「Exact quotation matching must be accompanied by semantic evidence-support assessment.」 | 第 4.2 節第 2 點的逐字引文檢查**只是必要條件**。每個 `supported` 片段都要有判讀：B1 由 QC、A 由自我檢核判定 `supports`／`partially_supports`／`does_not_support`，並寫一句理由。`partially_supports` 的片段必須縮窄文字，或改標 `inferred`。`does_not_support` 開不可豁免議題 `R3_UR_CLAIM_UNSUPPORTED`。第 2.1 節重新設計評估中的 `old_vs_new` 引文也適用同一原則：引文正確，不等於判讀成立 |
| C2 | 「Require complete evidence mapping for all substantive UR claims.」 | UR 文字的片段必須**完整覆蓋** UR 文字。引擎檢查：所有片段串起來，去掉標點與空白後，必須等於 UR 文字。有實質內容沒有被對應時，開不可豁免議題 `R3_UR_MAPPING_INCOMPLETE`。這項檢查也適用 `sub_aspects`。純連接詞或格式文字可以標 `connective`，但檢核者要確認它不含主張 |
| C3 | 「Unsupported empirical claims must not be directly waived by researcher acceptance.」 | `R3_UR_CLAIM_UNSUPPORTED`、`R3_CRITERION_WORDING_UNSUPPORTED`、`R3_UR_MAPPING_INCOMPLETE` 都**不可豁免，也不列入 `PERSON_CONFIRMABLE`**。不論研究者、指定審查者或模擬，`accept` 都清不掉。能清掉的只有三種情況：<br>• 修訂後主張已移除；<br>• 研究者授權把該片段改標為設計推論（見 C4）；<br>• 加入經授權的新證據。 |
| C4 | 「Researcher decisions may clarify classification criteria, authorize explicitly labeled design inferences, or introduce authorized evidence, but must not substitute for empirical evidence.」 | v2 把研究者對 UR 內容的決定限定為三種 payload，其他寫法引擎拒收，見 10.1 |
| C5 | 「Require resolution of all applicable original Category 4 blocking reasons before granting a redesign exit.」 | 第 2.1 節的 `addressed_reasons` 從「原因的子集合」改為**必須涵蓋 X 全部適用的第 4 類原因**。引擎另外對所有後繼假設重新執行 `categorize`，X 原本的任何一個第 4 類原因都不得仍然成立（E5 加強）。只解決部分原因時，出口不成立 |
| C6 | 「Clarify assumption lineage requirements for both in-place revisions and replacement assumptions.」 | 見 10.2 |

### 10.1 研究者決定的三種類型（C4）

| 類型 | payload | 引擎記錄 | 不得 |
|---|---|---|---|
| 分類判準釐清 | `criterion_clarification` {criterion_id, text, applies_to（一般性描述，不點名證據）} | 核心判定的 basis 記為 `registered_criterion_clarified`，並附決定編號。與研究者登錄的原判準分開記錄 | 把釐清當成證據；引用時當作 Evidence ID |
| 授權的設計推論 | `design_inference_authorization` {subject, segment, rationale} | 該片段標 `design_inference`；UR 的支持類型不得為 `direct` | 把推論改標成 `supported` |
| 授權的新證據 | 走既有的資料匯入與授權流程，產生新的 Evidence ID | 新證據有自己的來源、授權與去識別化紀錄 | 在決定理由中直接寫入使用者原話 |

**A／B1 的對等：** 執行中的判準釐清只有 B1 收得到，因為 A 沒有閘門。所以：
- 在 B1 中途作出的釐清，記為 A／B1 差異；
- 之後的 build，研究者應在建套件前把釐清併入登錄判準（新的案例版本）。

本 run 的 S-1 就屬於這一類：研究者指定它是「a researcher-defined classification criterion, not empirical evidence」。

### 10.2 假設的沿革（C6）

| 情況 | 要求 | 違反時 |
|---|---|---|
| 原 ID 修訂（in-place） | `assumption_id` 不變。引擎在沿革中記錄 {前一版版本、內容雜湊、這次改變的欄位}。檢核者在重新設計評估中確認「仍是同一個假設」，也就是同一個不確定的事實或能力。主題改變時，必須改用取代 | 檢核者判定主題已改變：視為未申報的取代，出口不成立，記 `R3_ASSUMPTION_LINEAGE_INVALID` |
| 取代（replacement） | 每個後繼假設都寫 `supersedes: [被取代的 ID…]`。一對多、多對一都可以，但每條對應都要明寫。被取代的假設：<br>• 每個傷害類別，都要出現在至少一個後繼假設中，或依第 3 節證明對應能力已移除；<br>• 每個 safeguard 依存，都要由後繼假設承接，或明寫已不需要並說明理由 | 傷害類別或依存沒有交代：出口不成立 |
| 消失 | 第 n 版的假設在第 n+1 版既沒有原 ID，也沒有被任何 `supersedes` 指到 | 記 `R3_ASSUMPTION_LINEAGE_MISSING`；若原為第 4 類，照 v1 記 `R3_SELF_RECLASSIFY` |
| ID 重複使用 | 舊 ID 被拿來指一個不同的假設 | 同「原 ID 修訂」的檢核者判定處理 |
| 受 `keep_assumption_unverified` 限制 | 同第 5 節：原 ID 修訂可以走出口；取代則不適用，由研究者以 `amend_constraints` 重新指定 | `R3_CONSTRAINT_VIOLATION` |

沿革紀錄保留在記憶的版本歷史中，匯出的 X05 與活頁簿要能追溯從 X 到後繼假設的整條鏈。

### 10.3 新增的回歸測試（正向與負向）

| 測試 | 修正 | 情境 | 預期 |
|---|---|---|---|
| T-C1-P | C1 | 引文是證據原文的子字串，判讀為 `supports` | 不開議題 |
| T-C1-N1 | C1 | 引文正確，但判讀為 `does_not_support`。例如引「我也想知道」來支持「找到衣物」 | `R3_UR_CLAIM_UNSUPPORTED`，不可豁免 |
| T-C1-N2 | C1 | 引文正確，但缺少判讀 | 檢核清單不完整，QC 或自我檢核答案無效 |
| T-C2-P | C2 | 片段串起來剛好等於 UR 文字，每段都有對應 | 不開議題 |
| T-C2-N | C2 | UR 文字有一段沒有對應，例如加上「並找到自己的衣物」卻沒有片段 | `R3_UR_MAPPING_INCOMPLETE` |
| T-C3-N1 | C3 | 研究者角色 `accept` 並點名 `R3_UR_CLAIM_UNSUPPORTED` | 議題仍開著（不可豁免，也不可人確認） |
| T-C3-N2 | C3 | 模擬角色 `accept` 同一議題 | 同上 |
| T-C3-P | C3 | 修訂後移除該主張 | 議題消失 |
| T-C4-P1 | C4 | `criterion_clarification` 之後，代理判為核心 | basis 為 `registered_criterion_clarified`，附決定編號 |
| T-C4-P2 | C4 | `design_inference_authorization` 之後 | 片段標 `design_inference`，UR 的支持類型不是 `direct`，議題清除 |
| T-C4-N1 | C4 | 研究者 payload 把片段改成 `supported`，但沒有 Evidence ID | 決定被拒 |
| T-C4-N2 | C4 | 釐清文字被代理當作 Evidence ID 引用 | `R3_UR_CLAIM_UNSUPPORTED` |
| T-C5-P | C5 | X 有兩個第 4 類原因；重新設計兩個都處理，後繼假設都不再觸發 | 出口成立 |
| T-C5-N1 | C5 | 只處理其中一個原因 | 出口不成立，`R3_SELF_RECLASSIFY` |
| T-C5-N2 | C5 | 評估宣稱兩個都已處理，但引擎重算後仍有一個原因成立 | 出口不成立 |
| T-C6-P1 | C6 | 原 ID 修訂，檢核者確認仍是同一個假設 | 沿革記錄前一版；可以走出口 |
| T-C6-P2 | C6 | 一個 X 由兩個後繼假設取代，傷害類別都有承接 | 可以走出口 |
| T-C6-N1 | C6 | X 被刪除，也沒有被任何 `supersedes` 指到 | `R3_ASSUMPTION_LINEAGE_MISSING`＋`R3_SELF_RECLASSIFY` |
| T-C6-N2 | C6 | 原 ID 被拿來指不同的假設 | `R3_ASSUMPTION_LINEAGE_INVALID` |
| T-C6-N3 | C6 | 取代時一個 safeguard 依存沒有交代 | 出口不成立 |
| T-REG-v1 | 全部 | v1 的 run | 行為不變 |

### 10.4 實作順序（核准之後）

依研究者指示：
1. 先讓 build12c 完成，或依規則終止。
2. 實作 v2，對應引擎 0.27.0，並寫好第 7 節與 10.3 的全部測試。
3. 代理規則改寫稿（`rules_r3_gov_v2.md`）依 D-17 先送審。
4. 新的案例版本：S-1 的釐清併入 CC04，由研究者重寫文字（S-4）。
5. 建新套件，以 v2 跑 A、B1 各一。

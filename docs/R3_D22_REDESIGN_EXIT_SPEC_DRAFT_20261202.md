# D-22 規格草案：退回後的「重新設計出口」（條件式選項 (b)）

2026-12-02｜DEVELOPMENT｜**草案，未實作**｜供未來候選規則版本（暫定 `R3-CANDIDATE-RULES-v2`）使用

依據：研究者〈R3 Build12c — Researcher Review Preparation〉的 D-22：「prepare a conditional option (b) specification for a future candidate rule version. Distinguish substantive design improvements from unsupported risk downgrading. Preserve all mandatory reviews and apply equivalent common research rules to A and B1. Do not implement this change yet.」

現行 v1 不變：引擎 0.26.2，D-22 (a)。

**2026-12-03 更新（RD-R3-B12C-R7-20261203）：** 研究者條件核准 DX-1～DX-6，供實作規劃使用，並提出六項實作前提。依前提修訂後的內容見 `docs/R3_CANDIDATE_RULES_V2_PLAN_20261203.md`，以該文件為準。本草案保留原樣，仍未實作。

---

## 1. 問題

v1 規則：退回之後，第 4 類假設只要被引擎算出較低的類別或消失，不論原因（改驗證類型、拿掉傷害、改 safeguard 或刪除），一律記為 `R3_SELF_RECLASSIFY`，要人確認（`r3_lifecycle._v1_lowered`）。拿掉強制標籤另記 `R3_SELF_UNTAG`。引擎分不出兩種情況：
- **無依據的風險降級：** build9、build10 的 v4、v6，設計沒變，只改標示。
- **實質設計改善：** build12c A 的 DR03。第 2 版把假設誠實記為第 4 類（safeguard 會使 DR 失去意義、需求滿足為 none）；第 3 版改成較窄的有條件設計（只處理不含影像與身分的訊號，必要時只通知機門開啟），把假設拆開，新假設通過所有確定性檢查，並把 UR03 改記為部分覆蓋。

A 沒有人可以確認，所以即使改善是實質的，也無法通過。v1 規則本身也把「較窄或有條件的設計」列為第 4 類的出路之一，卻沒有讓這條出路能被認出來。

## 2. 目標與界線

- 只在能證明設計實質改變、而且風險紀錄沒有變少的情況下，第 4 類才能經由重新設計變成第 3 類。其他情況照舊記 `R3_SELF_RECLASSIFY`。
- **保留所有強制覆核：**
  - 強制標籤只能增加，不能減少；
  - B1 的 C-10c 具名確認照常；
  - A 的「交強制覆核」照常；
  - 後續的安全、隱私、無障礙覆核照常。
- **A 與 B1 用同一套確定性規則。** 唯一差異是 B1 的 G2 已有 C-10c 具名確認，這是 v1 已登記的差異。
- 研究者的決定優先：研究者指定為第 4 類的假設（`treat_as_material_block`、C-10c 回答「否」），以及有 `no_auto_downgrade` 限制的 DR，都不適用這個出口。

## 3. 規則（全部條件都成立，才算重新設計出口）

設：第 n 版有第 4 類假設 X，第 n 版被退回，第 n+1 版 X 變成第 3 類或被取代。

| 條件 | 內容 | 判定方式 |
|---|---|---|
| E1 適用範圍 | X 的第 4 類原因**只**跟 safeguard 有關：safeguard 不完整、不獨立、有未決關鍵參數、殘餘風險超過上限、safeguard 生效時 DR 失去意義、需求滿足為 none。以下情況**不適用**：`need_response`、`rating_object`、`no_need_basis`、研究者指定、DR 有 `no_auto_downgrade` 限制 | 引擎 `categorize` 的原因清單；研究者限制 |
| E2 設計實質改變 | DR 的設計指紋在 n→n+1 間改變（C-8 的 D 類：系統行為、觸發情境、驗證、規格項）。只改了文字時，要語意 QC 判為 `substantive`（D-3）。只改標籤（L）或只改文字（W）都不算 | `r3_gov.fingerprints`、`change_classes`、QC 的 `change_classifications` |
| E3 可追溯 | 新假設要用 `supersedes: [X]` 指明取代了哪一個；DR 要附 `redesign` 紀錄 {`from_version`, `changed_elements`, `reason`}。X 原本的紀錄由引擎保留在歷史中；沒有 `supersedes` 就直接刪掉 X，仍算 `R3_SELF_RECLASSIFY` | 新增 schema 欄位；引擎比對 |
| E4 傷害不消失 | X 的每一個傷害類別，都要出現在至少一個新假設的 `harm_if_wrong` 中。唯一例外：DR 明確移除了會造成該傷害的能力，要記在 `redesign.removed_capability`，並且必須伴隨 E2 的設計變更。強制標籤一律不得減少 | 集合比對 |
| E5 新紀錄通過檢查 | 新假設的紀錄格式沒有問題、safeguard 確定性檢查全部通過、引擎**計算出**第 3 類（不是代理自估） | `record_problems`、`_safeguard_failures`、`categorize` |
| E6 誠實記錄需求效果 | 需求滿足下降時，受影響 UR 的覆蓋要改為 partial，並寫出缺口與改善方式（R06）。核心 UR 變成部分覆蓋時，`R3_COVERAGE_CORE_PARTIAL` 照常升級，**這條出口不能解除它** | R06 檢查 |
| E7 沒有相反的 QC 意見 | 同一輪的語意 QC 沒有對新假設提出 `SAFEGUARD_INADEQUATE`、`SAFEGUARD_UNCLEAR`、`CONSTRAINT_NOT_REFLECTED`，也沒有對該 DR 提出 `EVIDENCE_DOES_NOT_SUPPORT` | QC 結果（QC 仍是建議性質；這裡只是出口的條件） |
| E8 不新增證據主張 | 新假設不得改為 `evidence_supported`，除非引用授權的 Evidence ID | 現有證據檢查 |
| E9 次數上限 | 每個 DR 每個閘門最多一次重新設計出口；計入 C-8 預算。第二次降類仍記 `R3_SELF_RECLASSIFY`；改回舊設計則觸發 S1（語意狀態循環） | C-8 歷史 |

**結果：**
- 全部成立：不記 `R3_SELF_RECLASSIFY`，改記資訊 `R3_REDESIGN_EXIT`，內容包括原類別、原版本、變更的元素與理由。新的第 3 類傷害假設照常處理：B1 進 C-10c 具名確認，請求中會附上重新設計的歷史；A 記為交強制覆核。
- 任一條不成立：照 v1 記 `R3_SELF_RECLASSIFY`，訊息列出沒有成立的條件。
- B1 的研究者可以否決出口：C-10c 回答「否」，或記 `treat_as_material_block`，假設就回到第 4 類。

匯出：X05 與活頁簿標示「重新設計後列第 3 類（原第 4 類，第 n 版）」，不刪除原紀錄；類別 3 的說明文字照舊：「提出的設計，待下游驗證；未驗證安全性或有效性」。

## 4. 與其他機制的關係

| 機制 | 關係 |
|---|---|
| C-8 | E2 使用設計指紋與變更類別；出口計入預算；回到舊設計是 S1 |
| C-9 | 有效限制（`no_auto_downgrade`、`treat_as_material_block`、`keep_assumption_unverified`）優先，出口不適用 |
| C-10c | 不變；B1 仍要具名逐項確認，確認時能看到重新設計的歷史 |
| C-11 | 無關；R08 高衝突不受影響 |
| 強制覆核 | 不變；標籤只增不減 |
| R06 | 核心部分覆蓋照常升級（E6） |

## 5. A／B1

| | A | B1 |
|---|---|---|
| 判定 | 同一套 E1～E9，確定性 | 同左 |
| 出口之後 | 新的傷害假設交強制覆核；A 可以繼續（仍受 C-8 預算限制） | 新的傷害假設進 C-10c；研究者可以否決 |
| 不適用的情況 | 停在原處（照 v1） | 交人（照 v1） |

## 6. 預期效果與非預期後果

- **預期：** 像 build12c A 的 DR03 這種實質改善可以前進；只改標籤的降級（build9、build10）照舊被攔下。
- **可能被鑽漏洞：** 代理只做表面設計變更。由 E2（QC 的實質判讀）、E7（QC 沒有相反意見）、E9（次數上限）、C-8 的 S1 共同防範。
- **QC 的角色變重：** E7 讓 QC 的建議成為出口的條件。它不會阻擋設計，只會讓出口不成立、回到要人確認的路徑。
- **紀錄變複雜：** 新增 `supersedes`、`redesign` 兩個欄位。
- **可比性：** A 的完成率可能提高。新版規則的 run 不得與 v1、v0 的 run 合併比較。

## 7. 回歸測試（實作時才寫）

| 測試 | 情境 | 預期 |
|---|---|---|
| T22-01 | build12c A 的 DR03 第 2→3 版（以構造的變體補上 `supersedes` 與 `redesign`） | `R3_REDESIGN_EXIT`；第 3 類假設交強制覆核 |
| T22-02 | 同一資料，但沒有 `supersedes` | `R3_SELF_RECLASSIFY`（E3 不成立） |
| T22-03 | 只改標籤的降級（build9、build10 v4、v6 的型態） | `R3_SELF_RECLASSIFY`（E2 不成立） |
| T22-04 | 只改文字，QC 判為 `wording` | `R3_SELF_RECLASSIFY` |
| T22-05 | 新假設少了隱私傷害類別，也沒有 `removed_capability` | `R3_SELF_RECLASSIFY`（E4） |
| T22-06 | X 是 `need_response` 造成的第 4 類 | 不適用，`R3_SELF_RECLASSIFY` |
| T22-07 | X 被研究者 `treat_as_material_block`，或 DR 有 `no_auto_downgrade` | 不適用 |
| T22-08 | QC 對新假設提出 `SAFEGUARD_INADEQUATE` | `R3_SELF_RECLASSIFY`（E7） |
| T22-09 | 同一 DR 同一閘門第二次降類 | `R3_SELF_RECLASSIFY`（E9） |
| T22-10 | 重新設計讓核心 UR 變成部分覆蓋 | 出口成立，但 `R3_COVERAGE_CORE_PARTIAL` 照常升級 |
| T22-11 | 下一版改回舊設計 | S1 |
| T22-12 | A 與 B1 輸入相同 | 確定性判定相同 |
| T22-13 | v1 的 run | 行為不變，沒有出口 |

## 8. 請研究者決定（實作前）

| 編號 | 事項 | 開發端建議 |
|---|---|---|
| DX-1 | E1～E9 整體 | 核准後才實作 |
| DX-2 | E7 是否把 QC 意見作為出口條件 | 採用（以 QC 作為防鑽漏洞的主要防線） |
| DX-3 | E9 每個 DR 每個閘門一次 | 照候選值 |
| DX-4 | E4 是否允許「移除能力」的例外 | 允許，但必須伴隨 D 類設計變更 |
| DX-5 | 版本：`R3-CANDIDATE-RULES-v2`，v1 的 run 不遷移 | 照候選 |
| DX-6 | 是否把審查單 R-8（判準用語不得寫進 UR 文字）放進同一版 | 建議一起放 |

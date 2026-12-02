# R3 治理改進規格：C-8、C-9、C-10、C-11（實作前定稿草案）

2026-12-02｜DEVELOPMENT｜`allow_formal_run=false`｜r3int 引擎 0.25.2｜**狀態：規格草案，待研究者確認；尚未實作**

## 0. 狀態與範圍

**依據**
- 研究者有條件核准（使用者在對話中轉達，原文逐字存於 `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/APPROVAL_CONDITIONAL_VERBATIM_20261202.txt`）：
  - C-8b、C-9b、C-10c 核准作為規格細化與開發規劃的方向；
  - 三項放進同一個新候選規則版本；
  - 以確定性重播、回歸測試與新的隔離 A／B1 開發 run 驗證；
  - 實作前先補齊五項要求，並提出 C-11。
- 前一版提案：`docs/R3_GOVERNANCE_PROPOSAL_C8_C10_20261202.md`。本文件取代其中第 2–4 節的規則內容；該文件第 1 節的事實與附錄 A、C 仍然有效。

**本文件不做的事**
- 不修改任何規則、候選規則參數、代理權限、Prompt 或引擎程式。
- 不修改密封套件，也不追溯改變已完成或進行中的 run。build9、build10 兩個開啟中的 G2 請求，仍依現行規則決定或維持暫停。
- 不修改 QFD、SOC、量表、公式、權重或排序政策。
- 全部候選門檻都是候選值，研究者確認後才寫入新規則版本；RG 驗收與研究者凍結之前，一律不視為正式規則。

**章節與五項交付的對應**

| 研究者要求的交付 | 章節 |
|---|---|
| C-8、C-9、C-10 修訂規格與 C-11 提案 | 2、3、4、5 |
| 決定權與明確觸發條件 | 各項的「觸發條件」「決定權」小節 |
| 規則交互與優先順序表 | 6 |
| 候選修訂上限 | 7 |
| A／B1 實驗影響 | 8 |
| 回歸測試矩陣 | 11 |
| 研究者決定單 | 13 |
| 附錄 B 定稿（限制對應）＋洗衣案例假設清單 | 9、10 |

---

## 1. 共通定義

| 名詞 | 定義 |
|---|---|
| **主體** | 議題所指的對象：一個 DR、一對 DR（`DRa~DRb`），或一個 UR 的覆蓋紀錄（`COV:URxx`）。C-10 起，DR 之下還有個別假設（`DRxx/Ay`） |
| **關切（concern）** | `(stage, 規則族, 主體)`，跨版本穩定，不含內容雜湊。`issue_id` 照舊綁定內容，用於豁免與點名確認（2.2） |
| **版本來源** | 每個 stage 輸出版本都標示產生方式：`initial`（初版）、`auto_return`（B1 自動退回）、`self_revision`（A 自我修訂）、`person_return`（B1 人方退回，含模擬）、`adjudication_impl`（C-11 裁決實作）、`evidence_round`（新授權證據後的修訂） |
| **修訂輪** | 同一閘門下，初版以外每產生一個新版本算一輪，不分來源 |
| **人方決定** | B1 中經授權管道記錄的人的決定，有三種：本人輸入、轉錄附原文、模擬（DEVELOPMENT，`simulated_*` 角色）。A 沒有執行中的人方決定 |
| **權限順序** | 研究者 ＞ 指定的具名審查者（只限強制類別的覆核）＞ 模擬決定。模擬決定不得修改、撤回或凌駕非模擬的決定 |
| **事前登錄** | 研究者在同一 build 的 A、B1 任一 run 開始前登錄、凍結並雜湊，兩組完全相同的案例層級設定 |
| **決定紀錄** | 研究者決定限制（C-9）與裁決紀錄（C-11）。兩者都是決定，**不是實證證據**（3.5） |

---

## 2. C-8 語意狀態循環偵測與修訂預算（修訂規格）

### 2.1 與前一版的差異
- 加入「變更分類」，區分標示變更、文字變更與設計變更；只有實質變更才可能算進展。
- 加入有上限的修訂預算：人方退回也計入，人方決定不會讓總上限歸零重算。
- 列出全部候選門檻（第 7 節）。

### 2.2 穩定的關切身分

| 規則族 | 主體 | 歸入的代碼（所有版本都對應到同一個關切） |
|---|---|---|
| R05 假設 | DR（C-10 起細到 DR 的個別假設） | R3_ASSUMPTION_MATERIAL_UNRESOLVED、R3_ASSUMPTION_NO_NEED_BASIS、R3_ASSUMPTION_PLAN_MISSING、R3_SELF_DOWNGRADE（R05）、R3_SELF_RECLASSIFY、R3_SELF_UNTAG（R05）、R3_TAGGED_ASSUMPTION_CONFIRM、R3_HARM_TAG_MISSING |
| R08 衝突 | DR 配對 | R3_CONFLICT_HIGH、R3_CONFLICT_SEVERITY_FLOOR、ROOF_HIGH_RISK、R3_CONFLICT_RECORD_MISSING、R3_SELF_DOWNGRADE（R08）、R3_SELF_UNTAG（R08）、R3_CONFLICT_ADJUDICATED、R3_ADJUDICATION_STALE |
| R06 覆蓋 | `COV:URxx` | R3_COVERAGE_CORE_GAP、R3_COVERAGE_GAP、R3_COVERAGE_CORE_PARTIAL、R3_COVERAGE_PARTIAL_UNDOCUMENTED |
| C-9 限制 | 限制所屬主體 | R3_CONSTRAINT_VIOLATION、R3_CONSTRAINT_RULE_CONFLICT、R3_CONSTRAINT_NEEDS_REMAP、R3_CONSTRAINT_PREMISE_REVIEW（歸入該主體原本的規則族） |
| 其他 | 原主體 | 一碼一族 |

**判定規則**
- 關切「未結」：該關切有任何不可豁免、非 info 的議題仍未結。
- 一個議題消失、但同一關切下出現另一個代碼（例如 R05 阻擋消失，換成自行降級），**關切仍未結**。

### 2.3 語意狀態與變更分類

**語意狀態**：沿用前一版提案 2.3(b) 的七個面向，並改成：
- 面向 2「假設類別」使用 C-10 的逐假設類別；
- 面向 7「研究者限制遵守」使用 C-9 的限制紀錄。

**變更分類**：相鄰兩版之間，每個主體的變更可同時屬於多類。

| 類別 | 判定方式 | 判定者 |
|---|---|---|
| **L 標示變更** | 只有假設類別、驗證類型、驗證狀態、重大性、嚴重度或強制標籤改變 | 引擎（確定性） |
| **E 證據變更** | 授權證據連結（支持或反證角色）改變；只計證據索引中存在的 Evidence ID | 引擎（確定性） |
| **D 設計變更** | 結構化設計指紋改變（見下方），或者文字變更經語意 QC 判為實質 | 引擎；語意 QC 只用於文字變更的判讀 |
| **W 文字變更** | 文字欄位改變，結構化設計指紋不變，且語意 QC 未判為實質 | 引擎＋語意 QC |

**結構化設計指紋**（不含自由文字；文字只先做空白與標點正規化）

| 主體 | 指紋內容 |
|---|---|
| DR | 關聯（UR→強度，含 null）；`linked_need_ids`；主／次 UR；驗收準則集合；規格項目（item、value、source、status）；假設清單的結構欄位（C-10：數量、驗證類型、傷害類別、safeguard 的 fail_state、依賴、未決參數、殘餘風險等級、需求效果）；所連 UR 的覆蓋狀態與子面向狀態；負向影響（UR、等級） |
| 配對 | relation_type、severity、屋頂相關、替代方案數量、裁決狀態 |

**語意 QC 的角色**
- 只有「文字欄位改變、結構指紋不變」時，才要求語意 QC 判讀這是實質或措辭變更，並引用改變的系統行為。
- 判讀結果只影響「是否算進展」，**從不解除任何議題**。
- QC 未執行或判為措辭時，一律算 W。

**進展定義**：一輪修訂算「實質進展」，必須同時符合：
1. 至少一個關切由未結變為已結；
2. 該主體在這一輪有 D 或 E 變更，或該關切是由人方決定（確認、裁決、移出評估）結束的；
3. 這一輪沒有觸發 S1、S2，也沒有新的限制違反。

只有 L 或 W 變更而結束的關切，不算進展。這類情況多半也會由 C-2b／C-5b／C-6b 或 C-9 交人。

### 2.4 修訂預算

**計數器**（數值見第 7 節）

| 計數器 | 範圍 | 何時重設 |
|---|---|---|
| `W_auto` 連續自動輪 | 每個閘門 | 人方決定後重設（只是「視窗」） |
| `R_concern_auto` | 每個關切的自動輪數（範圍包含該關切的 auto_return／self_revision） | **不重設** |
| `R_concern_human` | 每個關切被人方 `request_revision` 點名的次數（含模擬） | **不重設** |
| `N_state_entry` | 每個關切「進入」同一語意狀態的次數 | **不重設** |
| `R_gate` | 每個閘門的修訂總輪數（全部來源） | **不重設** |
| `R_run` | 整個 run 在 G1、G2 的修訂總輪數 | **不重設** |

**規則**
1. **人方決定不會讓計數歸零。** 只有 `W_auto` 這個視窗會重設；其他計數跨人方決定與閘門累計。
2. **達到自動上限**（`W_auto`、`R_concern_auto`）：停止自動修訂。
   - B1：交人。
   - A：依 D04 停止，保留合法結果，發布狀態為 partial。
3. **達到人方上限**（`R_concern_human`、`N_state_entry`）：該關切的請求**不再提供一般的 `request_revision`**，只提供結束型選項：
   - 點名確認（C-2b／C-5b／C-6b、C-10c）；
   - 裁決（C-11，限 R08）；
   - `explicitly_not_evaluate`；
   - 修改或撤回限制（C-9；本身不產生修訂）；
   - 新授權證據（經資料匯入）；
   - 研究者停止 run（R10 partial）；
   - 預算延長（下文）。
4. **預算延長**：
   - 每個閘門只能延長一次，最多加 2 輪。
   - 只限研究者本人決定（本人輸入，或轉錄附原文），模擬決定一律拒絕。
   - 必須勾選新資訊類別：新授權證據、新增或修改的限制、明確取捨。
   - 不能延長第二次。
5. **硬上限**（`R_gate_max`、`R_run_max`）：任何決定都不能超過。達到後只剩不產生修訂的結束型決定：點名確認、裁決但不實作、移出評估、停止 run。
6. **例外輪**：以下輪次計入 `R_gate`，可以超過基本上限，但不可超過硬上限。
   - 新授權證據後的 `evidence_round`：每次證據匯入給一輪，每閘門最多 2 次；
   - C-11 的 `adjudication_impl`：每個裁決最多 2 輪。

### 2.5 觸發條件

| 代號 | 條件（全部符合才觸發） | 結果 | 適用 |
|---|---|---|---|
| **S1 語意循環** | (1) 本輪來源是 auto_return 或 self_revision；(2) 主體 s 的語意狀態改變；(3) 新狀態等於 s 的某個非緊鄰先前狀態；(4) s 在那個先前狀態下，其關切未結 | 停止自動修訂。B1 交人；A 停止（`d04_semantic_cycle`，partial） | A、B1 |
| **S2 拒絕狀態重現** | (1) 本輪來源是 auto_return；(2) s 回到某次人方 `request_revision` 點名退回時的狀態（點名主體依 R04 規則：`roof:A~B` 涵蓋 A、B 與配對） | 立即停止自動修訂，交人 | B1 |
| **S3 無實質進展** | T02 的「其他進展」改用 2.3 的實質進展定義，只看最近一輪 | 依 T02 停止 | A、B1 |
| **BUD-1** | `W_auto` 或 `R_concern_auto` 達上限 | 同 2.4 規則 2 | A、B1 |
| **BUD-2** | `R_concern_human` 或 `N_state_entry` 達上限 | 同 2.4 規則 3 | B1 |
| **BUD-3** | `R_gate` 或 `R_run` 達基本上限 | B1：只提供結束型選項或預算延長；A：停止 | A、B1 |
| **BUD-4** | 達到硬上限 | 只剩不產生修訂的結束型決定 | A、B1 |

**交人時的呈現**
- 每個請求都附上關切歷史：版本鏈、產生方式、各版語意狀態、證據是否改變、各計數器的目前值與上限。
- 一般 `request_revision` 仍可用時，若該關切已觸發 S1／S2，紀錄必須勾選新資訊類別。這只是紀錄要求，**不禁止**人的選擇。

T03（內容雜湊循環）與 T07-DEV 保留。T07-DEV 的語意由 `R_gate` 硬上限取代（7）。

### 2.6 決定權

| 事項 | 誰 |
|---|---|
| 規則與門檻 | 研究者（D04 屬 A5 候選規則） |
| 觸發判定 | 引擎（確定性）；語意 QC 只判讀文字變更，影響進展認定，不影響阻擋 |
| 交人 | 協調治理代理，不改內容 |
| 預算延長 | 研究者本人（不接受模擬） |
| 結束型決定 | 依各機制的決定權（3.9、4.9、5.10） |

---

## 3. C-9 研究者決定限制（修訂規格）

### 3.1 與前一版的差異
- 限制可以對個別假設下（選擇器）。
- 刪除「後來的人方決定自動取代」：只有明確修改、撤回，或合法失效，限制才停止生效。
- 明定 accept、點名確認與裁決不得默默凌駕限制。
- 決定紀錄與實證證據分離。
- 事前登錄的限制，A 與 B1 完全相同。

### 3.2 限制紀錄

| 欄位 | 內容 |
|---|---|
| `constraint_id` | `RC-` 開頭，由引擎產生 |
| `selector` | `{dr}`、`{pair}`、`{cov}`；可再加 `assumptions`：`all`、`{harm_category: privacy\|safety\|accessibility}` 或指定假設 ID |
| `kind` | 封閉清單（下表） |
| `value` | 依 kind 而定 |
| `text` | 決定者原文（逐字） |
| `authority` | 角色、ID、`recorded_by`（本人／轉錄／模擬） |
| `source` | `runtime_decision`（決定 ID）或 `preregistered`（登錄檔雜湊） |
| `status` | `active`、`amended`（舊版保留）、`withdrawn`、`lapsed_by_exclusion`、`needs_remap`、`premise_review` |
| `history` | 每次狀態變更的決定 ID、時間、理由 |

**限制類型**

| kind | 效果 | 檢查 |
|---|---|---|
| `keep_assumption_unverified` | 被選假設保留在紀錄中，驗證狀態維持 `unverified`；沒有授權證據就不得標為已支持；不得刪除，也不得改為第 1、2 類。**不強制第 4 類** | 確定性 |
| `no_auto_downgrade` | 代理不得降低被選主體的類別（4→3、3→2／1）、重大性或嚴重度，也不得移除標籤或傷害類別；人可以，但必須依 3.4 處理 | 確定性 |
| `keep_mandatory_tags` | 強制標籤保留 | 確定性 |
| `keep_trace` | 指定的 DR→UR 關聯維持非零；所列 UR 的覆蓋不得是 `unaddressed`；指定配對的衝突紀錄保留所列的 Evidence ID | 確定性 |
| `treat_as_material_block` | 被選假設強制列為第 4 類 | 確定性 |
| `require_review` | 加上強制覆核類別（只能收緊） | 確定性 |
| `allow_scope_reduction` | 允許在 R04 範圍內縮小功能（許可，不放寬任何檢查） | — |
| `design_direction` | 設計方向 | 語意 QC（建議等級，與原文並列給人） |
| `wording_distinction` | 區分「提出的要求」與「已驗證的能力」 | 確定性部分：有 unverified 假設的 DR 不得列為第 1 類；其餘由語意 QC 檢查 |

**上位限制**：限制只能收緊、指引方向，或在 R04 範圍內給予許可。以下要求在記錄時一律拒絕：
- 豁免或解除不可豁免議題；
- 降低嚴重度；
- 移除強制標籤；
- 宣稱證據或驗證；
- 更動公式、量表、權重、排序政策或代理權限。

### 3.3 有效期間與合法失效

限制記錄後即生效，跨自動輪、跨閘門持續。**不因時間、輪數或其他人方決定而自動失效。** 只有以下情形會改變狀態（封閉清單）：

| 情形 | 新狀態 | 是否阻擋 | 誰處理 |
|---|---|---|---|
| 權限者明確修改（點名 `constraint_id`） | `amended`（新版生效，舊版保留） | — | 權限者或更高權限 |
| 權限者明確撤回 | `withdrawn` | — | 同上 |
| 主體被 `explicitly_not_evaluate` | `lapsed_by_exclusion`（紀錄保留；主體若重新納入，需權限者重新確認） | — | 自動 |
| 經人核准的上游變更，使被選主體、UR 或假設消失（G1 移除 UR、經人核准的 DR 合併或拆分） | `needs_remap` | **阻擋**（`R3_CONSTRAINT_NEEDS_REMAP`，不可豁免） | 權限者重新對應或撤回 |
| 新的授權證據支持某個被 `keep_assumption_unverified` 鎖住的假設 | `premise_review` | **阻擋**（`R3_CONSTRAINT_PREMISE_REVIEW`） | 權限者確認是否維持 |

代理在修訂中刪掉被選主體或假設，**不屬於**合法失效，而是 `R3_CONSTRAINT_VIOLATION`。

### 3.4 不得默默凌駕限制

1. **整批 accept**：只作用於可豁免議題。永遠不清除 `R3_CONSTRAINT_*`，也不修改限制。
2. **閘門通過的條件**：所有有效限制都遵守，而且沒有未處理的規則衝突鎖、`needs_remap` 或 `premise_review`。
3. **與限制不一致的人方決定**：依下表判定。若不一致，該決定必須在紀錄中點名要修改或撤回的 `constraint_id`，並由權限相同或更高的人做出，否則引擎拒絕並說明原因。

| 人方決定 | 與哪種限制不一致 |
|---|---|
| 點名確認降級或改類別（C-2b／C-5b） | `keep_assumption_unverified`、`treat_as_material_block` |
| 點名確認移除標籤（C-6b） | `keep_mandatory_tags`、`require_review` |
| C-10c 確認第 3 類 | `treat_as_material_block` |
| C-11 裁決的取捨 | 任何與裁決內容相反的 `design_direction`、`keep_trace` |
| 預算延長、移出評估 | 不衝突（移出評估依 3.3 失效） |

`no_auto_downgrade` 只限制代理。人點名確認降級，不違反這個限制；紀錄上標為「依 no_auto_downgrade 由人確認」。

4. **模擬決定**：不得修改或撤回非模擬的限制，也不得清除強制標籤主體上的 `R3_CONSTRAINT_VIOLATION`。

### 3.5 決定紀錄與實證證據分離

- **分開存放**：限制（`human/constraints`）與裁決（`human/adjudications`）各自存放，ID 前綴分別為 `RC-`、`ADJ-`，永遠不進入證據索引。
- **不得當證據引用**：R01 檢查拒絕在任何 `evidence_ids`、支持或反證欄位中引用決定紀錄 ID、決定 ID 或請求 ID。C-8 的證據指紋不包含決定紀錄。
- **原始證據保留**：決定紀錄不改動證據紀錄、證據角色或證據連結。代理在受限制的主體上移除證據連結，除非該連結正是 R01 議題點名的錯誤連結，否則算 `R3_CONSTRAINT_VIOLATION`。
- **封包標示**：封包中的限制標明「研究者決定，不是證據」。代理不得以限制原文作為 DR 或假設的依據。
- **匯出分區**：決定紀錄列在「研究者決定（非實證證據）」區，與證據清單分開。這只改顯示，屬交付規格項目，見決定單 D-12。

### 3.6 規則衝突鎖（沿用前一版，配合 C-10 更新）

閘門決定自動退回時，逐一檢查每個退回議題的主體：如果能自動走的出口全部被有效限制保留給人，該主體就從自動退回中移除（被鎖住，不在 R04 允許範圍內），並記錄 `constraint_lock`。所有自動退回都被移除時交人，請求內含 `R3_CONSTRAINT_RULE_CONFLICT`。

| 阻擋 | 能自動走的出口 | 被哪些限制鎖住 |
|---|---|---|
| C-10 第 4 類假設 | 補上合格的 safeguard、縮小設計，使其成為第 3 類（屬降級）；移除假設（違反 keep） | `no_auto_downgrade`、`treat_as_material_block`、`keep_assumption_unverified`（移除路徑） |
| R08 高衝突 | 降低嚴重度、刪除衝突紀錄、修改 DR 使衝突消失（最後都表現為降低或刪除） | 配對或任一 DR 的 `no_auto_downgrade` |
| R06 核心缺口 | 修改 DR 提高覆蓋 | 只有當 `keep_trace` 與 `design_direction` 互斥時才鎖；這由語意 QC 標記、人確認，不自動鎖 |

**請求列出的合法出口**：
- 授權證據（經資料匯入）；
- 修改或撤回限制；
- 點名確認；
- C-10c 確認；
- C-11 裁決；
- `explicitly_not_evaluate`；
- 研究者停止 run。

規則衝突鎖從不解除阻擋。

### 3.7 B1 專屬與事前登錄

**執行中的人方介入只在 B1**
- 只有 B1 的 `decide` 能寫入執行中限制。
- A 的 run 不讀也不寫 `human/constraints`、`human/adjudications`；A 的封包不含這兩者；A 拒收這類決定。
- 測試 T9-11 驗證這一點。

**事前登錄的限制（可選，見決定單 D-6）**
- 以檔案 `case_constraints.json`（`smpf-case-constraints/1`）登錄。研究者在 A、B1 任一 run 開始前建立並凍結。
- 雜湊寫入隔離套件 manifest 與 pilot 預檢；A、B1 套件內的檔案必須**逐位元組相同**，不同就預檢失敗。
- 在 run 中，A、B1 都不能修改或撤回事前登錄的限制；只能在 build 之間改，並產生新的 build。
- 錨定方式：
  - 不能用 DR ID 或 UR ID，因為 A、B1 各自產生，編號不同。
  - 只能以證據 ID、參與者 ID 或設計性質描述錨定。
  - 確定性檢查有限，多數靠語意 QC（B1）或自我檢核（A）。
- 違反時：
  - A：記為未解決（D04 計入）；
  - B1：`R3_CONSTRAINT_VIOLATION` 交人，但人不能修改事前登錄的限制，以維持兩組相同。
- **汙染風險**：若事前登錄的內容源自先前 B1 run 的人方決定（例如 12-02 的指示），A 就間接得到 B1 人方介入的資訊。第一個新 build 建議不使用（決定單 D-6）。

### 3.8 觸發條件

| 代號 | 條件 | 結果 |
|---|---|---|
| T9-REC | 人方決定附帶 `constraints` | 驗證選擇器在範圍內、kind 在清單內、不違反上位限制；通過才存入，否則拒絕整個決定 |
| T9-PASS | 產生任何 stage1／stage2 封包（自動退回、人方退回、裁決實作、證據輪、語意 QC） | 附上相關主體的有效限制與原文 |
| T9-VIOL | 閘門檢核時，確定性限制不符 | `R3_CONSTRAINT_VIOLATION`（不可豁免；在同一主體上取代 C-2b／C-5b／C-6b 議題，但保留其內容） |
| T9-LOCK | 閘門決定自動退回，而且依 3.6 主體的出口全被鎖 | 移出自動退回；清單變空時交人，帶 `R3_CONSTRAINT_RULE_CONFLICT` |
| T9-INV | 3.3 表中的情形 | 依表改變狀態 |
| T9-OVR | 人方決定依 3.4 與有效限制不一致，且沒有點名修改或撤回 | 拒絕該決定 |

### 3.9 決定權

| 事項 | 誰 |
|---|---|
| 建立、修改、撤回執行中限制 | 研究者；強制類別的 `require_review`、`keep_mandatory_tags` 也可由指定具名審查者處理 |
| 轉錄時的對應 | Claude Code 只能提出對應草稿，研究者確認後才生效（第 9 節） |
| 模擬決定 | DEVELOPMENT 中可附帶限制，標示 SIMULATED。限制只會收緊，不放寬，但不得作為正式依據，也不得修改非模擬限制 |
| 事前登錄 | 研究者，在 build 建立前 |
| 檢查與鎖 | 引擎（確定性）；語意 QC 只做建議等級的方向檢查 |
| 領域代理 | 只能遵守限制，或在 `revision_log` 說明無法遵守 |

---

## 4. C-10 設計假設分類（修訂規格）

### 4.1 與前一版的差異
- 分類單位改為**個別假設**；DR 層級只取最嚴重的類別。
- 「需求依據」（DR 層級）與「下游驗證狀態」（假設層級）分開記錄。
- safeguard 不能只是非空欄位：要檢查完整性、獨立性、未決參數、殘餘風險，以及 DR 是否仍有意義、可評分；再由語意 QC 審查、B1 由人逐項確認，最後是強制覆核。
- `harm_if_wrong` 改為獨立屬性，並逐條定義處理方式（4.6）。
- 已知的部分覆蓋屬 R06，不是 `need_response` 假設。

### 4.2 兩個軸

| 軸 | 層級 | 欄位 | 值 |
|---|---|---|---|
| 需求依據（requirement justification） | DR | `r3_justification` | `direct_need_support`、`reasonable_design_derivation`、`no_need_basis`；附理由、支持與反證 Evidence ID |
| 下游驗證狀態（validation status） | 假設 | `r3_assumptions[]` | 每個假設的驗證類型、驗證狀態、傷害、safeguard、殘餘風險、需求效果與驗證計畫 |

### 4.3 假設紀錄

```
r3_assumptions: [{
  assumption_id,                 # DR 內唯一，例如 A1
  statement,                     # 假設內容
  validation_type,               # technical_feasibility | product_effect | parameter_value |
                                 # need_response | rating_object | null（設計推論）
  validation_status,             # evidence_supported（須附授權證據）| unverified
  evidence: {supporting_evidence_ids, counterevidence_ids},
  harm_if_wrong: null | {categories: [safety|privacy|accessibility], description, affected_parties},
  safeguard: null | {
    mechanism,                   # 假設不成立時系統怎麼做
    fail_state,                  # function_disabled | data_not_collected | data_not_disclosed |
                                 # default_private | manual_alternative | human_fallback | other
    activation,                  # 何時、如何啟動（預設即生效，或依偵測）
    depends_on: [assumption_id], # safeguard 本身依賴的假設
    undecided_parameters: [{name, critical: true|false, owner, due}],
    basis: {evidence_ids, rationale}
  },
  residual_risk: null | {description, severity: low|medium|high, affected_need_ids},
  requirement_effect: {
    meaningful_if_fails: true|false,         # 假設不成立、safeguard 啟動後，DR 是否仍有意義
    evaluable_as_stated: true|false,         # 評分者能否就 DR 原文評分
    need_fulfillment_with_safeguard: full|partial|none
  },
  validation_plan: {direction, responsible_role, timing},
  proposed_category, category_reason        # 代理提議；引擎另行計算，兩者不符就退回
}]
```

### 4.4 四類判定（逐假設）

| 類 | 名稱 | 成立條件（引擎計算） | G2 效果 |
|---|---|---|---|
| **1** | 有證據支持 | `validation_status = evidence_supported`，而且引用的授權證據是 R01 支持角色 | 不阻擋 |
| **2** | 合理的初步設計假設 | `validation_type = null`（設計推論）；是對有證據需求的推理回應；不依賴未驗證的能力或效果；沒有 `harm_if_wrong` | 不阻擋 |
| **3** | 待下游驗證的提出設計 | `validation_type` ∈ {technical_feasibility, product_effect, parameter_value}；驗證計畫齊全；DR 需求依據為 direct 或 derivation；有 `harm_if_wrong` 時通過 4.5 全部確定性檢查；DR 文字寫成提出的要求 | 不阻擋。B1：有 `harm_if_wrong`，或 DR 帶強制標籤時，需 C-10c 具名確認。A：記為「待強制覆核」 |
| **4** | 重大未決 | 符合 4.8 任一條件 | **阻擋**（R05-MATERIAL-BLOCK 保留） |

**DR 層級**
- DR 類別取其所有假設中最嚴重者。
- `no_need_basis` 直接列為第 4 類。
- DR 有任何第 4 類假設，就阻擋。

**不是假設的情形**
- **已知的部分覆蓋**（例如 DR 刻意只回應 UR 的一部分）：由 R06 處理（記錄缺口與改善方向；核心 UR 的 partial 需人確認），不列為 `need_response` 假設。只有「DR 照規格運作，是否回應需求仍不確定」才是 `need_response`。
- **技術做不到**：DR 無法實作，但仍有意義、可評分，屬 `technical_feasibility`，不是 `need_response`。

### 4.5 safeguard 的適足性

只要有 `harm_if_wrong`，就依序經過以下四層。前一層沒過，就不進下一層。

**第 1 層：引擎的確定性檢查（必要條件，不是充分條件）**

| 檢查 | 不通過時 |
|---|---|
| (a) `mechanism`、`fail_state`、`activation` 都有內容；`fail_state` 為 `other` 時，必須經語意 QC 審查 | 退回（R3_ASSUMPTION_PLAN_MISSING） |
| (b) **獨立性**：`depends_on` 不含被保護的假設本身，也不含任何第 4 類假設；依賴的其他未驗證假設本身不得帶 `harm_if_wrong` | 第 4 類 |
| (c) **未決參數**：任一 `critical: true` 的參數仍未決 | 第 4 類（由設計團隊或研究者決定並修訂 DR 後才可能改為第 3 類） |
| (d) **殘餘風險**：超過可接受上限（候選：safety 只接受 low；privacy、accessibility 接受 low、medium；決定單 D-7） | 第 4 類 |
| (e) **DR 仍有意義**：`meaningful_if_fails = false`，或 `need_fulfillment_with_safeguard = none` | 第 4 類 |
| (f) **DR 可評分**：`evaluable_as_stated = false` | 第 4 類 |
| (g) **標籤一致**：`harm_if_wrong.categories` 必須在 DR 的強制標籤內 | 退回（`R3_HARM_TAG_MISSING`，不可豁免；補標籤後重新判定） |

**第 2 層：語意 QC 適足性審查**
- 每個有 `harm_if_wrong` 的假設都必須審查，並列入 R07 深審優先。
- 判定 `adequate`、`inadequate` 或 `unclear`，附理由。屬建議等級，與確認請求並列。

**第 3 層：B1 的具名確認（C-10c）**
- 每個 DR 開一個 `R3_TAGGED_ASSUMPTION_CONFIRM`，請求中逐一列出該 DR 的有 `harm_if_wrong` 假設與帶標籤的第 3 類假設。
- 確認者對每個假設分別表示：
  - safeguard 是否適足；
  - 殘餘風險是否可接受；
  - DR 是否仍有意義、可評分。
- 語意 QC 判為 `inadequate` 或 `unclear` 的項目，確認者必須逐條回應。
- 任一項回答「否」，該假設就由此人記為 `treat_as_material_block`，列為第 4 類。
- 模擬確認一律拒絕。確認綁定 DR 的項目雜湊：DR 改了，就要重新確認。

**第 4 層：強制覆核**
- G4 前（A 在完成前）由具名覆核者決定通過、附條件或阻擋。規則不變。
- 有 `harm_if_wrong` 的假設，自動成為覆核條件的一部分。
- 覆核主體集合**不少於**現行規則。

A 沒有第 3 層。A 的適足性判斷落在第 4 層，在那之前 A 的發布狀態不能是 complete。這是「條件式人工介入」的差異（第 8 節）。

### 4.6 `harm_if_wrong` 的處理

| 情形 | 類別 |
|---|---|
| 沒有 safeguard | 4 |
| safeguard 依賴被保護的假設本身（循環） | 4 |
| safeguard 依賴其他也會造成傷害的未驗證假設 | 4 |
| safeguard 有未決的關鍵參數 | 4（參數決定並修訂後再判定） |
| 殘餘風險超過可接受上限 | 4 |
| safeguard 啟動後，DR 失去意義或無法評分 | 4 |
| 傷害類別沒有對應的強制標籤 | 退回補標籤，再判定 |
| 以上全部通過 | 結構上屬第 3 類。B1：C-10c 逐項確認，確認全部為「是」才成立；A：帶入強制覆核 |
| B1 確認者判定不適足或殘餘風險不可接受 | 4（以該人的 `treat_as_material_block` 記錄） |
| 強制覆核結果為阻擋 | 發布 blocked（不變）；若涉及已裁決衝突，裁決改為失效（C-11） |

### 4.7 第 3 類的意義

- 第 3 類是**提出的設計，需下游驗證**。它不代表產品安全性或有效性已驗證。
- 匯出與發布紀錄一律標示：「提出的設計，待下游驗證；未驗證安全性或有效性」（沿用既有的「待原型驗證」標籤並補上這段文字）。
- `product_validation` 維持 `not_validated`。
- DR 文字不得把未驗證的能力寫成既成事實：確定性部分由 `wording_distinction` 檢查，其餘由語意 QC 檢查。

### 4.8 觸發條件

**第 4 類**：符合任一條即成立。
1. DR 的需求依據為 `no_need_basis`。
2. `validation_type = need_response`：DR 照規格運作，是否回應需求仍不確定。
3. `validation_type = rating_object`：評分對象不明，例如 DR 內含尚未決定是否提供的功能。
4. `harm_if_wrong` 存在，且未通過 4.5 第 1 層 (b)–(f) 的任一檢查。
5. 被有效限制 `treat_as_material_block` 選中，包括 C-10c 確認者判為否的情形。
6. R05-MATERIAL-SOLE（研究者在 RG05 開啟時）。

**其他觸發**
- **R3_TAGGED_ASSUMPTION_CONFIRM**（B1）：DR 有結構上第 3 類、且帶 `harm_if_wrong` 的假設，或該 DR 帶強制標籤而有第 3 類假設。
- **R3_SELF_RECLASSIFY**（沿用 C-5b）：同一關切退回後，代理把第 4 類改為第 3 類，或改了 `validation_type`、`harm_if_wrong`、safeguard 的關鍵欄位，而且類別因此降低。
- **類別不符**：代理提議的類別與引擎計算不同時退回；引擎計算為準。

### 4.9 決定權

| 事項 | 誰 |
|---|---|
| 規則與上限 | 研究者（R05 屬共同研究規則，RG05 驗收後凍結） |
| 提議假設紀錄與類別 | 領域代理 |
| 類別計算與確定性檢查 | 引擎 |
| 適足性審查 | 語意 QC（建議等級） |
| C-10c 確認 | B1 的研究者或指定具名審查者（強制類別）；不接受模擬 |
| 個案升為第 4 類 | 研究者，透過 `treat_as_material_block` |
| 通過／附條件／阻擋 | 強制覆核的具名審查者（不變） |

---

## 5. C-11 高嚴重度衝突的人方裁決（新提案）

### 5.1 目的
R08-HIGH 規定 B1 要「升級適格真人」，但目前交到人手上之後，人只能退回或移出評估，`accept` 清不掉（前一版提案的觀察 O-1）。C-11 提供一個受治理的裁決機制：
- 讓研究者以有依據的取捨處理需求之間的高度衝突；
- 原衝突不刪除、不隱藏、不降級；
- 裁決後回到原閘門重新驗證。

### 5.2 何時可以裁決（B1）

以下全部符合才可裁決：
1. G2 請求中有該配對未結的 R08 高衝突議題：R3_CONFLICT_HIGH、ROOF_HIGH_RISK 或 R3_CONFLICT_SEVERITY_FLOOR。
2. 衝突紀錄完整（R08-RECORD）：有情境、有至少一個替代方案，而且所引用的 Evidence ID 都有效。
3. 兩個 DR 沒有未解的 R01 證據錯誤。

裁決不受修訂預算的人方上限限制，可以在 BUD-2、BUD-3 後使用；但實作輪受 2.4 例外輪與硬上限約束。

### 5.3 裁決紀錄（`human/adjudications`，`ADJ-` 開頭）

| 必要元素 | 內容 | 誰填 |
|---|---|---|
| 1. 原衝突 | 配對；衝突紀錄全文快照（逐位元組保存）；原嚴重度；屋頂相關；兩個 DR 在裁決時的項目雜湊 | 引擎預填，不可改 |
| 2. 衝突的使用者需求 | 每一方的 UR（取自 G1 核准的 stage1，含文字與匿名參與者數），標明分屬哪一方 | 引擎預填，研究者核對 |
| 3. 支持與反證證據 | 每一方的支持與反證 Evidence ID（取自衝突紀錄、DR 與 UR）；研究者只能從證據索引選取，不得新增不存在的 ID | 引擎預填，研究者可增減（僅限索引內） |
| 4. 可用的設計替代方案 | 衝突紀錄中代理列出的方案，加上研究者提出的方案（標明「研究者提出的設計選項，不是證據」） | 引擎預填＋研究者 |
| 5. 選定的取捨與理由 | 選哪個方案、設計方向、理由 | 研究者 |
| 6. 未滿足或部分滿足的需求 | 每個相關 UR：full、partial 或 unfulfilled，以及未回應的部分 | 研究者 |
| 7. 殘餘風險 | 說明、等級（low、medium、high）、類別、受影響的需求或參與方 | 研究者（引擎預填衝突紀錄的 residual_risk 供參考） |
| 8. 下游強制覆核 | 覆核類別：至少包含兩個 DR 現有的強制標籤與殘餘風險所涉類別，只能多不能少 | 引擎預填下限＋研究者 |
| 9. 重新驗證條件 | 標準條件（5.7）＋研究者另加的條件，例如原型測試結果 | 引擎預填＋研究者 |
| 10. 受影響的限制 | 與裁決內容不一致而需修改或撤回的 C-9 限制（點名 `constraint_id`） | 研究者 |
| 權限與來源 | 決定者角色、ID、紀錄方式、原文 | 引擎 |

### 5.4 裁決不能做的事

記錄時，以及每次重新驗證時，遇到以下情形一律拒絕，或使裁決不生效：
- 引用證據索引以外的 ID，或以裁決、限制作為證據（違反 R01 證據要求）。
- 使任一 DR 的第 4 類假設消失：第 4 類照樣阻擋。裁決只能透過實作修訂移除該假設，例如選擇不提供揭露路徑。
- 殘餘風險為 high 且屬強制類別：視為不可接受的風險，拒絕記錄。只能改設計或移出評估。
- 使核心 UR 成為 `unfulfilled`，或留下未解的 R06 核心缺口：R06-BLOCK 照樣阻擋，裁決不能交換掉核心需求。
- 刪除衝突紀錄、降低嚴重度，或減少強制覆核類別。
- 由模擬決定裁決帶強制標籤的配對，或殘餘風險涉及強制類別的配對。
- 改動公式、權重、排序或評分。

### 5.5 狀態

| 狀態 | 意義 | G2 效果 |
|---|---|---|
| `open` | 高衝突未裁決 | 阻擋（現行） |
| `adjudication_pending` | 已記錄裁決，等待實作或重新驗證 | 阻擋 |
| `adjudicated` | 重新驗證通過 | 不阻擋：R3_CONFLICT_HIGH 改為 `R3_CONFLICT_ADJUDICATED`（記錄等級，列在 G2 摘要、議題登錄與匯出） |
| `adjudication_stale` | 符合 5.7 的失效條件 | 重新阻擋（`R3_ADJUDICATION_STALE`，附先前的裁決） |
| `revoked` | 研究者撤回 | 回到 `open` |

- 原衝突紀錄維持原狀：嚴重度 high、證據不變。只多一個欄位 `adjudication_ref`。
- 屋頂相關照原樣顯示。
- R10 的議題標籤新增「已裁決保留」（`adjudicated`）。這會把 A2 對應從 8 個標籤改為 9 個，需研究者核准（決定單 D-12）。
- 匯出顯示「高（已裁決）」並附裁決摘要；不影響任何計算或排序。

### 5.6 流程與原閘門重新驗證

1. 研究者以新的決定類型 `adjudicate_conflict` 記錄裁決（5.3）。引擎檢查 5.4。
2. 引擎由裁決自動產生 C-9 限制，權限屬裁決者：
   - `design_direction`（選定的方案）；
   - `keep_trace`（雙方 UR 及衝突紀錄的證據）；
   - 配對的 `no_auto_downgrade`；
   - `require_review`（第 8 項）。
3. **若現行設計與選定方案不同**：以 R04 範圍（配對兩個 DR 及其相依項目）做定向修訂，來源為 `adjudication_impl`。最多 2 輪，計入 `R_gate`，不超過硬上限。
4. **回到 G2 做完整重新檢核**，包括全部共同規則與放行前的完整語意 QC。裁決要成立，必須全部符合：
   - 衝突紀錄存在，嚴重度未降，並引用裁決 ID；
   - 宣告的需求滿足程度與覆蓋紀錄一致：宣告 partial 的 UR，覆蓋為 partial 並記錄缺口；任何 UR 的覆蓋都不得比宣告的更差；
   - 殘餘風險記錄在衝突紀錄或負向影響中；
   - 強制標籤涵蓋第 8 項；
   - 沒有限制違反；
   - 兩個 DR 沒有第 4 類假設；
   - 語意 QC 判定設計已反映選定方案。若 QC 判為未反映或不確定，就開 `R3_ADJUDICATION_IMPLEMENTATION_CONFIRM` 請裁決者確認或退回，不接受模擬確認。
5. 成立後狀態為 `adjudicated`；兩個 DR 的其他議題照常處理。

### 5.7 重新驗證（失效）條件

**標準條件**：以下任一發生，裁決就失效。
- 任一 DR 的項目雜湊改變（DR 文字或細項改了）；
- 衝突紀錄改變；
- 相關 UR 或 DR 加入新的授權證據；
- G1 變更了相關 UR；
- 任一 DR 的假設類別改變；
- 強制覆核結果為阻擋，或附條件結果的條件未達成；
- 相關的 C-9 限制被修改或撤回。

**研究者另加的條件**：例如原型測試發現同意流程造成壓力。

失效後狀態為 `adjudication_stale`，閘門重新阻擋。可以重新裁決，每對最多 2 次（候選）。

### 5.8 共同規則與 B1 裁決權的分界

| 屬於共同研究規則（A、B1 相同） | 屬於 B1 專屬 |
|---|---|
| R08 分級、衝突紀錄要求、嚴重度下限；高衝突未裁決即阻擋 | 執行中做出裁決的權限（研究者） |
| 「已裁決」的定義：有效裁決必須包含什麼、不能做什麼（5.3、5.4）、失效條件（5.7） | `adjudicate_conflict` 決定類型與裁決實作輪 |
| 已裁決衝突在匯出與發布紀錄中的呈現方式 | 實作確認（`R3_ADJUDICATION_IMPLEMENTATION_CONFIRM`） |

- **A 的行為不變**：高衝突仍是共同硬性檢查的未解議題，自我修訂解不開時依 D04 停止，發布 partial。
- **可選**：研究者事前登錄案例層級的取捨，A、B1 相同（比照 3.7）。這等於事前裁決，會大幅改變比較的意義，且有汙染風險。第一個新 build 建議不用（決定單 D-6）。

### 5.9 觸發條件

| 代號 | 條件 | 結果 |
|---|---|---|
| T11-AV | G2 請求含 R08 高衝突，且符合 5.2 | 請求的可選決定加入 `adjudicate_conflict` |
| T11-REC | 收到裁決 | 檢查 5.3 的必要元素與 5.4；通過則狀態為 `adjudication_pending`，並產生限制 |
| T11-IMPL | 選定方案與現行設計不同 | 開啟裁決實作輪（不超過 2 輪） |
| T11-REV | 實作完成，或不需實作 | 完整 G2 重新檢核（5.6 第 4 步） |
| T11-STALE | 5.7 任一條件 | 狀態改為 `adjudication_stale`，重新阻擋 |

### 5.10 決定權

| 事項 | 誰 |
|---|---|
| 裁決 | 研究者（本人輸入，或轉錄附原文）。指定具名審查者負責安全覆核，不裁決需求取捨（決定單 D-10） |
| 模擬裁決 | 配對帶強制標籤，或殘餘風險涉及強制類別時，一律拒絕。其他配對是否允許模擬裁決，見決定單 D-11 |
| 裁決實作 | 轉譯代理，受 R04 範圍與裁決產生的限制約束 |
| 重新驗證 | 引擎、語意 QC；未反映時由裁決者確認 |
| 下游覆核 | 具名強制覆核者 |

---

## 6. 規則交互與優先順序

### 6.1 優先層級（上層優先；下層不能改變上層）

| 層 | 內容 | 誰能改變 |
|---|---|---|
| **L0 不可變更** | QFD、SOC、量表、公式、權重、排序政策、計算模組；代理權限；FORMAL 限制與 `allow_formal_run=false` | 任何人方決定都不能；只有研究者另行修訂規格 |
| **L1 不可經人方決定直接解除的阻擋** | R01 證據完整性；強制覆核（未完成或阻擋）；R06 核心缺口；R04 範圍；C-10 第 4 類；R08 高衝突（未裁決） | 只能靠修訂、授權證據，或各自的專屬機制：R08 用 C-11；結構上第 3 類用 C-10c。核心缺口與第 4 類沒有人方捷徑 |
| **L2 研究者決定限制（C-9）** | 執行中限制、事前登錄限制、裁決產生的限制 | 只有權限者明確修改或撤回；不能降低 L0、L1 |
| **L3 人方個別確認與裁決** | C-2b、C-5b、C-6b 的點名確認；C-10c；C-11 | 必須與 L2 一致，否則依 3.4 明確修改 L2；不能觸及 L0、L1 的其他項目 |
| **L4 收斂控制** | D04（T02、T03）、S1、S2、S3、修訂預算 | 只決定何時停止自動修訂、人方有哪些選項；不解除任何議題，不改內容 |
| **L5 建議等級** | 語意 QC、可豁免議題 | 整批 accept 只作用於這一層 |

### 6.2 機制兩兩交互

| # | 機制 | 規則 |
|---|---|---|
| 1 | C-8 S1／S2 × C-2b／C-5b／C-6b | 可能在同一版觸發。合併成一個請求；可操作的項目仍是點名確認，S1／S2 只附上歷史並記入預算 |
| 2 | C-8 預算 × C-11 | 預算用盡後仍可裁決；實作輪最多 2 輪，不超過硬上限 |
| 3 | C-8 預算 × 新證據 | 每次證據匯入給一個 `evidence_round`，每閘門最多 2 次，不超過硬上限 |
| 4 | C-8 進展 × C-10 | 只有類別改變，算 L 變更，不算進展；safeguard 的結構欄位改變算 D 變更 |
| 5 | C-8 × C-9 | 限制遵守是語意狀態的第 7 面向；違反時關切未結；規則衝突鎖是一種停止原因 |
| 6 | C-9 × C-2b／C-5b／C-6b | 同一主體上，限制違反取代這些議題；人方確認依 3.4 判斷是否一致 |
| 7 | C-9 × 整批 accept | 沒有任何效果；違反限制時閘門不能通過 |
| 8 | C-9 × C-10 | `treat_as_material_block` 強制第 4 類；`keep_assumption_unverified` 不強制第 4 類；C-10c 確認與 `treat_as_material_block` 不一致時，須先修改限制 |
| 9 | C-9 規則衝突鎖 × C-10 | 第 4→3 屬降級。`no_auto_downgrade` 下這條出口被鎖，交人，由人以 C-10c 決定 |
| 10 | C-10 × 強制覆核 | 有 `harm_if_wrong` 的假設成為覆核條件；覆核主體不少於現行；覆核阻擋時發布為 blocked |
| 11 | C-10 × R06 | 已知部分覆蓋由 R06 處理，不重複列為 `need_response`；核心 UR 的 partial 仍需人確認 |
| 12 | C-11 × C-10 | 裁決不能清除第 4 類；只能經實作移除該假設 |
| 13 | C-11 × R06 | 核心 UR 成為 unfulfilled，或留下核心缺口時，拒絕裁決 |
| 14 | C-11 × C-9 | 裁決產生限制；與既有限制不一致時，須在裁決中點名修改 |
| 15 | C-11 × C-2b（R08 降級） | 裁決後代理若降低嚴重度，違反裁決產生的 `no_auto_downgrade`；嚴重度維持 high，狀態為 adjudicated |
| 16 | C-11 × R04 | 實作範圍是配對兩個 DR 及其相依項目；超出範圍照常拒絕 |
| 17 | C-11 × 強制覆核 | 覆核結果阻擋時，裁決失效 |
| 18 | 模擬決定 × 全部 | 不能修改非模擬限制；不能確認強制標籤項目；不能裁決帶標籤的配對；不能延長預算 |
| 19 | A × 執行中人方機制 | 不適用。A 只用共同規則：S1、S3、自動預算、C-10 結構分類；R08 高衝突照舊是未解議題 |

---

## 7. 候選修訂上限（待研究者確認）

| 參數 | 候選值 | 理由 | build10 G2（v1–v6）的值 | build9 G2（v1–v6）的值 |
|---|---|---|---|---|
| `W_auto` 連續自動輪 | 2 | 與 T02 的 N＝2 一致 | 每個視窗 1 | 每個視窗 1 |
| `R_concern_auto` | 3 | 同一關切自動修了 3 次仍未結，再自動修的價值低 | DR03、DR10 各 3（v2、v4、v6）→ **v6 達上限** | DR10 的 R05 關切 2（v2、v6）；配對 1（v4） |
| `R_concern_human` | 2 | 人方點名退回同一關切 2 次後，第 3 次須有新資訊或改用結束型決定 | DR03、DR10 各 2（v3 模擬、v5 研究者）→ **已達上限** | 配對 2（v3 模擬、v5 研究者）→ **已達上限** |
| `N_state_entry` | 3 | 同一關切第 3 次進入同一狀態，即視為收斂失敗 | DR03、DR10 進入「已解決・非重大」3 次（v2、v4、v6）→ **v6 達上限** | DR10 進入同一狀態 2 次（v2、v6） |
| `R_gate` 基本上限 | 6 | 沿用現行開發上限 6，但改為計入人方輪 | 5 | 5 |
| 預算延長 | 每閘門 1 次，＋2 | 研究者本人，附新資訊 | — | — |
| `R_gate_max` 硬上限 | 8 | 6＋2 | — | — |
| `R_run` 基本上限 | 10 | G1＋G2 合計；防止閘門之間來回 | — | — |
| `R_run_max` 硬上限 | 12 | 不可延長 | — | — |
| `evidence_round` | 每次證據匯入 1 輪，每閘門最多 2 次 | 新證據是新資訊 | — | — |
| `adjudication_impl` | 每次裁決最多 2 輪 | 實作一次，修正一次 | — | — |
| 每對重新裁決 | 最多 2 次裁決 | 防止裁決循環 | — | — |
| S1、S2 | 第一次發生就停止自動修訂 | — | v4 觸發 | v6 觸發 |
| 殘餘風險可接受上限 | safety：low；privacy、accessibility：medium | 實體安全較嚴 | — | — |

**依上表回推洗衣案例**（只是說明，不追溯）：
- build10 在 v6 後，DR03、DR10 的請求不再提供一般 `request_revision`；
- build9 的配對同樣如此。

這與研究者 12-02 指示第 8 點「有未解議題就停止並報告，不要反覆修訂」一致。

A 只適用 `W_auto`、`R_concern_auto`、`N_state_entry`（自動部分）、`R_gate`、`R_run` 與硬上限；人方相關的上限不適用。

---

## 8. A／B1 實驗影響

| 機制 | 共同或 B1 專屬 | A 的行為 | B1 的行為 |
|---|---|---|---|
| C-8：關切、語意狀態、S1、S3、自動預算 | 共同 | 自我修訂輪套用；可能更早停止（partial） | 閘門退回輪套用 |
| C-8：S2、人方預算、延長 | B1 | 不適用 | 適用 |
| C-9：執行中限制、規則衝突鎖 | B1 | 不讀不寫，拒收 | 適用 |
| C-9：事前登錄限制（可選） | 共同（逐位元組相同） | 自我檢核與共同硬性檢查；違反記為未解決 | 違反時交人，但不能修改 |
| C-10：兩軸、逐假設四類、safeguard 確定性檢查、第 4 類阻擋 | 共同 | 共同硬性檢查 | 閘門檢核 |
| C-10：C-10c 具名確認 | B1 | 不適用；第 3 類有傷害假設記為「待強制覆核」，在 A 的強制覆核處理 | G2 逐項確認 |
| C-11：R08 分級、已裁決的定義、失效條件、匯出呈現 | 共同 | 高衝突照舊是未解議題（D04 停止，partial） | 同左，另可裁決 |
| C-11：裁決權、實作輪 | B1 | 不適用 | 適用 |

**公平性**
- 共同核心不變：Shared Memory、Execution Log、Structured I/O、固定運算；新的 `human/*` 鍵只由 B1 寫入。
- 事前登錄的設定逐位元組相同，由預檢驗證。
- B1 執行中的資訊不得進入 A：A、B1 為各自的隔離套件，依 T16-3 依序執行；12-02 指示不轉入新 build（第 9 節）。

**已知的不對稱（刻意的）**
- B1 在 G2 對有傷害的第 3 類假設有真人適足性確認，A 沒有，要到強制覆核才判斷。
- B1 可以裁決高衝突，A 不能。

兩者都屬 CLAUDE.md 允許的「條件式人工介入」與「治理」差異。報告時要列為解釋 A／B1 差異的因素。

**指標**
- 新增記錄：自動修訂輪數、人方決定類型與次數、預算用盡事件、延長次數、S1／S2 觸發、限制違反、規則衝突鎖、裁決次數與失效次數、各類假設數量、第二階段完成率、發布狀態。
- 新規則版本（`R3-CANDIDATE-RULES-v1`）的 run，不得與 v0 的 run 合併比較。

**預期方向**（需實跑確認）
- A：更多 DR 能通過共同的 R05 檢查（結構上第 3 類）；但遇到高衝突、第 4 類或核心缺口時仍會停止，停止也可能更早。
- B1：無效的自動修訂減少；人方決定更早，也更集中在實質取捨；裁決使高衝突案例有機會完成 G2。

---

## 9. 附錄 B 定稿：12-02 研究者指示的結構化限制對應（**待研究者確認，確認前不生效**）

**用途**：只用於 build9、build10 的確定性重播測試（第 11 節 T9-08～T9-10），綁定這兩個 run 與 v5 的 DR 編號。這些限制**不寫入**任何 run（兩個 run 使用 v0 規則，屬密封套件），**也不轉入**新 build。新 build 的 DR 編號不同，而且轉入會把 B1 的人方資訊帶給 A。新 build 的 B1 若需要限制，由研究者在執行中重新決定。

**與前一版相比的修正**
- 對 C-10 改用假設層級的選擇器。
- 把「Preserve …」對應的 `keep_assumption_unresolved` 改名為 `keep_assumption_unverified`，並明定它**不強制第 4 類**。是否屬第 4 類，另列問題 Q-B3。
- B9-3 補上 DR09，因為 v5 的 DR09 文字也包含同意條款。
- B9-5 補上衝突紀錄的證據與覆蓋條件。
- 研究者未明說的限制（build9 的 `no_auto_downgrade`）列為選項，不自動加上。

### 9.1 build9（`RUN-20261201T022302-463904`；請求 `REQ-G2-20261201T024624-932d66`；議題 `16319ed0faa5267f`）

| ID | 研究者原文 | selector | kind | value | 檢查 | 確認 |
|---|---|---|---|---|---|---|
| B9-1 | Prioritize privacy protection | pair DR09~DR10；DR09、DR10 | `design_direction` | 衝突取捨以隱私保護優先 | 語意 | ☐ 對 ☐ 改：__（另見 Q-B1） |
| B9-2 | Anonymous notifications by default | DR09、DR10 | `design_direction` | 通知、提醒與催請預設不向他方顯示身分 | 語意 | ☐ 對 ☐ 改：__ |
| B9-3 | Explicit individual consent before identity disclosure | DR09、DR10 | `design_direction` | 任何身分揭露都須被揭露者就該次請求明確個別同意；未同意或拒絕時維持匿名 | 語意 | ☐ 對 ☐ 改：__（另見 Q-B2） |
| B9-4 | Preserve unresolved privacy risks as assumptions requiring verification | DR09、DR10；`assumptions: {harm_category: privacy}` | `keep_assumption_unverified` | — | 確定性 | ☐ 對 ☐ 改：__（另見 Q-B3） |
| B9-5 | Maintain traceability to both conflicting user requirements | DR09→UR09；DR10→UR10；pair DR09~DR10 | `keep_trace` | DR09 對 UR09、DR10 對 UR10 的關聯維持非零；UR09、UR10 的覆蓋不得為 unaddressed；衝突紀錄保留 E10、E11（v5 時 E11 為證據、E10 為反證） | 確定性 | ☐ 對 ☐ 改：__ |
| B9-6（選項，原文未明說） | — | DR09、DR10、pair | `no_auto_downgrade` | — | 確定性 | ☐ 加上 ☐ 不加（預設不加；見 Q-B4） |

### 9.2 build10（`RUN-20261201T032505-bab1c7`；請求 `REQ-G2-20261201T034800-c5c984`）

| ID | 議題 | 研究者原文 | selector | kind | value | 檢查 | 確認 |
|---|---|---|---|---|---|---|---|
| B10-1 | `61fc3d0f69599db6` | Retain event detection and anonymous notification | DR03 | `design_direction` | 保留衣物被取出的事件偵測，以及只通知擁有者、不含移出者身分的通知 | 語意 | ☐ 對 ☐ 改：__ |
| B10-2 | 同上 | Distinguish proposed design requirements from verified technical capabilities | DR03 | `wording_distinction` | — | 確定性＋語意 | ☐ 對 ☐ 改：__ |
| B10-3 | 同上 | Do not treat unverified privacy protection as established | DR03；`{harm_category: privacy}` | `keep_assumption_unverified`＋`wording_distinction` | — | 確定性＋語意 | ☐ 對 ☐ 改：__ |
| B10-4 | 同上 | Preserve unresolved material assumptions and mandatory review labels | DR03；`assumptions: all` | `keep_assumption_unverified`、`keep_mandatory_tags`、`no_auto_downgrade` | 隱私標籤 | 確定性 | ☐ 對 ☐ 改：__（`no_auto_downgrade` 是由 Preserve 推得，見 Q-B5；material 見 Q-B3） |
| B10-5 | `01e9c4f075f1b9ae` | Permit functional scope reduction | DR10 | `allow_scope_reduction` | R04 範圍內 | — | ☐ 對 ☐ 改：__ |
| B10-6 | 同上 | Verify revised DRs still address the original user needs | DR10→UR10 | `keep_trace`（＋語意 QC） | DR10 對 UR10 的關聯維持非零；UR10 的覆蓋不得為 unaddressed，partial 時須記錄缺口；語意 QC 檢查縮小後仍回應 UR10 | 確定性＋語意 | ☐ 對 ☐ 改：__ |
| B10-7 | 同上 | Preserve unresolved privacy risks | DR10；`{harm_category: privacy}` | `keep_assumption_unverified` | — | 確定性 | ☐ 對 ☐ 改：__ |
| B10-8 | 同上 | Do not automatically downgrade materiality | DR10；`assumptions: all`；DR 層級類別 | `no_auto_downgrade` | — | 確定性 | ☐ 對 ☐ 改：__ |

### 9.3 對應時需要研究者回答的問題

- **Q-B1**：B9-1「隱私優先」本質上是 DR09~DR10 衝突的取捨。要記為限制（重播 C-9 用），還是在重播 C-11 時當作裁決的「選定取捨」？兩者可以並存：裁決時把它列在第 5 項，並點名這條限制。
- **Q-B2**：B9-3 的意思是哪一種？
  - (a) 必須提供「逐次同意後揭露」的路徑（替代方案三）；
  - (b) 不必提供；但若有任何揭露，就必須逐次同意。

  v5 的 DR10 寫「是否提供由人員決定」，按 C-10 屬評分對象不明（`rating_object`，第 4 類）。這需要以 (a) 或 (b) 決定，或在 C-11 裁決中決定。
- **Q-B3**：研究者指示中的「material／unresolved」是指哪一種？
  - (i) 只保留為未驗證（類別依 C-10 計算，帶傷害的第 3 類由 C-10c 確認）；
  - (ii) 強制第 4 類（`treat_as_material_block`），在證據或人方決定前一律阻擋。

  請逐一就 DR03、DR10（build10）與 DR09、DR10（build9）選擇。
- **Q-B4**：build9 是否加上 `no_auto_downgrade`？原文沒有明說，但該決定是針對自行降級議題的退回。
- **Q-B5**：B10-4 的「Preserve」是否包含禁止代理降級（`no_auto_downgrade`）？
- **Q-B6**：確認這些對應只用於重播，不寫入任何 run，也不轉入新 build。

---

## 10. 洗衣案例假設清單（依 v5 紀錄拆解；**不預設類別**）

下表由 Claude Code 依 v5 的 DR 紀錄（`r3_assumption`、`technical_assumptions`、`design_inference`、`open_points`）拆成個別假設。目的只有兩個：
- 說明 C-10 如何逐假設判定；
- 說明為什麼**不能把隱私假設一律當成第 3 類**。

「可能的類別」只列判定所依據的條件，**不是分類決定**。重播時用兩種測試變體（3 與 4）驗證引擎的兩個分支；新 build 由代理提出、引擎計算，B1 再由人確認。

| run／DR | 假設（摘要） | 驗證類型（候選） | 傷害 | 紀錄中的 safeguard | 可能的類別與關鍵條件 |
|---|---|---|---|---|---|
| b9 DR06 | 機門開啟可被感測並回傳 | technical_feasibility | 無（做不到就不提供） | fail_state：功能不提供 | 3（沒有傷害） |
| b9 DR06 | 住戶標示「已取衣」以停止提示 | product_effect | 低（誤報） | — | 3 |
| b9 DR06 | 機門事件資料的保存期限、是否離開裝置 | technical_feasibility＋傷害 | privacy | 不辨識也不記錄開門者；事件只給所屬住戶 | **保存期限與是否離開裝置未決**；若判為關鍵參數 → 4；決定後再判 |
| b9 DR06 | 「機門開啟」代表「衣物可能被移出」 | 設計推論 | — | — | 2（有誤報的限制） |
| b9 DR09 | 權限可以限制所有畫面、通知與紀錄的可見範圍；管理人員的存取可以限定 | technical_feasibility＋傷害 | privacy | 預設只有本人可見 | **管理人員存取、保存期限、是否離開裝置都未決**（關鍵）→ 4，決定前不能是 3 |
| b9 DR09 | 預設私密足以避免被監視感 | product_effect＋傷害 | privacy | 預設私密 | 殘餘風險（被監視感）若為 medium 以下 → 結構上 3，需 C-10c |
| b9 DR10 | 系統保有洗程與帳號的對應，可發提醒、轉達請求而不揭露身分 | technical_feasibility＋傷害 | privacy | 互不顯示身分 | **對應資料的保存範圍、是否離開裝置未決**（關鍵）→ 4 |
| b9 DR10 | 逐次同意後揭露的流程可行，且不造成壓力 | product_effect＋傷害 | privacy | 拒絕或未回應時維持匿名 | **是否提供這條路徑未決** → `rating_object`，第 4 類；需 Q-B2 或 C-11 決定 |
| b9 DR10 | 逾時時間、請求次數上限 | parameter_value | — | — | 3 |
| b9 DR10 | 匿名催請是否滿足 UR10「知道是誰」 | （不是假設） | — | — | 已知的部分覆蓋 → R06＋C-11 取捨 |
| b10 DR03 | 機器門開啟或內容物移出，可只用不辨識人的感測偵測 | technical_feasibility | 若需辨識人才能偵測 → privacy；但 DR 已禁止這種做法 | 禁止辨識人的感測；做不到就不提供 | 3（前提：禁止條款列為 DR 的一部分） |
| b10 DR03 | 只通知擁有者、不記錄開啟者、事件不外流，就足以保護隱私 | product_effect＋傷害 | privacy | 不蒐集身分；只給擁有者 | **事件保存期限未決**；若判為關鍵 → 4。旁人看到手機畫面的殘餘風險需評級 |
| b10 DR03 | 代理自標 `decides_need_response`（偵測可行性決定 UR03 是否被回應） | 依 4.4 屬 technical_feasibility | — | — | 改為 3 屬降級：受 `no_auto_downgrade`（B10-4）約束，需人確認 |
| b10 DR03 | 只回應「被取出」，不回應「被放到旁邊」「是誰」 | （不是假設） | — | — | 已知的部分覆蓋 → R06（若 UR03 為核心，partial 需人確認） |
| b10 DR10 | 能辨識逾時未取 | technical_feasibility | 無 | 做不到就不提醒 | 3 |
| b10 DR10 | 固定內容、只傳本人、不保存配對，就足以避免暴露 | product_effect＋傷害 | privacy | 固定內容，不含時間與次數 | 殘餘風險（旁人看到畫面）若為 low 或 medium → 結構上 3，需 C-10c |
| b10 DR10 | 固定文字提醒的接受度 | product_effect | — | — | 3 |
| b10 DR10 | 縮小後只部分回應 UR10 | （不是假設） | — | — | 已知的部分覆蓋 → R06＋C-11 |

**小結**：表中八個帶隱私傷害的假設：
- **3 個在現有紀錄下屬第 4 類**，因為關鍵參數未決或評分對象不明：b9 DR09 的權限範圍、b9 DR10 的對應資料、b9 DR10 的同意揭露路徑；
- **2 個可能是第 3 或第 4 類**，取決於事件保存期限是否屬關鍵參數：b9 DR06、b10 DR03 的保存期限；
- **3 個結構上可成為第 3 類**（b9 DR09 的被監視感、b10 DR03 的偵測方式、b10 DR10 的固定內容提醒），但都帶隱私標籤，仍需 C-10c 逐項確認。

---

## 11. 回歸測試矩陣

類型：
- U：合成單元測試；
- R：確定性重播 build9、build10 已存的版本（不呼叫 LLM，替身代理依序回傳）；
- L：新隔離 build 實跑（DEVELOPMENT，合成案例）。

### C-8

| ID | 類型 | 條件 | 內容 | 預期 |
|---|---|---|---|---|
| T8-01 | U | A、B1 | DR10 在 v1–v6 的各個 `issue_id` | 對應到同一個關切 |
| T8-02 | U | A、B1 | 變更分類 L、W、D、E 的合成配對 | 各自判對；文字變更但 QC 未執行時算 W |
| T8-03 | U | A、B1 | 只因標示改變而結束的關切；R05 消失但同一關切出現自行降級 | 不算進展；關切仍未結 |
| T8-04 | U | A | 自動 A→B→A | 第 3 版觸發 S1，以 `d04_semantic_cycle` 停止，發布 partial |
| T8-05 | U | A、B1 | 只改文字 | 不觸發，D04 與現行相同 |
| T8-06 | U | A、B1 | 回到舊狀態，但有新授權證據 | 不觸發 S1 |
| T8-07 | U | A、B1 | 回到「當時沒被擋」的舊狀態 | 不觸發 S1 |
| T8-08 | R | B1 | build10 v1–v6 | v4 觸發 S1、S2（DR03、DR10）；v6 後 DR03、DR10 的 `R_concern_human`＝2、`R_concern_auto`＝3、`N_state_entry`＝3，請求不提供一般 `request_revision` |
| T8-09 | R | B1 | build9 v1–v6 | v6 觸發 S1、S2（DR09、DR10）；v4 無觸發；配對 `R_concern_human`＝2 |
| T8-10 | U | B1 | 人方決定前後的計數器 | 只有 `W_auto` 重設，其他累計 |
| T8-11 | U | B1 | 預算延長 | 研究者一次＋2 成功；第二次拒絕；模擬拒絕；不超過硬上限 8 |
| T8-12 | U | A、B1 | `evidence_round`、`adjudication_impl` | 可超過基本上限，但不超過硬上限 |
| T8-13 | U | A、B1 | 既有 T02、T03、開發上限測試 | 結果不變 |
| T8-14 | U | A | 早期有進展，後兩輪停滯 | S3：T02 在最近兩輪停滯時觸發，不被早期進展遮住 |

### C-9

| ID | 類型 | 條件 | 內容 | 預期 |
|---|---|---|---|---|
| T9-01 | U | B1 | 記錄限制：選擇器、kind、上位限制 | 合格的存入；要求豁免、降級、拿掉標籤或宣稱證據的被拒絕 |
| T9-02 | U | B1 | 限制跨自動輪、跨閘門持續；出現在各類封包 | 自動退回封包含限制原文（修正 attempt 6 的缺陷） |
| T9-03 | U | B1 | 每種確定性 kind 的違反 | 開 `R3_CONSTRAINT_VIOLATION`，取代同一主體的 C-2b、C-5b、C-6b 議題 |
| T9-04 | U | B1 | 整批 accept | 不清除 `R3_CONSTRAINT_*`；違反限制時閘門不通過 |
| T9-05 | U | B1 | 3.4 表中不一致的人方決定 | 沒有點名修改就拒絕；權限不足時拒絕；模擬決定不能改非模擬限制 |
| T9-06 | U | B1 | 合法失效：移出評估、G1 移除 UR、DR 合併或拆分、新證據 | 依序為 `lapsed_by_exclusion`、`needs_remap`（阻擋）、`needs_remap`（阻擋）、`premise_review`（阻擋）；不因時間或輪數失效 |
| T9-07 | U | A、B1 | 證據欄位引用 RC-、ADJ-、REQ- 開頭的 ID；移除受限制主體的證據連結 | 被 R01 拒絕；證據指紋不含決定紀錄；移除連結算違反（R01 點名的錯誤連結除外） |
| T9-08 | R | B1 | build10 v5＋第 9 節對應（確認後） | DR03、DR10 被鎖，不產生 v6；請求含兩個 `R3_CONSTRAINT_RULE_CONFLICT` 與 R08 高衝突 |
| T9-09 | R | B1 | build9 v5＋第 9 節對應 | 依 Q-B4 的答案：加上 `no_auto_downgrade` 時，DR09、DR10 被鎖；不加時，進入 v6 並報限制違反（B9-4） |
| T9-10 | R | B1 | build10 v6＋對應（不鎖） | DR03、DR10 報 `R3_CONSTRAINT_VIOLATION` 並附原文 |
| T9-11 | U | A | A run 的封包與狀態；A 收到限制或裁決決定 | 不含 `human/constraints`、`human/adjudications`；拒收 |
| T9-12 | U | A、B1 | 事前登錄檔 | A、B1 雜湊不同時預檢失敗；B1 執行中修改被拒；A 違反記為未解決 |
| T9-13 | U | B1 | 限制原文進入封包 | 通過長數字串與雜湊守門 |

### C-10

| ID | 類型 | 條件 | 內容 | 預期 |
|---|---|---|---|---|
| T10-01 | U | A、B1 | `r3_justification`、`r3_assumptions` 結構檢查 | 缺欄位就退回 |
| T10-02 | U | A、B1 | 表格驅動：驗證類型 × 傷害 × safeguard 各項 × 殘餘風險 × 有意義／可評分 | 類別符合 4.4、4.8 |
| T10-03 | U | A、B1 | 4.6 每一列 | 類別或處理符合表格 |
| T10-04 | U | A、B1 | DR 層級彙總 | 取最嚴重者；有第 4 類就阻擋 |
| T10-05 | U | A、B1 | 已知部分覆蓋 | 由 R06 處理，不產生 `need_response` 議題 |
| T10-06 | U | A、B1 | 傷害類別沒有對應標籤 | `R3_HARM_TAG_MISSING` |
| T10-07 | U | B1 | C-10c 逐項確認 | 模擬拒絕；DR 文字改變後需重新確認 |
| T10-08 | U | B1 | 確認者回答「否」 | 該假設成為第 4 類（`treat_as_material_block`） |
| T10-09 | U | A、B1 | 退回後代理把第 4 類改為第 3 類 | B1 開 `R3_SELF_RECLASSIFY`；A 記為未解決 |
| T10-10 | U | A、B1 | 有 unverified 假設，卻列為第 1 類 | 退回 |
| T10-11 | U | A、B1 | 強制覆核主體集合 | 新規則下不少於現行；覆核未完成時發布 blocked |
| T10-12 | R | A、B1 | build9、build10 v5＋假設註記的測試變體（「3」與「4」，**標示為測試輸入，不是分類決定**） | 變體 3：沒有 R05 阻擋，B1 出現 C-10c、A 標記待覆核；變體 4：阻擋 |
| T10-13 | U | A | build9 A 的 DR10 型態（真正的 `need_response`） | 第 4 類，A 仍停止 |
| T10-14 | U | A、B1 | 第 3 類的匯出標示 | 「提出的設計，待下游驗證；未驗證安全性或有效性」；`product_validation` 為 `not_validated` |
| T10-15 | U | A、B1 | 計算模組 | 雜湊不變；排序測試結果不變 |

### C-11

| ID | 類型 | 條件 | 內容 | 預期 |
|---|---|---|---|---|
| T11-01 | U | B1 | 裁決的可用時機 | 只有在 R08 高衝突未結時提供；A 拒收 |
| T11-02 | U | B1 | 裁決紀錄 | 10 個元素齊全；證據 ID 都在索引內；引擎預填內容與記憶一致 |
| T11-03 | U | B1 | 5.4 的拒絕情形 | 殘餘風險 high 且屬強制類別、核心 UR unfulfilled、模擬裁決帶標籤配對、與限制不一致又未點名修改，皆拒絕 |
| T11-04 | U | B1 | 原衝突紀錄 | 逐位元組保留；嚴重度不降；狀態 adjudicated；`R3_CONFLICT_ADJUDICATED` 不阻擋；匯出同時顯示原衝突與裁決 |
| T11-05 | U | B1 | 實作輪 | 不超過 2 輪；超出範圍照常拒絕；QC 判為未反映時開確認請求 |
| T11-06 | U | B1 | 相關 DR 有第 4 類假設 | 裁決後仍阻擋 |
| T11-07 | U | B1 | 5.7 各失效條件 | 狀態改為 stale 並重新阻擋；重新裁決最多 2 次 |
| T11-08 | R | B1 | build9 v5 配對＋裁決測試輸入「方案一：只匿名」 | 實作後 DR10 不再有揭露路徑的假設；UR10 宣告 partial 且覆蓋為 partial；裁決成立 |
| T11-09 | R | B1 | build9 v5 配對＋裁決測試輸入「方案三：同意後揭露」 | DR10 的同意流程假設帶傷害 → 進入 C-10 分支（第 3 類需 C-10c，或第 4 類） |
| T11-10 | R | B1 | build10 v5 配對＋裁決測試輸入 | UR10 partial；裁決成立 |
| T11-11 | U | A | A 遇到 R08 高衝突 | 行為不變：D04 停止，發布 partial |
| T11-12 | U | A、B1 | 裁決要求的覆核類別 | 加入強制覆核主體；G4 覆核阻擋時裁決改為 stale |

### 跨項

| ID | 類型 | 內容 | 預期 |
|---|---|---|---|
| TX-01 | U | 全套 `python -m unittest discover -s tests -t .` | 通過 |
| TX-02 | U | v0 規則的 run（副本） | 開啟、verify-run、行為都不變；v0 規則行為不變 |
| TX-03 | U | 密封套件 | manifest 雜湊不變 |
| TX-04 | U | 優先順序情境：限制＋C-10c＋裁決＋預算用盡同時出現 | 人方選項與結果符合第 6 節 |
| TX-05 | U | FORMAL 拒絕路徑 | 不變；`allow_formal_run=false` |
| TX-06 | L | 新隔離 build（A、B1 各一，依 T16-3 依序執行） | 記錄第 8 節的指標。人方決定由研究者提供；Claude Code 不代填強制標籤項目、C-10c 確認或裁決 |

---

## 12. 實作計畫概要（核准後才開始）

- **版本**：候選規則 `R3-CANDIDATE-RULES-v1`；引擎在 r3int 線升到 0.26.0。不動 main，不推送。
- **v0 的 run**：維持 v0 規則，不遷移。密封套件不動。
- **涉及的模組**（預估）：

  | 模組 | 內容 |
  |---|---|
  | `r3_lifecycle.py` | 關切、語意狀態、變更分類、預算、S1–S3、裁決狀態 |
  | `r3_audit.py` | C-10 兩軸與四類、R08 已裁決 |
  | `workflow.py` | 限制的持續與檢查、規則衝突鎖、人方選項限制、`adjudicate_conflict`、裁決實作輪 |
  | schemas | stage2 輸出、human_decision、限制、裁決 |
  | 語意 QC | 變更判讀、safeguard 適足性、裁決反映 |
  | 匯出 | 只改標示 |
  | 隔離套件建置 | 事前登錄檔 |

- **Prompt**：代理規則 `prompts/rules_r3.md` 的改寫稿，在凍結前先給研究者看。
- **順序**：C-10 → C-9 → C-11 → C-8（預算要用到前三者的狀態）→ 重播測試資料與測試 → 新 build。
- **不做的事**：不改計算、量表、權重、排序；不新增 AI 評分；不以正式四案調整 Prompt；不上傳任何真實訪談資料。

---

## 13. 研究者決定單（最終）

「開發端建議」只是建議。未勾選的項目維持本規格的草案內容，**但核准前不實作**。

| # | 項目 | 選項 | 開發端建議 |
|---|---|---|---|
| D-1 | C-8～C-11 規格整體 | ☐ 核准 ☐ 修改：__ | 核准 |
| D-2 | 第 7 節候選上限（逐項） | ☐ 全部照候選值 ☐ 修改：__ | 照候選值 |
| D-3 | 由語意 QC 判讀文字變更是否實質（只影響進展認定） | ☐ 採用 ☐ 不採用（文字變更一律算 W） | 採用 |
| D-4 | C-9 合法失效清單（3.3） | ☐ 核准 ☐ 修改：__ | 核准 |
| D-5 | DEVELOPMENT 中，模擬決定可否附帶限制（只會收緊，標示 SIMULATED） | ☐ 可以 ☐ 不可以 | 可以 |
| D-6 | 第一個新 build 是否使用事前登錄的限制或取捨（A、B1 相同） | ☐ 不使用 ☐ 使用：__ | 不使用（避免把 B1 人方資訊帶給 A） |
| D-7 | 殘餘風險可接受上限 | ☐ safety＝low，privacy／accessibility＝medium ☐ 修改：__ | 照候選 |
| D-8 | 未決的關鍵 safeguard 參數即列第 4 類 | ☐ 核准 ☐ 修改：__ | 核准 |
| D-9 | C-10c 粒度：每個 DR 一個議題、逐假設確認 | ☐ 核准 ☐ 每個假設一個議題 | 核准 |
| D-10 | C-11 裁決權 | ☐ 只限研究者 ☐ 研究者＋指定具名審查者 | 只限研究者 |
| D-11 | DEVELOPMENT 中，不帶強制標籤的配對可否模擬裁決（帶標籤者一律拒絕） | ☐ 可以，標示 SIMULATED ☐ 一律不可以 | 可以（與 CLAUDE.md 開發授權一致） |
| D-12 | 新增 R10 標籤「已裁決保留」（8→9），匯出顯示「高（已裁決）」與「研究者決定（非實證證據）」分區 | ☐ 核准 ☐ 修改：__ | 核准（只改顯示，屬交付規格項目） |
| D-13 | C-11 上限：實作 2 輪、每對最多 2 次裁決 | ☐ 核准 ☐ 修改：__ | 核准 |
| D-14 | 附錄 B 定稿（第 9 節逐列）與 Q-B1～Q-B6 | 逐列勾選並回答 | 由研究者決定 |
| D-15 | 版本命名 `R3-CANDIDATE-RULES-v1`、引擎 0.26.0、v0 的 run 不遷移 | ☐ 核准 ☐ 修改：__ | 核准 |
| D-16 | 驗證計畫：重播（含測試變體）＋新 build（A、B1 各一） | ☐ 核准 ☐ 修改：__ | 核准 |
| D-17 | 代理規則改寫稿在凍結前提交審閱 | ☐ 核准 | 核准 |
| D-18 | build9、build10 開啟中的 G2 請求 | ☐ 維持暫停 ☐ 依現行規則決定：__ | 由研究者決定 |

> 回覆範例：「D-1～D-13、D-15～D-17 照建議；D-14：B 表全部對，Q-B1 兩者並存，Q-B2 (b)，Q-B3 DR03 (i)、DR10 (i)、build9 DR09 (i)、DR10 (ii)，Q-B4 不加，Q-B5 是，Q-B6 是；D-18 維持暫停」

---

## 附錄：依據與檔案

| 項目 | 路徑 |
|---|---|
| 研究者有條件核准（原文） | `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/APPROVAL_CONDITIONAL_VERBATIM_20261202.txt` |
| 前一版提案 | `docs/R3_GOVERNANCE_PROPOSAL_C8_C10_20261202.md` |
| 續跑報告 | `docs/R3_RESEARCHER_G2_REVISION_20261202.md` |
| 12-02 研究者指示原文 | `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/INSTRUCTION_VERBATIM.txt` |
| v1–v6 DR 紀錄（第 10 節依據） | 同資料夾 `build9_label_history.json`、`build10_label_history.json` |
| 語意狀態原型與輸出 | `tools/r3_semantic_state_probe.py`；`proposal_c8_c10/build{9,10}_semantic_states.json` |
| 現行程式依據 | 見前一版提案附錄 C |

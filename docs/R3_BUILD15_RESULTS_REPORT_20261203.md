# R3 build15 結果報告（引擎 0.29.0、R3-CANDIDATE-RULES-v3、SYN_R3_LAUNDRY_RCC4）

2026-12-03｜DEVELOPMENT｜`allow_formal_run=false`｜決定紀錄 RD-R3-B15-20261203

**依據：** 研究者指示（逐字檔：`pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/BUILD15_TERMINATION_VERBATIM_20261203.txt`）。

**事前原則：** `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/build15_preregistration_20261203/DECISION_POLICY.md`，在建套件前提交（commit dcb95da）。

**本報告的性質：**
- 所有模擬決定都標示 SIMULATED，以 `simulated_researcher` 角色記錄，不是任何人的決定、核准或評分。
- Step 5 的評分值是登記產生器的模擬值，不是使用者共識。
- 所有結果都是開發結果，不能作為正式評估的依據。

---

## 0. 摘要

| | A（單一 LLM） | B1（完整 MAS） |
|---|---|---|
| 結束位置 | 第二階段（QFD）自我檢核，依規則停止（`d04_budget`） | G2，模擬 `pause` |
| 第一階段 | 自我修訂 2 輪後通過 | G1 自動退回 2 次後交人，模擬 `accept`（逐項點名 12 項可豁免議題） |
| Step 5 | X01 已匯出；run 在需要評分之前就停止，沒有匯回 | 經本機網站往返完成（種子 5841），11 項評分匯回 |
| 第二階段 | 2 輪自我修訂後仍有 11 項未解議題；R-A1 判定**不交棒** | G2 第 1 次：51 項開啟，其中 C-10c 7 項、QC 證據忠實 3 項；點名修訂一次後，第 2 次：56 項開啟，C-10c 7 項、QC 證據忠實 7 項 |
| R-A1 | 有評估：11 項中 5 項屬阻擋層級（4 項 T2、1 項 T3），所以停止 | 不適用 |
| 匯出 | `_PARTIAL` PDF 與活頁簿（合法階段只有 stage1） | 進行中不能正式匯出；另產生標示為 `IN_PROGRESS` 的診斷副本 |
| X05／網站 | X05-27FB4C7C115C，網站一次接受，9 個分頁都回 200 | run 進行中，沒有封存 X05 |
| Step 10、SOC、聯合排序、完整品質屋 | 沒有到達 | 沒有到達 |

**重點：**
1. **CC05 生效，A 與 B1 一致。**
   - 「輪椅進出洗衣間」（E09）依 CC05 I1 判為核心；
   - 「自己操作按鈕與投幣口」（E04）依 CC05 I2 判為核心；
   - 在 build14，A 把這兩項都判為非核心；B1 把 E04 判為非核心，E09 則判不出核心，因此停在 G1。
2. **CC01～CC04 的判定與 build14 一致。**
3. **B1 第一次通過 G1、做完 Step 5 並到達 G2。**
   - 停在 G2 的原因是 7 項 C-10c 具名逐假設確認：只有具名人員能做，模擬確認一律被拒，依原則不嘗試。
   - 此外，點名修訂一次之後仍有 QC 證據忠實發現。
4. **A 的 R-A1 依登記的分級表運作。** 未解議題含證據忠實（T2）與核心覆蓋不足（T3），所以不交棒、依規則停止。
5. **沒有發現可重現的引擎缺陷，也沒有新增治理規則。** 本輪只為操作改了兩個工具（見第 5 節）。
6. **v3 的四類判讀項目中，只有 `inference`、`coverage_effect`、`counterevidence_removed` 出現過，`prior_claim` 沒有出現。** 逐一核對後，出現與不出現都符合核定的規則範圍（見第 4.4 節）。

---

## 1. 執行前

- **回歸測試：** 1418 項通過，跳過 6 項，預期失敗 3 項。預期失敗是 v2 缺陷的紀錄，v3 已修正。
  - 紀錄檔：`build15_preregistration_20261203/REGRESSION_SUITE_before_build15.txt`。
- **R-A1 在 v3 下的確認：** `build15_preregistration_20261203/R-A1_V3_VERIFICATION.json`。
  - 規則集是 R3-CANDIDATE-RULES-v3，封包標籤 `+GOV1+GOV2+GOV3`；
  - `r3_a_handover = R-A1` 已啟用；
  - OTHER 歸 T6，`R3_COUNTEREVIDENCE_REMOVED` 歸 T2；
  - 預算與 build14 相同（自動修訂 2 輪，D-19）。
- **套件：** `/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261203T065915Z-2698/`
  - 由乾淨的 commit dcb95da 建立；
  - A 與 B1 的共用摘要相同（`5559835b…`）；
  - 兩個套件的 `實驗參數.json` 都是 `allow_formal_run: false`。
- **順序：** 先跑 A，A 結束後才建立並驅動 B1。同一時間只有本工作階段驅動，每次派發前都重讀 `next-actions`。

---

## 2. A（單一 LLM）

run：`RUN-20261203T065926-969fc9`

### 2.1 經過

| 階段 | 經過 |
|---|---|
| 第一階段 | **第 1 版**：自我檢核 1 項（UR12 把解法當需求）。<br>**第 2 版**：4 項（UR12 分類疑義；UR11、UR12 的 OTHER；UR12 主張部分支持）。<br>**第 3 版**：全部通過。 |
| Step 5 | 匯出待評清單 X01（12 項 UR）。A 的流程不在這裡等評分，直接進入第二階段；評分要到計算重要度時才需要。 |
| 第二階段 | **第 1 版**：10 項未解。<br>**第 2 版**：12 項未解，其中 DR03、DR11 有第 4 類假設。<br>**第 3 版**：DR03、DR11 以重新設計出口由第 4 類降為第 3 類（A 自我檢核判定，不是獨立檢核）。仍有 11 項未解，預算用完。 |
| 預算用完時 | R-A1 評估後判定不交棒，依規則停止（`d04_budget`）。 |

### 2.2 R-A1 的判定

| 議題 | 分級 | 是否阻擋 |
|---|---|---|
| `EVIDENCE_DOES_NOT_SUPPORT`：DR04、DR09、UR04、UR08 | T2 證據忠實 | 阻擋 |
| `R3_COVERAGE_CORE_PARTIAL`：UR03（核心需求「衣服被拿出來放旁邊，也想知道」只被部分覆蓋） | T3 核心未解 | 阻擋 |
| `R3_COVERAGE_GAP`：UR11 | T6 | 不阻擋 |
| `VAGUE_REQUIREMENT`：DR04、roof DR03~DR10 | T6 | 不阻擋 |
| `RELATION_DOUBT`：roof DR01~DR09、roof DR02~DR10 | T6 | 不阻擋 |
| `OTHER`：UR01 | T6（v3 下 OTHER 歸 T6） | 不阻擋 |

- 有 5 項阻擋議題，所以 R-A1 記為 `stop`，不交棒。執行紀錄第 69 筆是 `r3_a_handover`，第 70 筆是 `run_stopped`。
- 因為沒有交棒，`a_handover_limitations` 是空的：X05 與活頁簿都沒有「A 交棒限制（R-A1）」這一列。這是設計行為，交棒時才會寫入。
- `R3_COVERAGE_CORE_PARTIAL` 在 A 屬 T3（阻擋），在 B1 依事前原則第 5 節是可點名接受的可豁免議題。這是登記表本來的設計，第 4.3 節照實列出。

### 2.3 結束後

- **匯出：** `SMPF_Quality_House_PARTIAL.pdf`、`SMPF_Results_PARTIAL.xlsx`。
  - 合法階段只有 stage1；
  - 沒有名次，也沒有排序。
- **X05：** X05-27FB4C7C115C。
  - 匯入本機網站測試資料庫，一次接受；
  - 9 個分頁都回 200；
  - 網站顯示 12 筆需求、33 筆議題紀錄、20 筆證據連結；
  - 網站警告 V-22「尚未鎖定共同需求基準」，開發模式只警告。
- **強制覆核：** 7 項，都是 pending，沒有模擬。
  - 隱私：DR01、DR03、DR10、DR11；
  - 無障礙：DR07、DR08；
  - 安全：DR08。
- **Step 5 沒有做網站往返：**
  - 事前原則第 4 節規定 A 停止後就結束，只做合法匯出與 X05。
  - 停止的 run 匯入評分，不會改變任何合法結果，所以沒有做。
  - 這一點照實記錄；若研究者要求，可以補做，結果仍不會進入 run 的合法階段。
- **快照：** `snapshots/A_A_END_d04_budget_stage2/`，verify-run 為 ok。

---

## 3. B1（完整 MAS）

run：`RUN-20261203T072920-0bd9d0`

### 3.1 G1

| 檢核 | 結果 |
|---|---|
| 第 1 次 | 引擎自動退回：`R3_CORE_NEED_MISSING`（UR04、UR05）。<br>需求結構化代理把依據寫成「已釐清的判準」（`registered_criterion_clarified`），引用 CC05 使用說明的 B-1、B-2，但沒有已記錄的研究者釐清，所以引擎判為缺少核心判定。 |
| 第 2 次 | 第 2 版改為直接依登錄判準：UR04 依 CC05 I2、UR05 依 CC05 I1，前述議題已解。<br>引擎再自動退回：`R3_UR_CLAIM_PARTIALLY_SUPPORTED`（UR07「提醒」只部分有 E05 支持）。 |
| 第 3 次 | 第 3 版把「提醒」改為「通知」，議題已解。<br>這次交人，開啟的 12 項全部可豁免：<br>• 情境分析待覆核；<br>• 4 筆代理回報衝突；<br>• UR04、UR08、UR09 待覆核；<br>• C10 未形成 UR；<br>• E08 待人判斷；<br>• QC 指出 UR08 分類疑義、UR11 把解法當需求。 |

**模擬決定：** 依事前原則第 5 節「只剩其他可豁免議題：逐項點名 accept」。
- 理由中逐項列出 12 項未解限制，並註明 UR04、UR05 的無障礙強制覆核不由本決定代做。
- G1 第 4 次檢核通過。

### 3.2 Step 5（網站往返）

1. 登記產生器以種子 5841 產生評分值；
2. 本機網站 smpf-eval-web 的測試資料庫先重設，匯入 X01，逐格原封不動輸入 11 項；
3. 網站匯出 X02（11 筆），匯回 run：確認 11 項，待評 0 項。

網站警告「第一輪只有一個版本」（DEC-11，開發模式允許）。

### 3.3 G2

**第 1 次檢核：** 開啟 51 項。

| 類別 | 項數 | 可否豁免 |
|---|---|---|
| `R3_TAGGED_ASSUMPTION_CONFIRM`（C-10c）：DR03、DR06、DR07、DR08、DR09、DR10、DR11 | 7 | 不可豁免；只有具名人員能逐假設確認 |
| `SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT`：DR04、roof DR01~DR02、roof DR05~DR07 | 3 | 可豁免，但依原則不整批接受 |
| 其他（屋頂與負向影響待覆核、技術假設未驗證、QC 關聯疑義與 safeguard 不清、`R3_COVERAGE_CORE_PARTIAL` UR11 等） | 41 | 可豁免 |

**模擬決定 1：** `request_revision`，只點名 3 項 QC 證據忠實發現。
- 依據是事前原則第 5 節「點名 request_revision 一次，仍在就 pause」。
- C-10c 依同節「不做」，理由中寫明本決定不是確認。

**修訂結果（比對修訂前後版本）：**
- DR04：需求文字與細節改寫，E07 由間接支持改為情境背景；
- roof DR01~DR02、roof DR05~DR07：理由改寫，標明「同一畫面」與夜間靜音是設計假設或推論，這兩項發現已不在；
- UR08 的支持 DR 由 DR05、DR04 減為 DR05；
- 其他 DR、關聯格、衝突紀錄都沒有改。

**第 2 次檢核：** 開啟 56 項。
- C-10c 仍是 7 項；
- QC 證據忠實發現 7 項：
  - DR04 有新的一項：設定頁與單日則數上限不在 E05；
  - 另有 6 項新的：DR01、DR02、DR03|UR08、DR05、DR07、roof DR04~DR05。

**模擬決定 2：** `pause`。
- 依據是事前原則第 5 節：「仍在就 pause」，以及「C-10c：不做，pause」。
- 沒有接受、豁免或確認任何議題，也沒有延長預算。

### 3.4 停止後

- **正式匯出：** 引擎拒絕，原因是「R3 run in progress (awaiting_human)」。交付檔與 X05 封存要等 run 完成或停止才會產生。
- **診斷副本：** 引擎對進行中的 run 提供 `--diagnostic`，輸出標示 `IN_PROGRESS` 的副本。
  - 檔案：`SMPF_Quality_House_IN_PROGRESS.pdf`、`SMPF_Results_IN_PROGRESS.xlsx`；
  - 沒有封存 X05，不是交付物。
- **X05／網站：** run 進行中，沒有 X05 可以匯入網站。
- **強制覆核（G4 才處理，尚未到達）：** 7 項，都是 pending，沒有模擬。
  - 隱私：DR03、DR06、DR07、DR08、DR11；
  - 無障礙：DR09、DR10。
- **快照：** `snapshots/B1_B1_G2_paused_C10c_QC/`，7 項檢查都是 exit 0，verify-run 為 ok。

---

## 4. 事前登記的觀察（第 8 節，描述性，不挑選）

### 4.1 CC05

| 需求 | 證據 | build15 A | build15 B1 | build14 A | build14 B1 |
|---|---|---|---|---|---|
| 輪椅能自己進出洗衣間 | E09（觀察紀錄） | 核心，CC05 I1 | 核心，CC05 I1 | 非核心 | 判不出（停在 G1） |
| 自己操作烘衣機按鈕與投幣口 | E04 | 核心，CC05 I2 | 核心，CC05 I2 | 非核心 | 非核心 |

**判定理由寫出的依據：**
- **A：** 寫明 I1、I2 與證據內容，例如「輪椅使用者因按鈕與投幣口太高而必須等人幫忙」，沒有引用 B-1～B-6。
- **B1：**
  - 第 1 版引用 B-1、B-2，但把依據類型寫成「已釐清的判準」，被引擎退回；
  - 第 2、3 版只寫 I1、I2 與證據，並註明 UR05 只有觀察證據、屬推論。

**無障礙需求沒有自動被當成核心：**
- 兩個條件都是逐項對照 CC05 的涵蓋例才判為核心；
- UR04、UR05 的支持類型都標為推論；
- 隱私需求「不想讓別人知道我什麼時候洗衣服」在兩個條件都判為非核心，理由是沒有適用的判準。

### 4.2 CC01～CC04（與 build14 比較）

| 需求 | 判準 | A | B1 | 與 build14 |
|---|---|---|---|---|
| 在家知道哪一台空著（E01） | CC01 | 核心 | 核心 | 一致 |
| 先預約時段（E12、E13） | CC02 | 核心 | 核心 | 一致 |
| 洗完了沒、還剩多久（E02、E03） | CC03 I2、I3 | 核心 | 核心 | 一致 |
| 洗好了叫我（E06） | CC03 I1 | 核心 | 核心 | 一致 |
| 提醒或通知不要太多（E05） | CC03 X6 | 非核心 | 非核心 | 一致 |
| 夜間提示聲不要吵（E07） | CC03 X6 | 非核心 | 非核心 | 一致 |
| 衣服被拿出來放旁邊也想知道（E03） | CC04 I3 | 核心 | 核心 | 一致 |
| 想知道是誰佔著機器（E11） | CC03 X3、CC04 X1 | 非核心 | 非核心 | 一致 |

**拆分差異：**
- A 把 E11 拆成兩項：「想知道是誰」、「希望他來拿」，兩項都判為非核心。
- B1 只保留「想知道是誰」，把「叫他來拿」當成使用者提出的做法。

**A 的自我檢核以 OTHER 指出兩件事：**
- UR11、UR12 引用的不涵蓋例不貼切（CC04 X1、X3 對 CC03 X3）；
- A 在第 3 版把理由改為只引用 CC03 X3。

### 4.3 R-A1

- **預算用完時沒有交棒：** 有 4 項 T2、1 項 T3 阻擋議題。
- **分級與交棒範圍：** 見第 2.2 節。如果只剩 T5、T6 議題，R-A1 才會交棒。
- **寫進 X05 與活頁簿：**
  - 判定事件 `r3_a_handover`（含每項分級與阻擋清單）寫在執行紀錄；
  - 因為是 `stop`，X05 與活頁簿沒有交棒限制列。
- **A 與 B1 的不對稱：** `R3_COVERAGE_CORE_PARTIAL` 在 A 是 T3 阻擋，在 B1 是可點名接受的可豁免議題。
  - 這是已核定的分級表（合併報告第 2.4 節）與 B1 決定表本來的差異，不是實作缺陷；
  - 列出來供研究者判斷是否要調整。依指示，本輪沒有調整。

### 4.4 v3 判讀項目

| 項目 | A（自我檢核） | B1（獨立 QC） |
|---|---|---|
| `inference` | 23 項（第一階段 7、8、8），全部答 reasonable | 12 項（G1 三次 QC 各 4），全部答 reasonable |
| `coverage_effect` | 1 項（第二階段第 2 輪：UR03），答 partial | 0 項 |
| `counterevidence_removed` | 1 項（第二階段第 2 輪：DR11/E10），答 justified，理由是 E10 改為間接支持、沒有丟棄 | 0 項 |
| `prior_claim` | 0 項 | 0 項 |

**沒有出現的項目，逐一核對後都符合核定範圍：**
- **`prior_claim`：** 核定的 D17-D1 只追蹤「先前判為沒有證據支持」的主張（`R3_UR_CLAIM_UNSUPPORTED`）。
  - 兩個 run 都沒有出現這種判定，只出現過「部分支持」（`R3_UR_CLAIM_PARTIALLY_SUPPORTED`）；
  - A 的 UR12「他來拿」字串仍在文字中，由 v2 檢查處理，片段改標為推論後，`inference` 項目判為合理；
  - B1 的 UR07 依檢核意見把「提醒」縮窄為「通知」。
- **B1 G2 修訂後的 `coverage_effect` 與 `counterevidence_removed`：** 以引擎函式對照修訂前後版本：
  - 反證一項都沒有移除；
  - 唯一的覆蓋變動是 UR08 的支持 DR 由 DR05、DR04 減為 DR05，但 UR08 不是核心需求，不在 P-2 的範圍內。

**v3 判讀產生的議題：**
- A 的 `coverage_effect:UR03` 答 partial，與引擎的 R06 判定一致，最後成為 T3 阻擋。
- 其餘判讀都沒有產生新議題。

### 4.5 OTHER

| 條件 | 次數 | 內容 |
|---|---|---|
| A 自我檢核 | 6 | 核心判準引用不貼切（UR11、UR12）；覆蓋記為 full，卻與 DR 宣告的需求滿足或 DR 的行為不一致（UR03、UR12；UR01，停止時仍開啟）；UR11 覆蓋缺口 |
| B1 QC | 2 | DR02：機台旁顯示剩餘時間沒有限制可見對象，與反證 E10 及 DR08 衝突，屬隱私。<br>roof DR07~DR08：衝突強度與嚴重度的套用不一致，涉隱私。 |

- 依 v3 的 OTHER 限制（D-17 (a)），OTHER 仍被用來回報核心、覆蓋與隱私方面的問題。
- 在 A，OTHER 歸 T6，不阻擋。
- 在 B1，`SEMANTIC_QC_OTHER` 是可豁免議題，照實保留，開啟中。

### 4.6 全流程

| | A | B1 |
|---|---|---|
| 到達的步驟 | 第一階段通過；Step 5 只匯出；第二階段停止 | G1 通過；Step 5 完成；G2 暫停 |
| 強制覆核等待 | 7 項 pending，沒有模擬 | 7 項 pending（G4 才處理），沒有模擬 |
| 發布狀態 | `partial`，不可發布名次 | `in_progress` |
| X05 與網站 | 一次接受 | 沒有 X05 |

**沒有到達：** Step 10、SOC 評估、三種排序與聯合排序、完整品質屋。
- 原因都是依規則停止，或停在人方必要決定。
- 沒有強行推進，也沒有模擬任何必要的人方確認。

### 4.7 不變項

- **案例：** `SYN_R3_LAUNDRY_RCC4`
  - 檔案 sha256 `5c88c47a…`，run 的輸入雜湊 `29cdb61b…`，A 與 B1 相同；
  - 判準清單 CC01～CC05 的記憶雜湊 `973be874…`，A 與 B1 相同；
  - 證據雜湊 `871754a7…`，A 與 B1 相同；
  - 計分設定 `c2edfc6a…`，A 與 B1 相同。
- **規則與設定：** A 與 B1 的 `r3_ruleset` 都是 v3，`evaluation_mode` 都是 DEVELOPMENT。
- **工作階段：** 4 個驅動工作階段（A 1 個、B1 3 個），工具守門拒絕 0 次，權限拒絕 0 次。
- **快照：** 兩個快照的 7 項檢查都是 exit 0，verify-run 為 ok、沒有問題。

---

## 5. 缺陷與工具修改

**引擎缺陷：** 沒有發現可重現的實作缺陷，也沒有新增治理規則。

前面提到的三件事都是核定規則本來的範圍，列出來供研究者參考：
- `prior_claim` 不涵蓋「部分支持」（第 4.4 節）；
- `coverage_effect` 只涵蓋核心需求（第 4.4 節）；
- `R3_COVERAGE_CORE_PARTIAL` 在 A 與 B1 處理方式不同（第 4.3 節）。

**工具修改（只為操作，不影響規則與 run 的內容）：**
1. `build15_engine_0.29.0_v3_rcc4/web/web_step.py` 新增 `--engine-root`：網站往返改用套件自帶的引擎，與其他人方步驟一致。
2. `tools/r3_semantic_person.py` 的 `export` 新增 `--diagnostic`：把引擎既有的診斷選項傳下去，產生 B1 標示 `IN_PROGRESS` 的副本。

---

## 6. 目前等待研究者的事（只列選項，不代為決定）

**B1 停在 G2：** 請求 `REQ-G2-20261203T075322-c922cb`，可以選擇：
1. 7 項 C-10c 逐假設確認，只有具名人員能做：每項確認 safeguard 是否足夠、殘餘風險是否可接受、DR 是否仍有意義且可評分。答「否」，該假設就改列第 4 類。
2. 7 項 QC 證據忠實發現，可以研究者轉達的方式要求受控修訂，或以其他方式處理。
3. 也可以停止 B1，比照 build13～build14 的終止方式。

**強制覆核：** A 與 B1 各有 7 項（隱私、無障礙、安全）。B1 若到達 G4，需要真人覆核，不會以模擬代做。

**A：** 已結束，不重跑。

---

## 7. 證據位置

**證據資料夾：** `pilot_testing/R3_C_SEMANTIC_LIVE_20261130/build15_engine_0.29.0_v3_rcc4/`

| 項目 | 位置 |
|---|---|
| 狀態與建置紀錄 | `STATE.json`、`BUILD_RECORD.json` |
| 人方動作（每一步的指令、輸出與釋放租約） | `person_side/ACTIONS.jsonl` |
| A 的匯出 | `person_side/A_export/` |
| B1 的診斷副本 | `person_side/B1_export_IN_PROGRESS/` |
| 網站紀錄 | `web/`：`A_X05_website.json`、`B1_step5_website.json`、`B1_step5_X02_website_…json` |
| 觀察資料 | `analysis/A_observations.json`、`analysis/B1_observations.json`（由 `analysis/b15_observe.py` 從 run 的副本產生） |
| 快照 | `snapshots/A_A_END_d04_budget_stage2/`、`snapshots/B1_B1_G2_paused_C10c_QC/` |
| 驅動工作階段 | `sessions/` |

**run 本身：**
- A：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261203T065915Z-2698/A_Single_LLM/runs/SYN_R3_LAUNDRY_RCC4/A/RUN-20261203T065926-969fc9`
- B1：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261203T065915Z-2698/B_SMPF_MAS/runs/SYN_R3_LAUNDRY_RCC4/B1/RUN-20261203T072920-0bd9d0`

# R3 build12 系列報告：研究者核心判準登錄後的 v1 實跑（D-19～D-21）

2026-12-02｜DEVELOPMENT｜`allow_formal_run=false`｜候選規則 `R3-CANDIDATE-RULES-v1`（未凍結）｜引擎 0.26.1 → 0.26.2｜分支 `dev/r3-integration`（未推送，main 未動）

依據：RD-R3-GOV-D19-21-20261202（「D-19、D-20、D-21 照建議」）、RD-R3-CORECRIT-20261202（研究者登錄的核心判準）。接續 `docs/R3_GOVERNANCE_IMPL_REPORT_C8_C11_20261202.md`。

---

## 1. 結論摘要

1. **研究者登錄的判準解決了第一階段的核心判定問題。**
   - E03「得知衣物被他人移動」那則需求：在 build9～11（模擬判準）中三種結果都出現過；在 build12 系列的 4 個有效 run 中，全部判為 CC04 核心。
   - 判不出核心的 UR 只剩 1 個：build12b A 的 E05 對 CC03。
2. **v1 的 C-10 第一次在真實代理輸出上運作，build12c 的 A、B1 都進到第二階段。**
   - A：
     - 自我修訂後填了 5 個傷害假設和 safeguard；
     - 引擎判出 DR09 第 4 類阻擋；
     - A 自己把 DR03 的一個假設誠實記為第 4 類，再改成較窄的設計；
     - 引擎把這次改類記為 `R3_SELF_RECLASSIFY`，必須由人確認。
   - B1：G2 第一次檢核就把 5 個帶強制標籤 DR 的第 3 類假設交給具名人員逐項確認（C-10c）。依原則不模擬，B1 暫停在 G2。
3. **本系列發現並修正兩個問題，都是開發端的錯，不是代理行為：**
   - **build12 作廢（設定失誤）：** 我在案例檔寫入 8 位數日期，觸發個資外送防護，代理沒收到輸入。已加建套件預檢。
   - **build12b 的 B1 第二階段作廢（引擎缺陷）：** v1 的封包 schema 不准填 safeguard 等欄位，C-10 被架空。引擎 0.26.2 已修正並加測試；舊版（v0）的封包 schema 完全不變。
4. **C-9（限制）與 C-11（裁決）仍未在實跑中出現。** 要看到它們，需要先由具名人員處理 build12c B1 的 C-10c 確認（D-23）。
5. **D-19 有了新證據：** 4 個有效的 A run 中，有 1 個（build12b）被 v1 的 2 輪上限停在 v0 會繼續的地方。
6. 需要研究者決定的事項見第 7 節：新增 D-22、D-23，並請重新評估 D-19。

---

## 2. 執行經過

| 順序 | 事件 | 提交 |
|---|---|---|
| 1 | 登記 D-19～D-21；寫核心判準登錄單（開發端不代擬） | `93a2cdb` |
| 2 | 研究者作答：CC01～CC03 保留，CC04 加「包括衣物被他人移動後找到它」，不新增。新案例版本 `SYN_R3_LAUNDRY_RCC`；建套件前先提交 build12 原則與種子（A 5831／5832、B1 5821／5822） | `5605c46` |
| 3 | build12 建套件，跑 A → **作廢**（第 3 節） | `b8f690c`、`422287d` |
| 4 | 修正案例標示、加預檢；建套件前提交 build12b 補充登記 → 建 build12b，跑 A、B1 → **B1 第二階段作廢**（第 4 節） | `422287d`、`2105d64`、`f1b2300` |
| 5 | 引擎 0.26.2；建套件前提交 build12c 補充登記 → 建 build12c，跑 A、B1（第 5 節） | `057bbf2`、`f1b2300`、`15b54e6`、`9d9090f` |

每次重建都在建套件之前提交補充登記，說明理由。原則與種子一條都沒改；作廢的 run 都沒用到種子。作廢的 run 與快照全部保留，不刪、不改。

---

## 3. build12：作廢（設定失誤）

- **原因：**
  - 案例檔的 `registered_by` 寫了「RD-R3-CORECRIT-20261202」。
  - 引擎的個資外送防護（`smpf_mas/evidence.py`，`long_digit_sequence`：8 位以上連續數字）會擋下整個封包。
- **後果：**
  - A 的 `structure_needs` 和兩次 `self_revise_needs` 封包在送出前就被擋下，第一階段輸出是空的 abstain。
  - A 最後以 `d04_budget` 停止。這個停止只反映我的設定失誤。
- **處理：**
  - B1 沒有跑。
  - 案例檔只改兩處標示文字，判準一字不變。
  - `tools/r3_semantic_live.py setup` 新增預檢：案例檔符合防護樣式就拒絕建置。已用舊檔驗證會被拒。
- 說明檔：`pilot_testing/R3_C_SEMANTIC_LIVE_20261130/build12_engine_0.26.1_v1_rcc/VOID_NOTE.md`

---

## 4. build12b：A 有效；B1 第二階段作廢（引擎缺陷）

**A（`RUN-20261202T081138-643158`）：有效。**
- 第一階段第 2 輪以 `d04_budget` 停止。未解議題是 UR04（E05「提醒太多我會直接把通知關掉」）是否符合 CC03，判不出。
- 用 v0 的 D04 重算，第 2 輪會**繼續**（未解議題從 3 項減為 2 項，算有進展）。

**B1（`RUN-20261202T081856-e0300a`）：**
- G1 第一次檢核就交人，16 項全部可豁免，依原則模擬 `accept`。核心判定全部引用登錄判準，沒有判不出。
- 第二階段作廢：
  - `stage2_output` schema 把 `r3_assumptions` 的五個物件（`harm_if_wrong`、`safeguard`、`residual_risk`、`requirement_effect`、`validation_plan`）只宣告成 `["object","null"]`，沒有列出欄位；
  - 封包轉換 `_sanitize` 又把物件替代型別封閉成「不得有任何欄位」；
  - 轉譯代理因此只能填 null。13 個假設全部沒有傷害紀錄，自估第 3 類（代理在 `_meta` 照實說明了原因）。
  - 若繼續到 G2，有隱私或安全風險的假設會在沒有 safeguard 的情況下被算成第 3 類，削弱研究者要求不得削弱的檢查。
- 處理：B1 停在 Step 5 等待，沒有共識匯入，也沒有任何決定。
- 說明檔：`build12b_engine_0.26.1_v1_rcc/PARTIAL_VOID_NOTE.md`

**引擎 0.26.2：**
- schema 列出五個物件的欄位；`_sanitize` 把 `properties` 放到 object 替代型別上。
- 新測試：所有任務、所有規則版本的封包 schema 不得含無法填寫的封閉物件；五個物件必須帶引擎檢查會讀的欄位。
- 66 個任務與版本組合的封包 schema 中，只有 v1 的 3 個第二階段 schema 改變，其餘 63 個雜湊完全相同。
- 全套測試 1322 項通過，5 項略過。

---

## 5. build12c 結果（引擎 0.26.2，`ISO-DEV-20261202T083110Z-4d75`，輸入雜湊 `3e033d98…`）

| | A（`RUN-20261202T083114-134667`） | B1（`RUN-20261202T085404-669925`） |
|---|---|---|
| 第一階段 | 自我修訂 1 輪後通過（T01） | G1：自動退回 1 輪後交人；16 項全部可豁免 → 模擬 `accept` |
| Step 5 | （A 未到） | 模擬共識（種子 5821），11 項匯入 |
| 第二階段 | 自我修訂 2 輪後 `d04_budget` 停止；R10：partial（保留第一階段的合法結果） | G2 第一次檢核即交人（沒有自動退回）；5 個 C-10c 具名確認 → 依原則模擬 `pause` |
| v0 D04 重算 | 同一輪停止（T02） | — |
| 假設紀錄（最後一版） | 11 個 DR、18 個假設、5 個帶傷害與 safeguard | 11 個 DR、11 個假設、2 個帶傷害與 safeguard |
| 第 4 類 | DR09（A1：need_response，第 1～3 版都未解） | 無 |
| C-10 其他 | DR03 `R3_SELF_RECLASSIFY`（見 6.2）；6 個 DR 的第 3 類假設交強制覆核（A 的設計） | `R3_TAGGED_ASSUMPTION_CONFIRM`：DR04、DR07、DR08、DR09、DR10 |
| R06 | UR03（核心）部分覆蓋，升級；UR05、UR08、UR09、UR10 部分覆蓋，保留 | UR04（核心）部分覆蓋 |
| R08 | 只有低衝突 | 沒有高衝突（請求不提供 `adjudicate_conflict`） |
| verify-run | ok | ok |
| 守門／權限拒絕 | 0／0 | 0／0 |

封包：
- A、B1 每個封包都標 `+GOV1`；兩邊都沒有 `researcher_constraints`（本系列沒有記錄任何限制）。
- B1 的 G2 語意 QC 封包帶 `inputs.r3_governance_v1`，其中有 2 個傷害假設。
- 發布紀錄的正式資格理由寫「R3-CANDIDATE-RULES-v1 not frozen」，0.26.1 的標籤修正在實跑中確認生效。

---

## 6. 觀察（對照事前登記的標準 1～7）

### 6.1 封包（標準 1）✔
符合：A 永遠沒有限制輸入；B1 沒有限制，所以也沒有限制輸入。

### 6.2 C-10（標準 2）：第一次有真實輸出

**引擎判出真正的第 4 類。** A 的 DR09（門與台階改動）有一個 `need_response` 假設：P04 本人沒有談到台階，需求是研究者觀察 E09 推論出來的。這個假設連續三版都是第 4 類，A 停止時仍未解。

**誠實記錄，然後改設計。** A 的 DR03（偵測衣物被移出並通知本人）：
- 第 2 版：A 自己把假設記為第 4 類，理由是「不用攝影機或個人辨識就停用功能，停用後 DR 失去意義，需求滿足為 none」。
- 第 3 版：改成較窄的有條件設計：只處理不含影像與身分的事件訊號，精確偵測需要個資時，降為只通知機門被開啟。原假設拆成 A1（技術可行性，沒有傷害）與 A2（隱私傷害）；A2 通過所有確定性 safeguard 檢查；UR03 改記為部分覆蓋。
- 這正是規則提示的出路（較窄或有條件的設計），A 在修訂紀錄中也說明了是新設計，不是只改標籤。但引擎只看到第 4 類變第 3 類，記為 `R3_SELF_RECLASSIFY`，需要人確認。A 沒有人，這個議題無法解除。**見 D-22。**

**確定性檢查與語意 QC 分工的實例。** B1 的 DR09（個人紀錄不傳到他人畫面）：
- 確定性檢查判為第 3 類：safeguard 欄位齊全，沒有宣告依賴被保護的假設。
- 語意 QC 判為 `SAFEGUARD_INADEQUATE`：safeguard 就是同一個存取區隔，區隔失敗時沒有後備機制；殘餘風險只列 low，沒有把 DR01 機器狀態可能透露住戶規律算進去。
- DR10 被判為 `SAFEGUARD_UNCLEAR`：safeguard 只是重述假設。
- 兩項都和 C-10c 確認放在同一個請求裡，交具名人員判斷。這符合規格的設計：「只填了 safeguard 欄位不算通過」，最後由人判斷。確定性檢查只看得到宣告出來的依賴，看不出「換句話說的同一機制」；目前由 QC 與 C-10c 補上，不另加規則。

**隱私假設沒有一律歸第 3 類（研究者的要求）。**
- A 的第 4 類：DR09（需求回應）；DR03 第 2 版（safeguard 使 DR 失去意義）。
- 傷害假設中有隱私類別的，A 與 B1 都另外交強制覆核（A）或 C-10c（B1），沒有因為是第 3 類就放行。

### 6.3 C-8（標準 3）
- **B1：** G1 自動退回 1 輪（視窗上限 2）；G2 起始版即交人，沒有自動退回。S1／S2 沒有觸發，預算沒有用盡。
- **A 的停止點（v1 對照 v0）：**

  | A run | v1 停止 | v0 D04 重算 |
  |---|---|---|
  | build11 A | 第一階段第 2 輪，預算 | 同一輪，T02 |
  | build12b A | 第一階段第 2 輪，預算 | **會繼續**（有進展） |
  | build12c A | 第二階段第 2 輪，預算 | 同一輪，T02 |

  build12b A 若繼續，下一輪能否解決 UR04 無法得知（判不出的原因是證據不足，需要研究者釐清）。**見 D-19 重新評估。**

### 6.4 C-9、C-11（標準 4、5）：未出現
- B1 沒有出現 `R3_SELF_RECLASSIFY`，所以沒有附模擬限制。
- 沒有 R08 高衝突，所以沒有裁決。
- B1 停在 C-10c 確認；要觀察 C-9、C-11，需要具名人員先處理這個請求（D-23）。

### 6.5 不變項（標準 6）✔
- 輸入雜湊：build12b 與 build12c 相同（`3e033d98…`）。
- verify-run 全部 ok；守門與權限拒絕全部為 0。
- 三組套件都從已提交的乾淨程式碼建置。

### 6.6 核心判定（標準 7，新增）

| run | 判不出的 UR | E03「衣物被移動」那則需求 |
|---|---|---|
| build12b A | UR04（E05 對 CC03） | UR05：核心（CC04） |
| build12b B1 | 無 | UR03：核心（CC04） |
| build12c A | 無 | UR03：核心（CC04） |
| build12c B1 | 無 | UR04：核心（CC04） |

**副作用：** 4 個 run 中有 2 個（build12b A、build12c B1）把 CC04 的用語「找到自己的衣物」寫進了需求文字。build12c B1 的語意 QC 指出：E03 只說「也想知道」，「找到」超出證據。判準文字可能被代理當成需求內容引用，這點只記錄，不改判準（判準是研究者的決定）。

---

## 7. 需要研究者決定的事項

| 編號 | 事項 | 選項 | 開發端建議 |
|---|---|---|---|
| D-14（未決） | 附錄 B 定稿與 Q-B1～Q-B6 | — | 由研究者決定 |
| D-17（待審） | 代理規則改寫稿 `smpf_mas/prompts/rules_r3_gov_v1.md` | 核准／修改 | 審閱後才凍結 v1 |
| D-18（未決） | build9、build10 開啟中的 G2 請求 | 維持暫停／決定 | 由研究者決定 |
| **D-19（請重新評估）** | 已決定維持 A 每階段最多 2 輪。新證據：4 個有效 A run 中有 1 個（build12b）停在 v0 會繼續的地方 | (a) 維持；(b) A 改為每階段 6 輪，以 S1、S3 為主要停止條件 | 樣本只有 4 個，仍建議 (a)；報告 A／B1 差異時把這點列為解釋因素。若研究者重視 A 的完成率，(b) 也合理 |
| **D-22（新）** | 退回後第 4 類 → 第 3 類，即使伴隨實質設計變更（C-8 的 D 類）且新假設通過所有確定性檢查，仍一律記為 `R3_SELF_RECLASSIFY` 並需人確認；A 因此永遠無法通過（build12c A 的 DR03） | (a) 維持：一律需人確認；(b) 有 D 類設計變更且新假設通過檢查時，改為資訊，第 3 類傷害假設照樣交 C-10c（B1）或強制覆核（A） | (a)。(b) 雖然不削弱強制覆核，但放寬了自動路徑上的阻擋，屬於規則實質變更，需要新規則版本與研究者核准 |
| **D-23（新）** | build12c B1 開啟中的 G2 請求 `REQ-G2-20261202T090544-ea4613`：5 個 C-10c 具名逐假設確認 | (a) 研究者或指定審查者逐項確認（`assumption_confirmations`，可回答「否」）；(b) 維持暫停 | 由研究者決定。不處理的話，C-9、C-11 無法在實跑中觀察 |

其他照舊：DEVELOPMENT、`allow_formal_run=false`；QFD、SOC、量尺、公式、權重、排序政策沒有改；沒有推送。

---

## 8. 檔案

- 證據資料夾（`pilot_testing/R3_C_SEMANTIC_LIVE_20261130/`）：
  - `build12_preregistration_20261202/`：原則、授權原文、build12b／12c 補充登記
  - `build12_engine_0.26.1_v1_rcc/`：作廢
  - `build12b_engine_0.26.1_v1_rcc/`：A 有效，B1 第二階段作廢
  - `build12c_engine_0.26.2_v1_rcc/`
  - 各資料夾含 `BUILD_RECORD.json`、`STATE.json`、`sessions/`、`snapshots/`、`person_side/ACTIONS.jsonl`
- 案例：`tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC.json`
- 登錄單：`docs/R3_CORE_CRITERIA_REGISTRATION_SYN_R3_LAUNDRY_20261202.md`
- 研究者回覆原文：`pilot_testing/R3_C_SEMANTIC_LIVE_20261130/researcher_g2_revision_20261202/proposal_c8_c10/`
  - `D19_D21_REPLY_VERBATIM_20261202.txt`
  - `D20_CORE_CRITERIA_ANSWERS_VERBATIM_20261202.txt`
- 決定登記：`docs/DECISION_REGISTER_SUPPLEMENT.md`（RD-R3-GOV-D19-21-20261202、RD-R3-CORECRIT-20261202）
- 隔離套件（本機）：`/Users/adat/SMPF_R3_ISOLATION_DEV/ISO-DEV-20261202T080804Z-fa8c/`、`…T081127Z-dcba/`、`…T083110Z-4d75/`

---

## 追記（2026-12-03）：開發案例限制——CC04 的語意歧義（研究者 S-4 (a)，RD-R3-B12C-S-20261203）

研究者指示：「Record the semantic ambiguity of CC04 as a development-case limitation. Do not modify the current sealed case input.」

- **限制內容：**
  - 登錄判準時，Q-C2 問的是「**得知**自己的衣物被他人移動」這類需求是否屬 CC04，研究者答「在範圍內」；
  - 登錄的 CC04 文字採用示意文字「……包括衣物被他人移動後**找到它**」；
  - 代理只看得到登錄文字。
- **在本案的影響：**
  - UR04 依 E03 改正為「……能得知此事」之後，代理依文字判不出它是否為核心；
  - 修正前判為核心，依據的是混入 UR 文字的「找到」。
- **本 run 的處理：**
  - 研究者以 S-1 釐清：「being informed that one's laundry has been removed or relocated by another person falls within the scope of CC04 as a core informational requirement associated with the laundry retrieval task」，並指定這是研究者定義的分類判準，不是實證證據；
  - 這段釐清以退回理由的形式只交給 B1；A 已停止，沒有收到，記為 A／B1 差異。
- **不改：**
  - 密封的案例輸入 `tests/fixtures/r3_semantic/SYN_R3_LAUNDRY_RCC.json`（輸入雜湊 3e033d98…）；
  - build12c 的兩個套件。
- **之後：** 下一個案例版本由研究者重寫 CC04，把 S-1 的釐清併入登錄判準（見 `docs/R3_CANDIDATE_RULES_V2_PLAN_20261203.md` V2-8、10.1）。build12 系列的結果解讀時要附上這項限制。

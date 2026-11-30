# R2 pilot 根因分析與修正（TEST_G_INTERVIEW15，開發分支 `dev/rootcause-testg15-20261123`）

性質：DEVELOPMENT。基底 commit 9445373（凍結的 pilot 快照，未被修改）。引擎標記 0.11.4。工程變更編號 `ENG-RC-*` 是**工程變更編號，不是研究者決議**（`RD-*` 保留給研究者）。
證據來源：R2 pilot `DEVPILOT-TESTG15-AB1B2-V0113-20261123-R2` 的記憶庫、Execution Log 與 Gate 報告，只讀；未覆寫任何 R2 輸出，未重跑 pilot。

## 1. 五部分進度表

| 項目 | 根因 | 實際修正 | 回歸測試證據 | 剩餘限制 | 狀態 |
|---|---|---|---|---|---|
| 1. A 單一 LLM | **設計上的基線限制，不是實作缺陷。** `importance.py` 與 `baseline.py` 明文規定：A 沒有審查者，只採用 `valid` 的 k 候選，`needs_review`／`abstain`／`invalid` 永遠不轉成分數（OD-25／OD-28）。A 的代理把 10／19（53%）的 k 標為 `needs_review`，理由是證據薄、單一受訪者、偏好衝突或屬推論，所以 QFD 計算依規定失敗。既有測試 `test_needs_review_candidate_is_flagged_and_still_needs_a_person` 已把這個行為寫成規格。缺的只有「失敗紀錄沒說明原因」。 | `ENG-RC-DIAG`：失敗紀錄（log 事件 `importance_missing_detail` 與錯誤訊息）列出每個缺 k 的候選狀態與代理自己的說明，**不含分數**；行為完全不變，沒有填補、接受或預設。 | `tests/test_rc_baseline_diagnostics.py`（3 項）：失敗仍然發生、`h` 為 null、紀錄含狀態與說明、不含 score、無旗標時不產生紀錄 | 誠實標示不確定的 A 會失敗，而不標示的會通過：有「鼓勵少標不確定」的誘因。是否改變屬方法論，見 §4 P1 | 診斷完成；方法決定待研究者 |
| 2. B1 | 見 §2：G1 的 15 項與 G2 的 7 項證據支持發現，**沒有任何一項被修正**（每個閘門 QC 審過的輸出版本＝最後核准版本，全部被模擬 `accept` 豁免）。另有三個實作缺陷：重複證據膨脹支持、G1 退回時重派不相關的代理、輸出語言不穩。 | `ENG-RC-RETRY`、`ENG-RC-EVIDENCE`、`ENG-RC-LANG`（細節 §3） | `test_rc_retry_reuse`（9）、`test_rc_evidence_repeats`（7）、`test_rc_language`（9） | 語意類發現（見 §2）本質上需要 LLM 判斷，只能提早提示，不能機械判斷 | 實作缺陷已修；語意品質待真實審查 |
| 3. B2 | 與 B1 相同機制；B2 的 20 項 G1 與 12 項 G2 發現同樣全被豁免。B2 重試一次是因為證據稽核與 UR 引用不一致（`EVIDENCE_AUDIT_INCONSISTENT`）。**B2 與 B1 只差補充記憶查詢**：本次所有變更沒有任何依 condition 或記憶開關分支，兩者走同一程式。 | 同上（共用核心） | 全套 948 項＋新測試；`git diff` 無 condition／ablation 分支；消融完整性檢查維持 pass | 單次執行差異（UR 31 對 20）仍不能歸因於記憶消融，需要多個 replicate | 已驗證 |
| 4. 分析品質與證據驗證 | 見 §2–§3。形式追溯（ID 存在、引號逐字）已由確定性檢查擔保；缺口在「語意支持」與「重複證據膨脹」。SOC：意義感錨點未核定，導致跨執行不穩定（見 §5）。 | `ENG-RC-EVIDENCE`（G1 前即顯示 UR 的獨立陳述數）；`ENG-RC-LANG`；`ENG-RC-LABEL`（案例描述） | 同上，另 `test_rc_descriptor_corrections`（11）、`test_rc_development_labels`（4） | SOC 與語意支持仍需研究者規則（§4） | 部分完成 |
| 5. 比較與穩定性 | n=1 下，UR 數 A=19／B1=31／B2=20。B1 前三次 stage1 為中文，最後一次因英文修訂備註變成英文（`ENG-RC-LANG` 的根因）。每次 G1 退回都重派情境分析，B1 共 4 次（`ENG-RC-RETRY`）。 | 同上；pilot 報告新增「模擬值標示」表（模擬決策、模擬 SOC 格與訪談證據分開） | 重放 R2 實際資料：情境分析派發 3→1（相同條件）；語言檢查只抓到 B1 第 4 次（31/31）而不誤報 A、B2 與其他嘗試 | 穩定性需 ≥2 個 replicate 才能量測 | 工具已就緒 |

## 2. QC 發現有沒有被修正？（B1／B2）

| 閘門 | QC 審查的輸出版本 | 核准版本 | 輸出在 QC 後被改動？ | 被豁免的 issue |
|---|---|---|---|---|
| B1 G1（15 項發現） | stage1/needs@v4 | v4 | 否 | 48 |
| B1 G2（14 項，其中證據不支持 7） | stage2/requirements@v2 | v2 | 否 | 88 |
| B1 G3（7 項） | stage3/soc@v2 | v2 | 否 | 33 |
| B2 G1（20 項） | stage1/needs@v2 | v2 | 否 | 43 |
| B2 G2（23 項，其中證據不支持 12） | stage2/requirements@v1 | v1 | 否 | 102 |
| B2 G3（24 項） | stage3/soc@v1 | v1 | 否 | 45 |

結論：**全部發現都是被模擬 `accept` 豁免，不是被修正。** 引擎設計本來就是「QC 只建議，人決定」，修正路徑是人工的「目標式修訂」（`request_revision` 加每個 UR 的處置）；R2 的模擬審查者選了整批豁免以走完流程。所以這 15＋7、20＋12 項問題**仍然存在於 R2 的核准輸出中**，不能當成已解決。

按發現類型與可否在 Gate 前確定性偵測（以 R2 資料實測）：

| 類型 | B1 例 | 能否確定性偵測 | 處理 |
|---|---|---|---|
| 支持說明引用不陳述該需求的證據（EVIDENCE_DOES_NOT_SUPPORT） | UR01/12/13/16/21 | 否（需語意判斷） | 保留給語意 QC |
| 複合需求（COMPOUND_NEED） | UR05/17/25 | 部分：B1 的 UR17、UR25 的子面向混有「直接＋推論」，與 QC 吻合；但 B2 的 7 項只有 2 項符合 | 提案 P4，不實作 |
| 推論當成使用者語句／無支持需求 | UR10/UR15/UR20 | 部分：UR10 的證據中 10 則引用只有 4 則獨立陳述（2 位受訪者），**已實作** | `ENG-RC-EVIDENCE` |
| 方案當需求（SOLUTION_AS_NEED） | B2 UR10/UR16 | 否 | 保留給語意 QC |
| 心理支持訊號只被功能型 UR 承接 | UR24/UR30 | 可偵測但雜訊大（B1 有 29 項、B2 為 0） | 提案 P3，不實作 |
| 分類理由前後不一致 | UR03/UR29 | 否 | 保留給語意 QC |
| 關係格／roof 證據不支持（G2） | B1 7／B2 12 | 否（`RELATION_EVIDENCE_OFF_CHAIN` 已確定性涵蓋「證據不在鏈上」） | 保留給語意 QC |

## 3. 確認的實作缺陷與修正

### ENG-RC-RETRY：G1 退回時重派不相關的代理
- 根因：`workflow.py` 的 G1 退回把 phase 設回 stage1，`_run_stage` 會重跑 `[ContextAnalyst, NeedStructurer]` 兩個代理，不管問題出在哪一個。B1 因此派了 4 次情境分析（約 400k token），而且**第 3 次重跑生出新的假引用**，造成不可豁免的 `QUOTE_NOT_IN_EVIDENCE`，G1 因此無法 `accept`，迫使模擬人工退回再重做。
- 修正：協調者只依 **Gate 報告**判斷：沒有任何開啟中的 return 問題屬於情境分析（subject `stage1/context_analysis`）時，只重派需求結構化。品質檢查器現在把情境輸出上的引號問題標成 `stage1/context_analysis`（原本是泛稱的 `output`）。不碰代理權限（context_analyst 本來就不能讀自己的輸出）、不讀不改領域內容；人工的「完整修訂」仍重跑整個階段。
- 驗證：相同條件下派發次數 context_analysis **3→1**、structure_needs 3→3（`count_calls` 對原版 9445373 與修正版直接量測）；重放 R2 真實情境輸出：只有 B1 v3 有不可驗證引號，新檢查器正確歸給情境分析（此時兩者都重跑）。

### ENG-RC-EVIDENCE：同一受訪者逐字重複的證據膨脹支持
- 根因：資料有 5 位受訪者各 4 則逐字相同的句子（20 則）；引擎在任何地方都把它們當獨立證據。B1 的 UR10 引用 10 則其實是 4 則獨立陳述、2 位受訪者；A 的 UR07 83→80；B2 的 UR13 96→93。
- 修正：`evidence.support_profile`（同受訪者、正規化後文字相同＝1 則陳述；沒有受訪者資訊或沒有文字時不折疊）；G1 對每個含重複的 UR 加一個 **info** 問題 `UR_SUPPORT_REPEATED_TEXT`（已登記到權限表），顯示引用數、獨立陳述數、受訪者數。**描述性，沒有門檻，不刪任何引用，不影響通過與否。**
- 驗證：在 R2 真實資料上抓到 B1 UR10（10→4，2 位）等 4 個 UR，正好是 QC 事後才指出的案例。

### ENG-RC-LANG：輸出語言不穩
- 根因：沒有任何語言規則；B1 第 4 次需求結構化收到我寫的英文修訂備註，31 個 UR 全部變英文（前三次是中文）。
- 修正：`prompts/common.md` 新增規則 9（自由文字用證據的語言，即使備註、指示或審查者用別種語言）；G1 新增確定性檢查 `OUTPUT_LANGUAGE_DIFFERS`（escalate、可豁免，**不退回**）：證據以中日韓文為主而多數 UR 文字不是時才觸發。提示詞版本標籤是文字雜湊，會自動變動，label 家族 `@v3` 不變。
- 驗證：R2 資料只有 B1 第 4 次被抓（31/31），A、B2 與其他嘗試都不誤報。

### ENG-RC-DIAG：A 失敗原因看不到（見 §1 第 1 列）

### ENG-RC-LABEL：作用中的案例描述仍寫「虛構」
- 根因：確認過的匯入檔仍把真實資料寫成「TEST ONLY 模擬訪談演練」「（虛構）」。進到代理的只有 `case_title` 與情境 `environment`，R2 的每個情境分析代理都因此把它列為風險。直接改檔會讓匯入清單與研究者的確認紀錄（綁檔案雜湊）失效，重新匯入需要受限制的原始表單。
- 修正：新增**受登記、綁定檔案 SHA-256 與決議編號**的描述更正層（`configs/case_descriptor_corrections.v1.json`、`smpf_mas/case_descriptors.py`）。只能覆蓋 `title` 與各情境的 `environment`；證據、授權、ID、case_type 都碰不到，登記項若寫了別的欄位就拒絕；檔案內容只要差一個位元組就不套用。原文字記進 `load_notes`（進 case_meta 與 run 紀錄）。`data/intake/` 內所有歷史檔案與確認紀錄**原封不動**。新標籤：「Authentic course-based interview-derived data, organized and synthesized by the researcher.」，依據研究者決議 RD-PROVENANCE-TESTG15-20261123。
- 影響：TEST_G 的輸入雜湊會變（`84db8d0d…`→`bb2ca87e…`），因為描述是輸入的一部分；R2 的舊雜湊代表舊描述，是正確的歷史紀錄。
- 另：pilot 報告新增「模擬值標示」表（模擬決策、模擬 SOC 格），與訪談證據分開；舊快照無此紀錄時顯示「—」。

## 4. 需要研究者核准的方法論問題（不實作）

- **P1 條件 A 的 k**：A 的失敗是設計決定，改動是公平性規則。選項：(a) 維持現狀（A 失敗就是結果）；(b) A 採用 `needs_review` 候選並標示 `ai_candidate_unreviewed_flagged`，同時在報告列出受影響的 UR；(c) 要求 A 的代理在無法確定時改標 `abstain` 而不是 `needs_review`。建議 (a)＋報告「A 的失敗率」，因為 (b)(c) 會改變基線定義。
- **P2 SOC 意義感的操作定義與棄權分類**（見 §5）。建議：(1) 專案限制型與純跨功能規則的 DR 不做 SOC，改記為 `not_applicable`（目前三構面全棄權，卻因不可豁免而逼出模擬填補）；(2) 把意義感「連結」操作化：是只算受訪者對該 DR 機制陳述的目標／價值，還是允許經主要 UR 的目標推到 DR；(3) 先核定 4、6 兩檔的逐分錨點（SOP 目前只有候選詞）。
- **P3 心理支持訊號的承接標準**：訊號項目被功能型 UR 引用算不算「已承接」。現行檢查算已承接；QC 認為不算。建議先做 info 層的覆蓋指標，再由研究者決定是否升級為 escalate（B1 有 29 項，會製造大量人工審查）。
- **P4 子面向混有直接與推論支持的 UR**：是否升級為 escalate 提示拆分。對 B1 精確，對 B2 召回低。
- **P5 重複證據的封包提示**：在代理輸入加 `repeated_text_groups`，讓代理一開始就只算一次。這會改變 A、B 的輸入，需要你核准後同時套用。
- **P6 「免費」之類的成本／限制是否進 UR／DR**：兩個 B 都把它建成 UR 與 DR，再因無法 SOC 評估而卡住 G3。建議列為專案限制，不進 QFD 排序。
- **P7 模擬審查者的處置方式**：R2 的模擬決定整批豁免 QC 發現，所以 QC 品質訊號沒被測到。建議下一次開發試行對 G1/G2 至少走一次「目標式修訂」，才能驗證 QC→修正→再檢查的迴圈。

## 5. SOC 評估（不穩定與棄權）

資料（R2，同一份 SOP 與同樣的封包規則）：

| 輸出 | DR | 空格 | 意義感有評分 | 有評分者的分布 |
|---|---|---|---|---|
| B1 第 1 次 | 25 | 7（9%） | 22/25（88%） | 4:13、5:7、6:2 |
| B1 第 2 次（我要求重評後） | 25 | 12（16%） | 17/25（68%） | 4:7、5:8、6:2 |
| B2 | 21 | 17（27%） | 7/21（33%） | 3:1、4:4、5:1、6:1 |

- **有效棄權**：專案限制 DR（B1 的 DR07、B2 的 DR21）三構面一致全棄權（`evaluation_limitation`）；B2 的 DR11（共用呈現規則）意義感同樣。這些是 DR 的性質造成，不是證據不足。
- **不一致或不恰當的棄權**：G3 QC 指出 B1 的 DR11 意義感（S10-0020 陳述了目標，卻被棄權）與 DR22 的診斷碼誤標；B2 的 DR17 意義感（S07-0017/0021 可能足以評分）與 DR21 管理性。B1 的 DR05／DR03 用同一份證據卻一個評分一個棄權。
- **根因**：規則已有「證據量不是評分」「同理由同評分」「同證據同處理」，但三個構面的逐分錨點沒有核定，意義感又定義成「連結受訪者明確表述的目標、價值、重要性」，代理只能各自發明工作規則（B1 第 1 次把「有效／好用」算成連結而給 4，第 2 次改嚴格而大量棄權）。這是**方法論缺口，不是實作缺陷**，所以只提案（P2）。引擎已有 `SOC_MEANINGFULNESS_INCONSISTENT`，能在 G3 抓到前後不一致。

## 6. 變更檔案

修改：`smpf_mas/__init__.py`、`smpf_mas/agents/quality.py`、`smpf_mas/baseline.py`、`smpf_mas/cases.py`、`smpf_mas/evidence.py`、`smpf_mas/pilot/report.py`、`smpf_mas/pilot/snapshot.py`、`smpf_mas/prompts/common.md`、`smpf_mas/workflow.py`、`configs/decision_authority.v1.json`。
新增：`smpf_mas/case_descriptors.py`、`configs/case_descriptor_corrections.v1.json`、`docs/ROOTCAUSE_R2_20261123.md`、`tests/test_rc_retry_reuse.py`、`tests/test_rc_evidence_repeats.py`、`tests/test_rc_baseline_diagnostics.py`、`tests/test_rc_language.py`、`tests/test_rc_descriptor_corrections.py`、`tests/test_rc_development_labels.py`。
**未改**：QFD Min–Max、SOC (x−1)/6、Step 12 乘法、Step 13 加權加法與三種排序；兩層分類與四階段；G1–G4 與獨立 QC；任何代理權限；`data/`（匯入檔、確認、歷史）；R2 pilot 與舊 pilot；A／B1／B2 的公平規則。

## 7. 採用的處理（研究者在對話中指示「照建議處理」）

注意：這是**聊天指示，不是正式決議編號**。若要成為正式紀錄，請研究者另行登錄 `RD-*`。我只採用「我當時明確建議了立場」的項目，沒有替研究者發明沒有建議過的規則。

| 提案 | 採用的處理 | 實作方式 |
|---|---|---|
| P1 A 的 `needs_review` k | **維持現狀**：A 失敗就是 A 的結果；報告記錄 A 的失敗率與原因 | 無程式變更（`ENG-RC-DIAG` 已讓失敗原因可讀） |
| P2(1) 與 P6 專案限制／成本類 DR（例如「免費」） | **不進 QFD／SOC 排序**，當作設計範圍決定處理 | **不改引擎**：下一次 pilot 在 G2 對 `dr_type = project_constraint` 的 DR 用既有的 `explicitly_not_evaluate`，理由標「設計範圍」（既有機制 RD-G3EXCL-20261113）。B1 的 DR07、B2 的 DR21 即屬此類。見 `docs/NEXT_PILOT_PROTOCOL_R3_DRAFT.md` |
| P3 心理支持訊號承接 | **先做 info 層覆蓋指標**（建議的做法） | `rules_v0108.evidence_coverage` 新增 `psychological_support_only_in_non_emotion_urs`；`tests/test_rc_psych_coverage.py`（4 項）。R2 實測：A 9、B1 29、B2 0。不產生 issue，不設門檻，是否升級由研究者決定 |
| P7 目標式修訂 | 下一次 pilot 的程序要求 | 寫入 `NEXT_PILOT_PROTOCOL_R3_DRAFT.md`，不涉程式 |

**仍待研究者決定（我沒有給出明確建議立場，或需要你核定數值）**：P2(2) 意義感「連結」的操作定義、P2(3) 逐分錨點（需要你核定的內容，我不能代擬）、P4 混合子面向是否升級、P5 重複證據是否放進代理輸入（會同時改變 A、B）。

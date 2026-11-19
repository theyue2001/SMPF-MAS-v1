# SMPF–MAS v0.10.7 整合改善（CSI）— Phase 1 差距分析

日期：2026-11-18｜基準：引擎 0.7.0（commit 9726552）＋研究者手冊 v0.10.7（`SMPF-MAS_八類完整內容手冊_v0.10.7_G1G2精簡與G4匯出.docx`）
來源要求：研究者 2026-11-18「Consolidated System Improvement and Verification」（P0／P1／P2 共 28 項）。
範圍：開發試行。不改 QFD／SOC 公式（`scoring.py` SHA-256 釘選）、不新增代理、不引入未核准的數值門檻；v0.10 資料包不動。

參考的現有 Run（只讀，不覆寫）：`runs/TEST_G_INTERVIEW15/B1/RUN-20261117T075203-0e964b`（以下稱 Run G）。

## 0. 設計決定

| 項目 | 決定 | 理由 |
|---|---|---|
| 啟用方式 | 新設定鍵 `csi_rules: "CSI-0.1-20261118"`，只在建立 Run 時寫入 `run.json`；手冊必須是 v0.10.7 | 舊 Run（含 Run G）行為與提示詞雜湊不變，可重現；新 Run 明確選用 |
| 引擎版本 | 0.7.0 → 0.8.0 | 新增 Gate 檢核代碼、決策路徑、匯出版型 |
| 新增模組 | `smpf_mas/csi.py`（確定性檢核）、`smpf_mas/csi_reporting.py`（議題狀態、屋頂狀態、相依、覆蓋重算）、`smpf_mas/supp_sensitivity.py`（補充敏感度） | 與既有 `rules_v0107.py` 同樣是純函式，不寫入 Run |
| 新議題代碼歸類 | 全部對應到既有 G1 四大項／G2 五大項（`rules_v0107.gate_item`）；G3／G4 不加大項 | 架構限制：G1 4 項、G2 5 項不變 |
| UR 數量例外 | 新 Run 預設 `strict_20`；`UR-LIMIT-TIER-TRIAL-0.1` 只能逐案選用，且須在設定中寫明個案決議編號與適用 case_id | 研究者要求：不得把個案例外默默變成通用規則（0.7.0 把分級規則設為所有非正式 Run 的預設，屬於此風險） |

## 1. P0 — 輸入忠實度與系統完整性

| # | 要求 | 現況（檔案） | 差距 | 處置 |
|---|---|---|---|---|
| P0-1 | Google 表單為唯一入口，附件可有可無 | `intake run` 與 `build-bundle` 必須給附件清單（`intake/pipeline.py:391`、`intake/cli.py:202`） | 沒有附件就無法匯入 | 附件清單改為選填（空清單）；表單的需求線索（`preliminary_findings.need_clues`）轉成可引用的研究團隊綜整證據（`E-FORM-…`，`evidence_type: researcher_inference`，定位 `FORM:<欄位>`） |
| P0-2 | 區分受訪者原始證據、研究團隊綜整、AI 推論；保留來源類型、Evidence ID、定位、出處 | 只有 `evidence_type` 與 `is_primary_user_evidence()`（`evidence.py:119`）；匯出只標「原始/推論」 | 沒有三分類；AI 產出（情境摘要、理由）沒有標示 | 新增 `provenance_class`：`participant_primary`／`research_team_synthesis`／`ai_derived`（AI 不進證據庫，只標在代理輸出）；任務封包、Excel、PDF 都標示；G1 新增「直接需求卻沒有受訪者原始證據」檢核 |
| P0-3 | 不得捏造引文、逐字稿、受訪者陳述或證據 | Evidence ID 存在性檢核（`EVIDENCE_NOT_FOUND`）；無引文內容比對 | 代理在理由中用「」引述的文字未比對原文（Run G 多處引述） | 新增 `QUOTE_NOT_IN_EVIDENCE`（引文不在任何案例證據中，退回、不可豁免）與 `QUOTE_SOURCE_MISATTRIBUTED`（引文在別的證據中，非所引編號；交人工） |
| P0-4 | SOC 資訊不足時保留該 DR 為「未評估」並請求覆核，不得自動排除 | `SOC_ABSTAIN` 不可 accept；決策包建議 `explicitly_not_evaluate`（`decision_package.py:101`）；Run G 因設定不允許人工評分，只能排除 DR12–DR16 | 唯一前進路徑是排除；排除後 Q 重新正規化、UR14／UR16 失去 DR | CSI：G3 的 `explicitly_not_evaluate` 必須帶 `exclusion_basis`（design_scope／project_constraint／duplicate_or_invalid），不接受「SOC 證據不足」作理由；SOC 棄權須帶診斷（missing_evidence／inadequate_reasoning／evaluation_limitation）；未評估 DR 保留在 G2 集合、標示「SOC 未評估」，G3 維持待覆核（OD-4：M/P 需完整 S，不變） |
| P0-5 | DR 變更／暫停／排除後，自動重檢 UR 覆蓋、相依、QFD、排序 | 排除後 G2 重算 QFD（0.5.1）；覆蓋只在「所有支撐 DR 都被排除」時報 `COVERAGE_GAP_AFTER_EXCLUSION`（`rules_v0107.py:433`） | Run G：UR06、UR15、UR18 的支撐 DR 部分被排除，仍標 full；沒有影響報告 | 新增 `DR_CHANGE_IMPACT`：比對前一核准版的有效 DR 集合，列出受影響 UR、相依、h 範圍（min/max 錨點）、排序；支撐 DR 減少的 UR 一律 `COVERAGE_RECHECK_REQUIRED`（交人工重判 full/partial/unaddressed） |
| P0-6 | 偵測無效引用（Run G：DR01、DR05、DR09 引用已排除的 DR16） | `TRACE_TEXT_REFERENCES_INACTIVE_ID` 只查 `requirement_text`，預設 info；Run G 設 escalate 後被 accept 豁免 | 引用錯誤可被豁免；`dr_details`（open_points 等）未查 | 新增 `DR_REFERENCE_INVALID`：查 DR 文字與全部 dr_details 欄位、結構化 `depends_on`；escalate、**不可豁免**，只能修訂 DR 文字或恢復被引用的 DR |
| P0-7 | 區分已解決、核准的非阻擋例外、未解決；關鍵證據與相依錯誤不得默默豁免 | 議題狀態只有 open／informational／waived_by_human | 豁免與解決混在一起；報表沒有議題帳 | 新增議題帳（issue ledger）：resolved（重檢時消失）／approved_exception（人工豁免，非阻擋，仍列出）／unresolved（open）／informational；`NON_WAIVABLE_CODES` 清單（證據、引文、相依） |
| P0-8 | 人工介入後 100% 重檢爭議項，回原 Gate | 人工決定後回同一 Gate 重跑全部確定性檢核；語意 QC 依影響範圍或全範圍 | 沒有逐項重檢紀錄可證明 100% | 新增 `recheck_ledger`：上一份人工請求的每一議題在新報告中的狀態（仍開放／已解決／核准例外），寫入 Gate 報告摘要與 Excel |

## 2. P1 — 證據、需求轉譯與評估品質

| # | 要求 | 現況 | 差距 | 處置 |
|---|---|---|---|---|
| P1-1 | Evidence→UR→DR→QFD 語意一致 | 語意 QC 子代理（建議性）＋ `RELATION_EVIDENCE_OFF_CHAIN` | 關係理由可只引用 DR 的證據，不含該 UR 自己的證據 | 新增 `RELATION_EVIDENCE_NOT_FROM_UR`（交人工）；語意 QC 清單補「理由是否由 UR 自身證據支持」 |
| P1-2 | 區分直接需求、合理推論、證據不足 | `support_type` direct／inferred／insufficient（v0.10.7） | direct 可以只由研究團隊綜整支持 | 新增 `UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE`（退回）；報表分三類呈現 |
| P1-3 | 找出無依據功能、虛構規格、重複 DR、一 DR 多解方 | 規格來源標籤、`SPEC_ITEM_*`；語意 QC `VAGUE_REQUIREMENT` | 設計推導值沒有標示為假設；重複／複合 DR 只靠語意 QC | `SPEC_VALUE_WITHOUT_BASIS`（有值卻無證據也無理由）；`DR_RELATION_PROFILE_DUPLICATE`（兩 DR 正向關聯完全相同，交語意 QC／人工）；`DR_NO_PRIMARY_RESPONSE`（沒有任何 r≥7 的 UR，標為「提出的設計解方」，資訊性）；語意 QC 清單補複合解方 |
| P1-4 | 只用有效 DR 重算每個 UR 覆蓋；區分 full／partial／unaddressed／unresolved | 代理宣稱的 coverage | 排除後不重算 | `csi_reporting.effective_coverage()`：代理宣稱 vs 重算（有效支撐 DR、遺失 DR、需重判）；報表四類 |
| P1-5 | UR 重要度依核准錨點；合併 UR 須重新評估 | `assess_importance`、`IMPORTANCE_*`；規則寫在提示詞 | 合併後若 k 早於合併就沿用，沒有檢核；錨點層級與分數不一致未檢 | `IMPORTANCE_ANCHOR_MISMATCH`（`rubric_anchor` ≠ 分數，退回）；`IMPORTANCE_STALE_AFTER_MERGE`（k 提案早於該 UR 最後一次合併／修訂，退回重評） |
| P1-6 | r∈{0,1,3,5,7,9}；未評估≠0；負向不進 QFD | 已有（schema、`RELATION_NOT_EVALUATED`、`NEGATIVE_IN_MAIN_MATRIX`） | 匯出未明列「未評估」與「確認為 0」 | 補測試；Excel 矩陣以「未評估」與「0」分開顯示 |
| P1-7 | SOC 三構面以理論支持機制、證據、系統層級理由重評；不要求受訪者說出 SOC 術語 | 只有一段 `system_level_rationale`；提示詞 (d) 要求「使用者陳述的目標」 | Run G 的意義感棄權多因「沒有使用者表述的目標」 | CSI 提示詞：逐構面 `mechanism`＋證據＋理由；目標可來自 UR 證據或表單的使用情境目標（標為研究團隊綜整）；棄權須寫診斷；`SOC_RATIONALE_INCOMPLETE` 檢核 |
| P1-8 | 重看 DR12–DR16 與 UR12–UR16 為何不能評估 | Run G 已排除，無診斷 | — | 唯讀覆核報告（Run G 證據逐筆）＋引擎棄權診斷欄位 |
| P1-9 | 覆核 DR18 SOC（4/4/3），不得因「看起來有心理支持」而加分 | — | — | 唯讀覆核報告；提示詞明列「不因功能屬情緒支持而加分」 |
| P1-10 | DR21 視為提出的設計解方，而非受訪者要求的分享功能 | DR 無類型欄位 | 無法區分 | `dr_details.dr_type`：design_solution／cross_functional_requirement／project_constraint；`design_assumptions`（假設＋證據＋狀態）；唯讀覆核報告 |
| P1-11 | UR26 部分覆蓋須保留（DR23 只處理睡眠） | coverage partial 會進匯出 | partial 只在附頁；被重算時可能被當 full | 有效覆蓋重算不會把 partial 升為 full；PDF「未滿足需求」頁固定列出 |
| P1-12 | 區分設計解方、跨功能要求、專案限制，不改排序方法 | 無 | — | 同 P1-10 的 `dr_type`；排序照舊計算全部 DR，報表另列跨功能條件 |

## 3. P2 — 穩健性、屋頂矩陣與報表

| # | 要求 | 現況 | 差距 | 處置 |
|---|---|---|---|---|
| P2-1 | 保留 Min–Max 與 QFD×SOC 乘法 | `scoring.py` 釘選；`tools/methodology_manifest.py` | — | 每階段跑方法學不變性檢查與釘選雜湊測試 |
| P2-2 | 補充敏感度：正規化行為、DR 集合變動、加權加法設定 | `sensitivity.py`（只有 α）、`ur_sensitivity.py`（UR 集合） | 沒有 DR 集合與正規化錨點分析 | `supp_sensitivity.py`：Min／Max 錨點 DR、逐一移除 DR 後 Q 與 M 名次變化（Kendall τ-b）、明確給定的 α 清單（不設預設格點，沿用 OD-21）；只讀、呼叫釘選函式 |
| P2-3 | 正確解釋相對零：Min–Max 0 不等於沒有價值 | 公式文件有寫，報表沒有 | 報表顯示 0 沒說明 | 每個 Q=0／M=0 的 DR 加註「為有效集合中最低 h，非無價值」 |
| P2-4 | 屋頂全配對篩檢；區分 screened／reviewed／approved／unassessed | `roof_screening`＋`roof` 深審 | 沒有統一狀態 | `csi_reporting.roof_states()`；Excel 與 PDF 依狀態計數 |
| P2-5 | 強制跨功能條件與數值排序分開；DR17、DR18 的系統角色 | 只有強制覆核標籤（隱私/安全/無障礙） | 跨功能要求混在排序中 | 報表「實作相依與跨功能要求」頁：`dr_type`＋相依圖（由 `depends_on` 或文字引用推定，標示來源） |
| P2-6 | PDF 依設計團隊決策流程重排 8 部分 | 16 頁，多數為稽核附頁 | 不符決策流程 | 新版 PDF：1 品質屋 → 2 決策摘要 → 3 優先 DR 與說明 → 4 未滿足需求與風險 → 5 完整 DR 優先清單 → 6 排序與敏感度 → 7 相依與跨功能 → 8 證據與稽核索引（摘要）；稽核細節移到 Excel |
| P2-7 | Excel 保留完整證據、評估、Gate 歷程、矩陣 | 18 個工作表 | 缺議題帳、覆蓋重算、屋頂狀態、相依、敏感度 | 新增上述工作表；既有工作表保留 |
| P2-8 | 區分完整最終結果與暫定、部分、開發測試輸出 | `FINAL`／`DRAFT`＋開發測試標記 | Run G 以 FINAL 匯出，但有排除、未覆蓋 UR、豁免的相依錯誤 | `result_status`：完整性（complete／partial）× 決策（final_decision／provisional）× 資料（development_test／synthetic／research）；PDF 每頁頁首與 Excel 說明頁顯示 |

## 4. 架構限制核對

七代理、四階段、G1–G4 不變；G1 四大項、G2 五大項不變（新代碼歸入既有大項）；QFD／SOC 公式不變；不新增代理；不新增數值門檻（新檢核都是結構性事實：ID 存在、集合相等、字串是否出現於原文、版本先後）。

## 5. 不能由程式解決、需要研究者決定的事

1. 是否核准 CSI-0.1 為開發試行規則（本次只實作、未核准）。
2. OD-4（M/P 需完整 S）仍待正式核定；CSI 沿用，不放行含未評估 DR 的 G3。
3. Run G 的 DR12–DR16、DR18、DR21、UR26 實質判斷（本次只提供唯讀覆核報告）。
4. Scenario A 衍生資料包的匯入確認（`intake confirm` 須由研究者輸入）。
5. 各 Gate 的人工決定（引擎設定禁止 Claude 代送 `decide`）。

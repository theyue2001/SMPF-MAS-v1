from build_common import *
a18 = J("audit/a18_lifecycle.json"); a19 = J("audit/a19_a20.json"); rel = J("audit/a19_g2_release.json"); a21 = J("audit/a21_integrity.json"); a22 = J("audit/a22_a23.json")
rc = D["risk_classification"]; import collections
cls = collections.Counter(x["your_class"] for x in rc); over = [x["requirement_id"] for x in rc if x["over_or_under_detection"] == "over"]; under = [x["requirement_id"] for x in rc if x["over_or_under_detection"] == "under"]
mr = D["mr_list_comparison"]
CLSZH = {"no_material_risk": "無重大風險", "supported_current_risk": "有證據支持的現行風險", "plausible_conditional_risk": "有條件的可能風險", "unverified_technical_concern": "未驗證的技術疑慮", "unsupported_speculation": "無證據的推測"}
risk_tbl = table(["DR","代理等級","審查分類","偵測判斷","類別","理由摘要"], [[x["requirement_id"], x["agent_level"], CLSZH.get(x["your_class"], x["your_class"]), {"ok": "合理", "over": "偏過度", "under": "偏不足"}[x["over_or_under_detection"]], "、".join(x["categories"]) or "—", short(x["reason"], 150)] for x in rc if x["your_class"] != "no_material_risk"])
blk = table(["項目","類型","標的","生命週期","說明"], [[r["issue_id"], r["type_zh"], r["subject"], r["lifecycle"], "阻擋" if r["severity"] == "blocking" else "不阻擋"] for r in rel["blocking"] + rel["nonblocking"]])
hist = table(["Gate","版本","時間","基礎","模擬決定旗標（當時）"], [[h["gate"], h["version"], h["created_at"][:19], h["basis"], {True: "是（SIMULATED）", None: "未標示"}.get(h["simulated"], h["simulated"])] for h in a19["approval_history"]])
gv = table(["Gate","歷史上通過","核准參照","目前依賴狀態"], [[g["gate"], "是" if g["historical_passed"] else "否", g["approved_ref"], g["state"]] for g in a19["gate_validity"]])
md = f"""# 交付 7：代理、Gate 與治理稽核（AUDIT 16–20）

> DEVELOPMENT / SIMULATED。本文件區分三個層次：(1) 提示與權限的**設計**；(2) 執行時的**實際行為**；(3) 刻意的**違規情境測試**。通過測試不等於方法學有效。

## 1. 七代理權限（AUDIT 16）
**設計檢查**：`.claude/agents/` 八份定義（七代理＋單一 LLM 基線；基線不屬七代理）的工具限制：
| 代理 | 工具 | 權限性質 |
|---|---|---|
| 情境分析 | Read、Write | 預期型：只摘要情境，不分類需求 |
| 需求結構化 | Read、Write | 受約束處方型：提出 UR／k 候選，不設定 k、不核准 |
| QFD 轉譯 | Read、Write | 處方型：DR 與 UR×DR 關係，不計算 |
| SOC 評估 | Read、Write | 受約束處方型：提出候選、棄權不猜測 |
| 品質檢核 | Read、Write | 監督型：只報告 advisory 發現，不改領域答案 |
| 協調治理 | Bash、Read | 只經 `next-actions`／`status` 讀狀態，不改領域內容、不替人決定 |
| 優先排序 | Bash、Read | 反應型：只讀 `rankings`，不計算、不改權重、不推薦最終方法 |

**實際行為與違規情境測試**（`tests/test_round6.py`，全數通過）：品質檢核代理嘗試改領域答案→拒絕；協調代理嘗試改領域內容→拒絕；各領域代理越權寫入他人欄位→拒絕；未知角色與跨案例存取→拒絕；違規會被記入執行紀錄；代理不能讀取非自己的資料。另有 Claude 角色嘗試核准 Gate 被拒（a22：`claude role refused`）。
**程序偏差（誠實揭露）**：稽核用的子代理 R6-D2（品質檢核型）除了指定的 output.json 外，另寫了一個 1 位元組的 `/tmp/placeholder_unused`。Write 工具無法限定單一路徑，因此「只寫 output_path」只靠提示約束；我已檢視、確認無害並刪除，記入 NOTES_process_breaches.md。三個稽核代理在先前回合曾於引號內放入非逐字文字，被決定性引文檢查擋下（軟體控制如設計運作）。這些稽核子代理不是七代理之一，且全為提案，未更動任何研究資料。
結論：權限邊界**在軟體層（引擎）**有強制力；在**提示層**（代理寫檔路徑）只有約定，建議保留決定性驗證（引文逐字、ID 存在、輸出路徑檢查）作為第二道防線。

## 2. 風險偵測（AUDIT 17）
- 歷史強制審查 8 項（DR05、06、07、16、19、23、27、31）→ 現行 10 項：新增 **DR10、DR17**（R12 動態篩查加入）。
- 審查分類（32 項 DR）：{'、'.join(f'{CLSZH.get(k,k)} {v}' for k,v in cls.items())}。偵測判斷：**偏過度 {len(over)} 項（{'、'.join(over)}）；偏不足 {len(under)} 項**。
- **DR10：加入有正當性（有條件）**——依個人偏好分送溫度需辨識個人或其位置，與已在清單的 DR06 同性質；訪客與非使用者無法表達同意；但證據 E-0018 並未要求自動辨識，regulatory／other 兩類屬推測。
- **DR17：正當性偏弱**——E-0037、E-0040 顯示現有手機遠端開啟被使用而無疑慮，屬一般性的遠端控制安全疑慮；是否強制審查由人工判斷。
- **DR27**：現行篩查為低，歷史清單把它列入屬過度偵測，現行清單仍保留與目前篩查不一致，宜由人工決定是否移出。DR23、DR07、DR31：疑慮建立在未驗證的技術或受訪者想法（DR07 並未規定雷射；DR31 的 confirmed 標籤超過證據）。
- 可能遺漏：**沒有證據明確支持的遺漏**；觀察項：DR04、DR15 同樣使用資料或位置資料，與 DR16 的使用者疑慮（E-0042、E-0050）同議題；DR11、DR26 下是否保有安全保護功能未規定。
{risk_tbl}
- 方法學提醒：偵測規則是「關鍵字種子＋領域代理判斷」，**種子命中而評為 none 必須說明理由**，不會靜默清除；本審查的「偏過度」只是建議降低強制審查負擔的提案，**由具名覆核者決定**，不自動移出。

## 3. 議題生命週期（AUDIT 18；總 {a18['total']} 項）
狀態計數：{'、'.join(f'{k} {v}' for k,v in a18['counts'].items())}。
- **VERIFIED_RESOLVED = 0**（嚴格定義：須有授權更正＋重算＋肯定的 QC 驗證紀錄＋版本一致；`not_detected` 本身不算驗證）。
- **REVISION_APPLIED 229**：228 項有變更紀錄（內容確實改變、前後引用存在、雜湊不同；決定類型：{'、'.join(f'{k} {v}' for k,v in a18['revision_applied']['decision_types'].items())}）；1 項（QI-G2-F52D77E4，DR04 假設）無變更紀錄且**目前仍被偵測**。這 228 項只是「已修訂、尚待驗證」，不是「已解決」。
- **OPEN 153，全部為 closure_unverified**（「不再被報告，但標的儲存內容沒有改變」：G3 109、G2 33、G1 11；多數是 SOC 缺漏／棄權／理由不足，在補入模擬值後消失）。**審查建議（未套用）**：因原因是補入 SIMULATED 值，應歸為 SIMULATED_RESOLUTION，而非留在 OPEN 或視為已解決；這需研究者核定分類規則。
- NEEDS_EVIDENCE 9、ESCALATED 4（DR07、DR10、DR11、DR16 的假設）、SIMULATED_RESOLUTION 30（全由 simulated_development_reviewer 作成）、ACCEPTED_LIMITATION 142（核准的例外）、RESOLUTION_PROPOSED 1。
- 未達 VERIFIED_RESOLVED 或 ACCEPTED_LIMITATION 的 426 項不得被當作已解決；也**不強迫歸零**。

## 4. 階段 Gate 治理（AUDIT 19）
### 4.1 歷史核准 vs 目前有效性
{gv}

核准歷程（第五輪最終沙盒）：
{hist}

- G1 v1、G2 v1：**真實研究者決定**（1119test，經 Claude Code 逐字轉錄）。G2 v2／v3、G3 v2、G4 v3：**模擬決定**（SIM-DEV-01，已標 SIMULATED）。
- **缺陷（A，已修復向前）**：G3 v1、G4 v1 是在沙盒內依**模擬決定**通過，當時核准記錄沒有旗標；現在 `workflow` 會在核准 payload 標 `simulated_decision` 與說明。**歷史記錄不改寫**，改由報告與匯出標示。
- 「歷史上通過且依賴狀態 current」與「G2 放行 BLOCKED」並存：兩者回答不同問題（依賴指紋沒變 vs. 阻擋議題未解）。**這原本在匯出中不顯眼，已加入『G2 放行（R11）』列並排顯示**（匯出不再只寫「有效」）。

### 4.2 G2 放行 BLOCKED：七項阻擋重新評估
{blk}

**重新評估（不靜默降級）：**
- **三項 need 類 unauthorized_assumption（DR08、DR26、DR32）**：假設是「使用者需要居家以外開放區域降溫」（DR08）、「偏好單純者願以模式切換取代單純產品」（DR26）、「使用者想知道智慧功能的實際效用」（DR32），狀態皆 `needs_evidence`。語意稽核獨立地指出：UR07、UR31 的需求本身不明（UNCERTAIN），DR08 又只重述目標，故 **DR08、DR32 的阻擋與稽核發現一致，不是過度阻擋**；DR26 對應 UR29／UR30（有直接的相反偏好證據 E-0033/E-0034/E-0059），其假設是「模式切換能否取代單純產品」，較偏設計可行性與接受度，**是否仍屬需求面未授權假設是研究者的詮釋問題（E 類）**。規則詮釋提醒（已在第五輪報告提出）：「need 類但 partly_supported 不阻擋」是依 R07／R11 字面的判定，需研究者確認。
- **四組高影響衝突**：DR05~DR17、DR16~DR26 的強負相關由 DR 內容直接推得，審查與覆核皆同意維持；DR06~DR08、DR11~DR16 審查者提議降弱，覆核不確定且降級依賴未核定的設計決定 → **維持阻擋**。
- 結論：**七項阻擋全數維持，無靜默降級。** 解除只有兩條路：研究者提供證據／決定（例如對衝突寫入 trigger_conditions 與 acceptance_criteria 的 resolved 記錄），或研究者核准把標示清楚的假設改列為 ACCEPTED_LIMITATION。
- DEVELOPMENT 的 BLOCKED 仍可跑診斷 G3／G4，但一律 PROVISIONAL；**正式模式下 BLOCKED 會使下游不可核准**。

### 4.3 各 Gate 簡述
- **G1**：證據完整性通過（69＝69；45 被引用；24 未引用皆 context_only，1 含糊）；UR 完整性、拆分、分類有待研究者決定的提案（見交付 5）。3 筆歷史 G1 引文發現（非逐字的引號文字，位於候選 C41、dedup_review 註記、UR13 整合註記）沒有把非受訪者原話歸為受訪者，但引號用法不嚴謹（C／D 類）。
- **G2**：BLOCKED（如上）；覆蓋、DR 品質、k 皆有提案；k 的 15 項佔位已誠實標示。
- **G3**：SOC 為 29 AI 候選＋67 模擬；0 受測者；標 PROVISIONAL。
- **G4**：三排序同時計算；**最終方法尚未由設計團隊選擇**（引擎不替團隊選擇）；R5 沙盒的方法決定為模擬（RD-SIM-V01010-R5-METHOD）。

## 5. 人工監督與模擬（AUDIT 20）
- **「33／33 k 已審查」為何出現**：33 筆 k 記錄的 `rater_role` 全是 researcher：18 筆為 AI 候選經研究者審查接受（有證據），**15 筆為研究者佔位規則（來源 human_entry，無證據、無 AI 候選值）**。舊計數把「研究者的決定」與「證據審查」混為一談 → **已修正**：現在顯示「18 項證據導出已審查；15 項研究者佔位規則」，且 `researcher_review` 計數不含佔位（`rules_v01010.k_review_status`、`evaluation_mode.eligibility`；`test_placeholder_is_not_counted_as_an_evidence_review`）。
- **SOC 儲存格**：舊匯出把 67 格模擬值標為「人工審查」→ **已修正**為「模擬 SIMULATED（非研究結果）」（0 格誤標；匯出檢查通過；有測試）。
- **強制設計審查 10 項**：8 項為 `reviewed_simulated`（DR05、06、07、19、23、27，加上動態新增的 DR10、DR17），DR16、DR31 為 `analysis_proposed`（已升級、排除在模擬批次之外）——**沒有任何一項由實際具名覆核者完成**。
- 決定者統計（R5 最終）：21 筆決定中 16 筆研究者（1119test，繼承自正式母執行）、5 筆 SIM-DEV-01（模擬）；正式母執行 16 筆決定全為研究者。
- **模擬決定一律標 SIMULATED，不得當成實際研究者授權**；本輪沒有新增任何模擬或真實決定。
"""
write("07_代理_Gate_治理稽核.md", md)

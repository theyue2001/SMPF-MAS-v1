from build_common import *
cur = TB["current_coverage"]
urtxt = {u["need_id"]: u["text"] for u in TA["urs"]}
# ---- classification
cls_dis = [x for x in A["classification"] if not x["agree"]]
cls_md = table(["UR","現行（經驗層／設計類別）","審查","理由","獨立覆核"], [[x["need_id"], f"{x['current']['experience_level']}／{x['current']['design_category']}", f"{x['audit']['experience_level']}／{x['audit']['design_category']}", short(x["reason"], 160), ev("CLS-" + x["need_id"])] for x in cls_dis])
# ---- split
spl = [x for x in A["split_merge"] if x["verdict"] == "split_candidate"]
spl_md = table(["UR","審查判定","獨立目的（各自證據）","語意重複","獨立覆核"], [[x["need_id"], x["verdict"], "；".join(f"{o['objective']}（{eid(o['evidence_ids'])}）" for o in x["independent_objectives"]), "、".join(x["semantic_duplicate_of"]) or "—", ev("SPLITR6-" + x["need_id"])] for x in spl])
verd_counts = {}
for x in A["split_merge"]: verd_counts[x["verdict"]] = verd_counts.get(x["verdict"], 0) + 1
# ---- completeness
mis = A["completeness"]["misread_or_overgeneralized"]
mis_md = table(["UR","問題類型","Evidence","說明","獨立覆核"], [[x["need_id"], x["issue"], eid(x["evidence_ids"]), short(x["reason"], 170), ev("MISREAD-" + x["need_id"]) if ("MISREAD-" + x["need_id"]) in EV else ev("MIS-" + x["need_id"])] for x in mis])
print([k for k in EV if k.startswith("MIS")])
unc = A["completeness"]["uncited_evidence_review"]
import collections
cu = collections.Counter(x.get("verdict") or x.get("assessment") or x.get("status") for x in unc); print(cu, unc[0])

con_md = table(["需求對","性質","可共存","Evidence（各需求）","理由"], [["、".join(x["need_ids"]), x["nature"], "是（保留雙方）" if x["keep_both"] else "否", "；".join(f"{k}:{eid(v)}" for k, v in x["evidence_ids_by_need"].items()), short(x["reason"], 150)] for x in A["contradictions"]])
# ---- coverage
rows = []; changes = []
for c in B["coverage"]:
    cu = cur.get(c["need_id"], "—").upper(); pr = c["requirement_coverage"]
    ref = "COV-" + c["need_id"]
    mark = "" if cu == pr else "★變更"
    rows.append([c["need_id"], cu, pr, mark, c["technical_feasibility"], c["specification_completeness"], c["product_effectiveness"], "、".join(c["supporting_requirement_ids"]) or "—", ev(ref)])
cov_md = table(["UR","現行覆蓋","審查覆蓋","","技術可行性","規格完整度","產品效果","支持 DR","獨立覆核"], rows)
focus_md = table(["UR","審查覆蓋","理由","獨立覆核"], [[c["need_id"], c["requirement_coverage"], short(c["reason"], 260), ev("COV-" + c["need_id"])] for c in B["coverage"] if c["need_id"] in TB["focus_urs"]])
# ---- DR quality
dq = [q for q in B["dr_quality"] if q["issues"] != ["none"]]
dq_md = table(["DR","問題","與之重複","說明","獨立覆核"], [[q["requirement_id"], "、".join(q["issues"]), "、".join(q["redundant_with"]) or "—", short(q["detail"], 200), ev("DRQ-" + q["requirement_id"])] for q in dq])
# ---- roof
roof_md = []
unscr = {x["pair"]: x for x in C["roof_screen_uncertain"]}
_rp = J("agent_tasks/r6_C_matrix_roof_audit/task.json")["inputs"]["roof_pairs"]
RUNCUR = {f"{r['requirement_a']}~{r['requirement_b']}": r["correlation"] for r in _rp}
for r in C["roof_review"]:
    ref = "ROOF-" + r["pair"]
    curv = RUNCUR.get(r['pair']) or "null（未評估）"
    head = f"現行 {curv}｜審查：同意現行" if r['agree_with_current'] else f"現行 {curv}→提案 {r['correlation']}（提案，未套用）"
    roof_md.append(f"""#### {r['pair']}｜{head}｜獨立覆核（是否同意審查者的提案）：{ev(ref)}
- 原因：{r['cause']}
- 適用情境：{'；'.join(r['applicable_scenarios'])}
- 替代方案：{'；'.join(r['alternative_solutions'])}
- 觸發規則：{'；'.join(r['trigger_rules'])}
- 決策權限：{r['decision_authority']}
- 剩餘風險：{'；'.join(r['remaining_risks'])}
- 證據與推論：{r['evidence_vs_inference']}
- 審查意見：{r['reason']}
- 改動後需重新驗證：屋頂不進入 Q／S／M／P，改動只重算 G2 衝突狀態與放行（R11）；G3／G4 數值不因屋頂而過期；若決定牽動 DR 內容（例如手動優先期間、模式互斥、感測方式），該 DR 變更會依 R13 使 G3 部分過期。
""")
roof_u = table(["未篩選的屋頂對","為何應篩選","獨立覆核"], [[x["pair"], short(x["why"], 200), ev("ROOFQ-" + x["pair"])] for x in C["roof_screen_uncertain"]])
under = C["under_detection"]
md = f"""# 交付 5：UR／DR 覆蓋與分類稽核（AUDIT 02–11）

> DEVELOPMENT / SIMULATED｜DEV2_AC_INTERVIEW8｜第五輪最終沙盒。所有「審查」欄皆為**提案**；沒有更動任何已核准的研究判斷；沒有新增無證據支持的 UR（唯一的缺漏候選僅供研究者決定）。語意審查由 Claude Code 子代理完成，獨立覆核由另一個子代理完成；兩者都不是研究者決定。

## 1. UR 完整性（AUDIT 02）
- 證據：69 則原始訪談證據＝執行紀錄內 69 則（文字、受訪者、位置、雜湊逐筆一致）。45 則被 UR 引用；24 則未被引用，審查 **23 則確為 context_only**（品牌、型號、頻率、知覺等背景），**1 則含糊：E-0054（P07「空氣調節」）**。
- 缺漏需求候選（僅候選，不建立 UR）：MISSING-1「保留既有空氣調節與空氣循環效果」（E-0054、E-0063；少數、只有現有優點、無未滿足後果）。獨立覆核：**不確定**——兩位受訪者用詞不同，是否同一目的證據不足；建立 UR 前必須由研究者決定，且 k 只能是 null 或補訪談後重判。
- 被少數面向吸收的需求：E-0063（空氣循環）、E-0013（位置高不易拆濾網，已在 UR20 內但文字未寫出）、E-0035（攜帶式冷氣的目的，應補訪談而非直接捨棄）。
- 讀偏、過度概括或無支持的推論（8 項）：
{mis_md}

## 2. UR 拆分／合併（AUDIT 03，含 UR13）
審查判定：{verd_counts.get('split_candidate',0)} 項為拆分候選、{verd_counts.get('keep',0)} 項維持單一；**沒有合併建議**。拆分只是候選；拆分後各子需求的 k 必須由自己的證據重判，不得複製、平均或相加。
{spl_md}

獨立覆核重點：UR01、UR06、UR14 同意拆分；**UR13、UR29 不確定**（13-B 與 UR12 是否為獨立目的證據不足；E-0059 同時含「不需習慣設定」與「自行變更」兩個陳述，只分配給單一子目標會丟失部分語意）。→ 這兩項由研究者在 G1 以 R01 的拆分／合併程序決定，本審查不套用。

## 3. 兩層分類（AUDIT 04）
33 項中 32 項同意現行分類；1 項不同意：
{cls_md}

獨立覆核：同意 design_category=form，但經驗層 visceral 或 behavioral **兩者都缺證據**（E-0060 只有三個字）→ 不宜判哪個較對，需補訪談。

## 4. 矛盾需求（AUDIT 05）
審查辨識 10 對（含已登記的 4 對），皆判定**可共存、需保留雙方**（少數偏好不得被多數取代）：
{con_md}
→ 本輪新辨識的需求張力尚未登記為 `need_tension` 記錄；建議研究者在 G1 以 R08 流程登記（提案，未套用）。

## 5. UR→DR 覆蓋（AUDIT 08，四軌分離：需求覆蓋／技術可行性／規格完整度／產品效果）
FULL 的定義：至少一項具體、有明確系統行為與驗收條件的 DR 回應了需求的核心目標；不要求技術已驗證或效果已證實。籠統而沒有具體系統行為的 DR 不能使 UR 成為 FULL。
{cov_md}

### 5.1 指定追蹤項（UR07、13、14、26、27、28、30、31）
{focus_md}

### 5.2 與現行狀態相比的變更（提案）
- UR07、UR31：PARTIAL → **UNCERTAIN**（需求本身不明，不是 DR 覆蓋失敗）。
- UR23、UR24：FULL → **PARTIAL**（DR 只重述需求、沒有具體系統行為；並非因效果未測）。
- 獨立覆核：9 項同意，**UR14 不確定**（PARTIAL 的缺口在子面向 B，而 B 的支持被另一提案指為推論；「可行性 supported」只對遠端開啟路徑成立，DR17 的到家時間預測仍是未驗證假設）。
- **沒有任何 DR 回應的子需求**：UR14-B（進門時自動開機）、UR13-B（更依人體舒適調節）。需團隊決定「新增 DR」或「明確排除」。

## 6. DR 品質（AUDIT 07）
32 項 DR 中 7 項有問題（其餘 25 項核心目標、觸發、行為、驗收、證據、假設標示皆通過）：
{dq_md}
獨立覆核：DR04、DR15 的「redundant」只是局部重疊（目的不同：用電量對舒適），**標籤比描述強**，應改為「釐清邊界」；DR15 的 vague 成立。另外：DR25 加入搬運用途的推論未標示為設計推論；DR02、DR10、DR15、DR16、DR22、DR32 的 user_evidence_ids 含主要支持其他 UR 的證據（證據墊高的疑慮）。

## 7. 完整 33×32=1056 矩陣（AUDIT 09）
- 完整性：1056／1056 已評估，非零 47、零 1009、null 0；**沒有非零配額**。
- 階段B 103 格逐格審查：**101 維持**、1 項下調（DR14×UR17 3→1，覆核同意）；3 項新增候選（皆為 1、間接、邊際；覆核：DR15×UR13 同意、DR10×UR10 不確定、DR06×UR04 不同意）。
- 稀疏性判斷：{under['assessment']}
- 系統性傾向：{under['systematic_pattern']}

## 8. 關係強度與重複計入（AUDIT 10）
詳見交付 4 §2。要點：r 衡量設計對應，不是證據強度（B 類方法學不一致：提案以需求證據不足降 r，覆核不同意此做法）；DR17×UR26、DR17×UR14、DR01×UR26、DR32×UR13 等有共同結果重複計入風險；DR17×UR26=3 或 DR17×UR14=7 各自就使第1名由 DR17 變為 DR18。

## 9. 屋頂矩陣（AUDIT 11；496 對中 24 對有核定值、4 對 null 待審）
- 屋頂 496 對全數經篩選（無重複）；4 對 `null`（DR05~DR31、DR06~DR31、DR07~DR31、DR09~DR30）狀態為 needs_review，**未評估≠0，行為正確（F 類）**。
- 24 對已評估的逐一審查：18 對同意現行；6 對審查者不同意現行（皆為提案）。**獨立覆核對這 6 項「提案」的態度（以更正封包 R6-E2 重做；原 R6-E 封包把提案值誤標為現行值，其屋頂答案作廢）：DR05~DR31 不同意（沒有證據、感測方式未定，維持未評估）、DR06~DR31 不同意（同上）、DR07~DR31 不同意（把 P03 的想法與 P06 的攝影機疑慮跨人連結，屬研究者推論）、DR09~DR30 不同意（沒有證據或機制就賦值會把推測變成相關性，應維持未評估）、DR06~DR08 不同意（降級理由依賴 needs_evidence 的假設與語意不連貫的 DR08 證據，維持強負相關）、DR11~DR16 不確定（取決於尚未核定的手動優先期間）。**其中 4 項現行為 null（未評估），2 項現行為強負相關（DR06~DR08、DR11~DR16）。
- 指定的 G2 阻擋衝突（DR05~DR17、DR06~DR08、DR11~DR16、DR16~DR26）：**不自動降級**。DR05~DR17、DR16~DR26 審查與覆核皆同意維持強負相關（互斥由 DR 內容直接推得）。DR06~DR08、DR11~DR16 審查者提議降為弱負相關，覆核（R6-E2）分別為**不同意**與**不確定**：前者的降級理由部分來自 DR08 證據不足（與兩 DR 技術交互無關），後者的降級**依賴尚未核定的設計決定（手動優先期間；若永久則仍為強）**——降級等於預設一個未決設計。→ 保持強負相關與 BLOCKED，交研究者／設計團隊決定。
- 10 對未篩選但值得篩選的對（覆核 10／10 同意應篩選）：
{roof_u}

### 逐對紀錄（原因／情境／替代方案／觸發規則／權限／剩餘風險／再驗證）
{chr(10).join(roof_md)}
"""
write("05_UR_DR覆蓋與分類稽核.md", md)

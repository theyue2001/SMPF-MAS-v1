"""Round 7 deliverables from the merged G2 audit of the second-pilot diagnostic sandbox (proposals only; nothing approved)."""
import json, sys, re, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from pathlib import Path
from smpf_mas import integrity as integ
SB = "/Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B-20261122/variants/B1/rep01/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261122T114006-7637d7-SBX-R6B-SIMSOC"
OUT = Path("/Users/adat/SMPF-MAS-v1/round6b/deliverables/SECOND_AC_PILOT_REMEDIATION"); OUT.mkdir(exist_ok=True)
v = integ.ReadOnlyView(SB); P = v.get("audit/g2/proposals"); v.close()
V = {k: x for k, x in P["recheck_verdicts"].items()}
def verdict(ref, kind=None):
    xs = V.get(ref) or []
    xs = [x for x in xs if kind is None or x["kind"] == kind]
    return "、".join(sorted({x["verdict"] for x in xs})) or "未覆核"
def esc(t): return str(t if t is not None else "—").replace("|", "／").replace("\n", " ")
def table(h, rows):
    o = ["| " + " | ".join(h) + " |", "|" + "|".join("---" for _ in h) + "|"]
    o += ["| " + " | ".join(esc(x) for x in r) + " |" for r in rows]
    return "\n".join(o)
def write(name, text): (OUT / name).write_text(text, encoding="utf-8"); print("wrote", name)
ev = {e["evidence_id"]: e for e in json.load(open("/Users/adat/SMPF-MAS-v1/data/intake/DEV2_AC_INTERVIEW8/DEV2_AC_INTERVIEW8.bundle.json"))["original_evidence"]}
CONC = {"need": "A 使用者需求證據", "mechanism": "B 設計機制理由", "feasibility": "C 技術可行性（未測試）", "effectiveness": "D 產品效果（未實測）"}
# ---- 3 issue classification before / after
iss = P["issues"]
st = {}
for x in iss:
    st[x["issue_id"]] = x
cnt = collections.Counter(x["assumption_concept"] for x in iss)
rows = []
for x in sorted(iss, key=lambda z: z["requirement_id"]):
    cur = (x.get("proposed_change") or {}).get("detail") or {}
    rows.append([x["issue_id"], x["requirement_id"], "未分類；引擎保守處理為阻擋", CONC.get(x["assumption_concept"], x["assumption_concept"]), (x["concept_reason"] or "")[:150], cur.get("status") or "—", verdict(x["issue_id"], "issue")])
conf = P["conflicts"]
crow = [[c["pair"], "未解決高風險衝突；保守阻擋", "是" if c["high_impact"] else "否", "F 重大未解設計衝突" if c["high_impact"] else "一般衝突（不阻擋）", (c["open_decision"] or "")[:120], verdict(c["pair"], "conflict")] for c in conf]
rs = P["risk_screen"]; lv = collections.Counter(r["level"] for r in rs)
write("03_修訂後議題分類表.md", f"""# 修訂後議題分類表（第二空調試行補救；**提案，不是核准**）

**案例**：DEV2_AC_INTERVIEW8；**執行**：RUN-20261122T114006-7637d7 的診斷沙盒分支（共用 run_id，不是獨立的新執行）。**資料來源**：G2 稽核（`g2-audit`）的兩個領域代理提案，由品質檢核代理獨立覆核（`recheck`），所有輸出經引擎的確定性檢核（Evidence ID 存在、引文逐字、值在核定量表內）。

## 1. 前後對照（G2 放行狀態仍是 **BLOCKED｜PROVISIONAL**，沒有降級）

| | 修訂前（匯出所示） | 修訂後（本表） |
|---|---|---|
| 阻擋議題 | 35 項（27 項設計假設以『未分類，保守阻擋』處理＋8 項未解高風險衝突） | **22 項**：14 項未獲授權的假設（A 需求證據不足或 B 機制理由不足）＋8 項未解高風險衝突 |
| 不阻擋議題 | 0 項 | **13 項**：9 項部分有證據支持的設計機制、2 項標示過的效果假設、2 項有文件記載但未測試的技術可行性 |
| 分類來源 | 無（尚未分類） | 領域代理逐項寫分類與理由，品質檢核代理逐項覆核：24 項 agree、**1 項 disagree**（QI-G2-7BDB2DE1）、2 項 uncertain |

- 27 項設計假設的分類分布：{ '、'.join(f'{CONC.get(k, k)} {n} 項' for k, n in sorted(cnt.items())) }。
- **沒有把 27 項假設一律降級**：仍有 14 項阻擋；沒有任何一項被升為 supported。
- 8 項未解高風險衝突來自引擎的 R11 規則，不因分類而消失。
- 分類是代理提案；是否採用、A–D 是否分對，仍需研究者確認（見交付 13）。

## 2. 27 項設計假設逐項分類

{table(['議題', 'DR', '修訂前', '修訂後分類', '分類理由（節錄）', '假設狀態（提案）', '獨立覆核'], rows)}

## 3. 12 組 DR 衝突的阻擋判定

{table(['衝突', '修訂前', '高影響', '修訂後分類', '待決事項（節錄）', '獨立覆核'], crow)}

## 4. 注意事項
- 引擎對『技術可行性未測試』與『效果未實測』不阻擋 G2，但對使用者需求證據不足與機制理由不足維持阻擋，與 R07、R11 一致。
- 覆核代理對 QI-G2-7BDB2DE1（DR21）不同意：機制主張沒有任何人陳述，卻被標為 partly_supported，與其他同類項的 needs_evidence 標準不一致，**這一項分類的標準仍有爭議**。
- G2 稽核的 DR 數量句子曾誤寫『32 項 DR』（寫死在審稿提示，已修）；已產生的 dr_count_review 仍帶有『任務說明寫 32 項』的註記，屬提示污染的痕跡，不是資料問題。
""")
# ---- 4 k review of all 27 URs
imp = P["importance"]; need_txt = {}
v = integ.ReadOnlyView(SB)
from smpf_mas.views import current_approval
ap1 = current_approval(v, "G1"); env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]); v.close()
for n in env1["needs"]: need_txt[n["need_id"]] = n["text"]
scen = json.load(open("/Users/adat/SMPF-MAS-v1/round6b/fresh/fresh_scen.json"))
krow = []
for x in sorted(imp, key=lambda z: z["need_id"]):
    nid = x["need_id"]; cons = x.get("consequences") or {}
    exc = "；".join(f"{e}（{ev[e]['participant_id']}）「{re.sub(chr(10), ' ', ev[e]['text'].split('回答：', 1)[-1]).strip()[:70]}」" for e in x["evidence_ids"][:3] if e in ev)
    ci = "；".join(str(c)[:70] for c in cons.values() if c)
    krow.append([nid, need_txt.get(nid, "")[:40], x["current_k"], "已棄權" if x["proposed_k"] is None else x["proposed_k"], "AI 棄權→暫定佔位 3（SIMULATED／PLACEHOLDER）" if x["proposed_k"] is None else "AI 候選，模擬接受（SIMULATED）", exc, ci or "（證據未顯示未滿足的後果）", (x.get("rationale") or "")[:140], "有爭議" if x.get("disputed") else "—", verdict(nid, "importance"), "待研究者逐項審查（0/27 已審）"])
S = scen["scenarios"]
write("04_27個UR的k審查表.md", f"""# 27 個 UR 的 k 審查表（第二空調試行補救）

**狀態**：27/27 的 k 都是模擬值（19 個為 AI 候選模擬接受；8 個 AI 棄權者暫定 3 為佔位）。**0/27 經研究者實際審查**，所以不能算完成試行校準，只能算 DEVELOPMENT 流程模擬。下表的『提案 k』是代理依 k 錨點（1–5）與未滿足後果寫出的提案，**沒有自動套用，也沒有核准**。

**判讀規則**：缺證據不等於 k=1；只有現況優點或願望的 UR 棄權；棄權者的暫定 3 是佔位值，不是評估。『獨立覆核』是品質檢核代理對提案的判定（agree／uncertain／disagree），不是研究者核准。

{table(['UR', '需求（節錄）', '現值 k', '提案 k', '現值性質', '原始證據（逐字，前 3 則）', '未滿足後果', '理由（節錄）', '爭議', '獨立覆核', '核准狀態'], krow)}

## 排名對 k 的敏感度（新執行診斷沙盒，M 排序；模擬 k 與模擬 SOC）
{table(['情境', '前 3 名', 'τ-b', '前 3 重疊', '前 5 重疊', '排名反轉對數'], [[n, '、'.join(s['top3']), s['tau_b'], s['top3_overlap'], s['top5_overlap'], s['rank_reversals']] for n, s in S.items() if s.get('top3') and n.startswith(('N0', 'K'))])}

- 第 1 名 DR03 在所有 k 情境下不變；前 3、前 5 名的組成與順序依 k 而變（k 改 5 時前 3 名只剩 1 個相同）。
- 覆核代理指出 UR01、UR18、UR20 的給分標準與棄權標準不一致：同樣是只有現況優點的證據，UR02、UR23 被棄權而 UR01 給 4，標為 uncertain。
- **這份表沒有改動任何 k，沒有模擬決定被當成研究者核准。**
""")
# ---- 5 coverage and splitting
cov = P["coverage"]; trk = P["coverage_tracks"]; spl = P["split_review"]
crows = [[c["need_id"], need_txt.get(c["need_id"], "")[:30], c["gap_type"], (c["intended_meaning"] or "")[:150], (c["addressed"] or "")[:80], "；".join(c["missing_components"])[:130], (c["proposal"] or "")[:140], verdict(c["need_id"], "coverage")] for c in cov]
trows = [[t["need_id"], t["requirement_coverage"], t["technical_feasibility"], t["specification_completeness"], t["product_effectiveness"], "、".join(t["supporting_requirement_ids"]), verdict("TRACK-" + t["need_id"], "coverage_track")] for t in trk]
srows = []
for s in spl:
    ob = s.get("independent_objectives") or []
    srows.append([s["need_id"], s["verdict"], "；".join(o["objective"] for o in ob), "；".join(f"{(k.get('objective') or '')[:14]}→k {k.get('proposed_k') if k.get('proposed_k') is not None else '棄權'}" for k in s.get("k_reassessment") or []) or "—", "、".join(s.get("relations_to_reassess") or []) or "—", verdict("SPLIT-" + s["need_id"], "split")])
write("05_UR覆蓋與拆分審查.md", f"""# UR 覆蓋與拆分審查（第二空調試行補救；全部是提案）

覆蓋以四軌分開記錄：需求覆蓋、技術可行性、規格完整度、產品效果；**不要求每個 UR 都是 FULL**，沒有發明新的使用者需求。覆蓋與拆分只在有證據支持獨立目標時才建議，拆分只是候選：沒有任何 UR、k 或 r 被更改。

## 1. 優先審查的 6 個非 FULL UR（缺口）
{table(['UR', '需求', '缺口型態', '需求完整意涵與證據', '已回應', '缺少的元件', '提案', '獨立覆核'], crows)}

## 2. 12 個聚焦 UR 的四軌
{table(['UR', '需求覆蓋', '技術可行性', '規格完整度', '產品效果', '支持的 DR', '獨立覆核'], trows)}

## 3. 拆分審查（含 UR13 濾網提醒與故障、UR26 輕量與可攜）
{table(['UR', '判定', '獨立目標', '子目標 k（各自重評）', '需重評的 DR 關係', '獨立覆核'], srows)}

- **UR13**：判定為 uncertain_keep_candidate。濾網清洗提醒（P01、P07、P08 有證據）與知道冷氣是否故障（只有 P01 的一句期望）可能是兩個目標，但後者只有單一證據，不足以獨立成 UR，所以保留為待研究者決定的候選。
- **UR26**：輕量與易安裝（P07）與可攜（P04 的攜帶式冷氣一句語意不明）可能不同目標；可攜部分只有推論，沒有 DR 回應，保留為候選。
- **UR17**（無有效 DR）：證據只有 P04 一句語意跳躍的話（攜帶式冷氣與整區降溫），與 UR16 的定點降溫方向相反；**沒有提出新 DR，也沒有為了填滿矩陣而發明**。需補訪談確認使用情境。
- **UR21**（調溫幅度）：證據只有『溫度(一度)調節差異太大』一句，沒有說是調節步階、實際溫差或體感；維持 UNCERTAIN。
- **UR12**：代理提出一個新 DR 候選（手動清潔時免工具、免攀高取放濾網），含單一主要目標與可觀察驗收條件，**尚未被採用**；覆核代理對缺口型態（new_dr 或 design_scope_exception）標 uncertain。
- 兩個代理的直接分歧（SPLIT-UR24）：需求結構化代理判 UR24 維持單一目標，QFD 轉譯代理在覆蓋說明裡認為 P02、P07 目的不同，**需研究者決定**。
""")
# ---- 6 conflicts
cr = []
for c in conf:
    cr.append([c["pair"], "；".join(c["competing_user_objectives"])[:140], (c["evidence_vs_inference"] or "")[:150], (c["cause"] or "")[:100], "；".join(c.get("scenarios") or [])[:110], "；".join(c["alternatives"])[:120], "；".join(c["trigger_conditions"])[:100], (c["priority_rule"] or "")[:110], "；".join(c["acceptance_criteria"])[:110], "高影響" if c["high_impact"] else "一般", c["decision_authority"][:50], verdict(c["pair"], "conflict"), "resolution_proposed（僅提案，未解決）"])
write("06_十二組DR衝突解決提案.md", f"""# 十二組 DR 衝突的解決提案（第二空調試行補救）

**調查結果**：先前匯出顯示『12 組衝突、0 組提案完整』，原因不是代理沒寫提案，而是 **G2 稽核（`g2-audit`）從未對這次執行跑過**，結構化治理紀錄根本沒有提案；匯出只讀結構化紀錄，所以顯示 0。現在已執行稽核：領域代理寫提案，品質檢核代理獨立覆核，匯出的『提案完整』欄 12 組都是『是』。

**重要**：提案不等於解決。每組現況都是 resolution_proposed，沒有任何一組是 VERIFIED_RESOLVED（沒有已套用且經獨立重驗的更正）。優先規則與數值都由設計團隊核定；治理代理只升級，不選方案。

{table(['衝突', '相互競爭的使用者目標', '證據與推論', '成因', '情境', '替代方案', '觸發條件', '運作優先規則（提案）', '驗收條件', '影響', '決定權責', '獨立覆核', '現況'], cr)}

覆核結果：11 組 agree、1 組 uncertain（DR01~DR02：衝突只是技術推論，『夜間以噪音優先』沒有使用者證據）。關於你列的優先衝突：遠端預冷與自動關閉＝DR03~DR12；睡眠溫度與人員偵測＝DR12~DR17；自動調整與手動掌控＝DR15~DR22、DR16~DR22；區域降溫與均勻降溫＝DR18~DR19、DR18~DR20；濕度與除濕＝DR28~DR29，均已涵蓋。
""")
# ---- 7 risk screen
mr = P["mandatory_reviews"]
rr = [[r["requirement_id"], "、".join(r["categories"]), r["level"], r["risk_status"] or "—", (r["detail"] or "")[:150], "；".join(r.get("mitigations") or [])[:100], r["decision_authority"][:40], (r.get("seed_reason") or "")[:90], verdict("RISK-" + r["requirement_id"], "risk")] for r in sorted(rs, key=lambda z: z["requirement_id"])]
mrr = [[m["requirement_id"], m["category"], m["risk_status"], (m["review_criteria"][0] if m.get("review_criteria") else "")[:90], m["decision_authority"][:40], verdict("MR-" + m["requirement_id"], "mandatory_review")] for m in mr]
write("07_三十個DR風險篩查報告.md", f"""# 30 個 DR 的風險篩查報告（第二空調試行補救；全部是代理提案，沒有任何實際覆核）

**調查結果**：先前『動態風險篩查 0 項』的原因是 **R12 的風險篩查（risk_screen）只在 G2 稽核裡產生，而這次執行從未跑 G2 稽核**；歷史八類強制審查清單被沿用顯示，所以報告看起來有 17 筆強制審查卻沒有動態篩查。這不是篩查被略過又假裝通過，而是流程未執行。已補跑。

**範圍**：隱私、安全、無障礙、資訊安全、法規；區分 confirmed（證據已顯示）、hypothetical（推論）。**沒有宣稱任何 DR 沒有重大風險**：{lv.get('none', 0)} 個 none（皆附種子說明）、{lv.get('low', 0)} 個 low、{lv.get('material', 0)} 個 material、{lv.get('serious', 0)} 個 serious。
**歷史強制審查清單照舊保存**（17 項），並新增代理偵測的項目；**沒有任何一項已被具名覆核者審查**。

## 1. 30 個 DR 的篩查結果
{table(['DR', '類別', '等級', '風險性質', '細節（節錄）', '緩解（節錄）', '決定權責', '種子說明', '獨立覆核'], rr)}

## 2. 強制審查條目（{len(mr)} 項，提案，未審查）
{table(['DR', '類別', '風險性質', '審查準則（首項）', '決定權責', '獨立覆核'], mrr)}

## 3. 覆核代理的重點
- RISK-DR08 評為 material，但強制審查條目沒有 DR08，與其他 material 項不一致；DR13 評 low，而同類的存在感測 DR12、DR20 是 material，標準不一致。
- MR-DR23、RISK-DR23 的 confirmed 標記標為 uncertain：使用者擔憂已被證實，不等於風險已被證實。
- DR12~DR17（睡眠者被誤判無人而關機）需安全覆核者核定誤關率上限；DR19~DR23 的隱私衝突需隱私覆核者審查；兩者目前都是 hypothetical、數值為 null。
- 個人與位置偵測類 DR（DR03、04、12、13、15、19、20、21、27）都已逐項寫明需要哪些資料、能否不辨識個人、是否外傳、同意與控制方式。
""")
print("done")

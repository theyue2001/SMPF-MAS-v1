"""Run-2 counterpart of deliverables 03-07 (proposals only; nothing approved). Data from audit/g2/proposals of run 2."""
import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from pathlib import Path
from smpf_mas import integrity as integ
R = "/Users/adat/SMPF-MAS-v1/" + open("/Users/adat/SMPF-MAS-v1/round6b/fresh/run2_dir.txt").read().strip()
OUT = Path("/Users/adat/SMPF-MAS-v1/round6b/deliverables/SECOND_AC_PILOT_REMEDIATION")
v = integ.ReadOnlyView(R); P = v.get("audit/g2/proposals"); v.close()
V = P["recheck_verdicts"]
def verdict(ref, kind=None):
    xs = [x for x in (V.get(ref) or []) if kind is None or x["kind"] == kind]
    return "、".join(sorted({x["verdict"] for x in xs})) or "未覆核"
def esc(t): return str(t if t is not None else "—").replace("|", "／").replace("\n", " ")
def table(h, rows):
    o = ["| " + " | ".join(h) + " |", "|" + "|".join("---" for _ in h) + "|"]
    return "\n".join(o + ["| " + " | ".join(esc(x) for x in r) + " |" for r in rows])
CONC = {"need": "A 使用者需求證據", "mechanism": "B 設計機制理由", "feasibility": "C 技術可行性（未測試）", "effectiveness": "D 產品效果（未實測）"}
iss = sorted(P["issues"], key=lambda z: z["requirement_id"])
blocking_dr = {"DR16", "DR19", "DR20", "DR24"}   # engine-classified unauthorised assumptions in the run-2 export (G2放行與議題生命週期 sheet)
rows1 = [[x["issue_id"], x["requirement_id"], CONC.get(x["assumption_concept"]), "阻擋（引擎）" if x["requirement_id"] in blocking_dr and x["assumption_concept"] in ("need", "mechanism") else "不阻擋", (x["concept_reason"] or "")[:140], verdict(x["issue_id"], "issue")] for x in iss]
cf = P["conflicts"]
eng_high = {"DR01~DR02", "DR11~DR16", "DR17~DR18", "DR20~DR21"}
rows2 = [[c["pair"], "是" if c["high_impact"] else "否", "是（引擎阻擋）" if c["pair"] in eng_high else "否", (c["priority_rule"] or "")[:90], (c["open_decision"] or "")[:100], verdict(c["pair"], "conflict")] for c in cf]
rs = P["risk_screen"]; lv = collections.Counter(r["level"] for r in rs); st = collections.Counter(r["risk_status"] for r in rs)
rows3 = [[r["requirement_id"], "；".join(r["categories"]) or "—", r["level"], r["risk_status"], (r["detail"] or "")[:110], verdict("RISK-" + r["requirement_id"], "risk")] for r in sorted(rs, key=lambda z: z["requirement_id"])]
cov = P["coverage"]
rows4 = [[c["need_id"], c["gap_type"], (c["missing_components"] or "")[:120], (c["proposal"] or "")[:110], verdict(c["need_id"], "coverage")] for c in cov]
tr = P["coverage_tracks"]
rows5 = [[t["need_id"], t["requirement_coverage"], t["technical_feasibility"], t["product_effectiveness"], t["specification_completeness"], "、".join(t["supporting_requirement_ids"]), verdict("TRACK-" + t["need_id"], "coverage_track")] for t in sorted(tr, key=lambda z: z["need_id"])]
imp = P["importance"]
rows6 = [[i["need_id"], i["current_k"], i["proposed_k"] if i["proposed_k"] is not None else "棄權", "棄權" if i["proposed_k"] is None else ("維持" if i["proposed_k"] == i["current_k"] else "調整"), (i["rationale"] or i.get("abstain_reason") or "")[:100], verdict("IMP-" + i["need_id"], "importance")] for i in imp]
sp = P["split_review"]
rows7 = [[s.get("need_id") or s.get("requirement_id"), s.get("recommendation") or s.get("verdict") or "—", len(s.get("independent_objectives") or [])] for s in sp]
txt = f"""# 交付 15｜執行二（RUN-20261123T012130-9cbe2b）G2 稽核補充（對應交付 03–07；**全部是提案，不是核准**）

**案例**：DEV2_AC_INTERVIEW8；28 個 UR／29 個 DR／812 格。**狀態**：DEVELOPMENT／DRAFT／模擬。稽核流程：領域代理（qfd-translator、need-structurer）提案 → 引擎確定性檢核（Evidence ID、引文逐字、量表值、8 位數字）→ 品質檢核代理獨立覆核（138 agree／13 uncertain／0 disagree，共 151 筆）。三份輸出各被引文守門拒收一次（代理把自創用語放進「」），原檔保留為 `output_attempt1_REFUSED.json`，由同一代理只改措辭後重新 ingest 通過；實質判斷未改。

## 1. 議題分類（對應交付 03）
分類分布：{ '、'.join(f'{CONC[k]} {n} 項' for k, n in sorted(collections.Counter(x['assumption_concept'] for x in iss).items())) }（共 {len(iss)} 項設計假設議題）。引擎 R11 的目前判定：**阻擋 8 項**（4 項未授權假設：DR16、DR19、DR20、DR24；4 項未解決高風險衝突）、不阻擋 20 項（16 項部分有證據的設計機制、2 項有文件記載的技術可行性、2 項標示過的效果假設）。**沒有任何議題被升為已解決，也沒有把全部降級。**

{table(['議題', 'DR', '分類', '目前判定', '分類理由（節錄）', '獨立覆核'], rows1)}

## 2. 十二組以上 DR 衝突（對應交付 06）
共 {len(cf)} 組衝突、全部有結構化提案（成因、競爭目標、觸發條件、情境、替代方案、優先規則、驗收條件、決定權責）。**注意兩個口徑**：領域代理標示 high_impact 的有 8 組；引擎目前判定為阻擋的高風險衝突為 4 組（DR01~DR02、DR11~DR16、DR17~DR18、DR20~DR21）。品質檢核代理另指出 DR02~DR10、DR07~DR10、DR07~DR11、DR08~DR10 的預設與優先規則仍待人決定。兩個口徑不同的原因我沒有進一步追查，兩者都列給研究者；**所有衝突狀態仍是 resolution_proposed，沒有一組是 VERIFIED_RESOLVED**（沒有已套用且重新驗證的修正）。品質檢核另指出衝突清單遺漏 DR07~DR08、DR08~DR09、DR01~DR09，需回交代理。

{table(['衝突', '代理標高影響', '引擎阻擋', '優先規則（待核定）', '待決事項', '獨立覆核'], rows2)}

## 3. 29 個 DR 動態風險篩查（對應交付 07）
等級：{ '、'.join(f'{k} {n}' for k, n in sorted(lv.items())) }；性質：{ '、'.join(f'{k} {n}' for k, n in sorted(st.items())) }（已確認＝證據中有人表達；假設性＝設計推論；none＝無風險）。**只有 DR16（收音）為 serious，須人工決定。** 風險等級不是審查結果；強制審查 16 項只是確認清單，沒有任何一項已被實際審查。

{table(['DR', '類別', '等級', '性質', '細節（節錄）', '獨立覆核'], rows3)}

## 4. UR 覆蓋缺口（對應交付 05）
{table(['UR', '缺口類型', '缺少的部分', '提案（節錄）', '獨立覆核'], rows4)}

四軌覆蓋（需求覆蓋、技術可行性、產品效果、規格完整度分開記錄；沒有把任何一項強制為 FULL）：

{table(['UR', '需求覆蓋', '技術可行性', '產品效果', '規格完整度', '支持的 DR', '獨立覆核'], rows5)}

拆分審查：{len(sp)} 項檢視（UR05、UR12、UR18、UR24、UR28 為「不確定，保留為候選」；UR11、UR13 為「維持單一」）；**沒有任何一個 UR 被提案為確定拆分**（拆分只在證據支持獨立需求時才提案，且需研究者決定；本次模擬決定為「不拆分」）；5 組 UR 間張力（含自動 vs 手動：UR12／UR13）保留為獨立 UR，不互相抵消。DR 數量審查提出的拆分／合併候選（DR22、DR24、DR08、DR19）只是提案。

## 5. 28 個 UR 的 k 重審（對應交付 04）
{table(['UR', '現值', '提案', '動作', '理由（節錄）', '獨立覆核'], rows6)}

重點：維持現值 17、調整 2（UR16 5→4、UR18 3→2）、棄權 9 個。**0／28 個 k 經研究者逐項審查**；8 個暫定值 3 的佔位 k（UR10、UR17、UR20、UR21、UR24、UR25、UR27、UR28）不是證據。UR16 的 k（5 與提案 4 皆缺後果證據）、UR19 現值 2 無後果證據，須人工決定。

## 6. 品質檢核代理的主要不同意見（須研究者處理）
- 關係值標準不一致：DR03|UR24、DR07|UR02、DR10|UR14、DR18|UR03。
- DR08|UR11 由 3 提高到 5：依據是研究者推論的連結，會影響排名；DR28|UR16 由 7 降為 5：品質檢核同意，但影響排名。
- 回交代理的遺漏：3 組衝突、2 組 UR 張力（UR18~UR20、UR22~UR23）、12 個以上正值關係格未覆核。
"""
(OUT / "15_執行二稽核補充（對應交付03-07）.md").write_text(txt, encoding="utf-8")
print("ok", len(txt), "split rows", rows7[:2])

"""Round 6 AUDIT 15: methodological interpretation checks over the numbers and the wording of the deliverables."""
import json, re, sys
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
import pymupdf
from openpyxl import load_workbook
from smpf_mas import integrity as integ, scoring
from smpf_mas.views import current_approval
RUN = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
v = integ.ReadOnlyView(RUN); ap4 = current_approval(v, "G4"); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
rows = pri["requirements"]; res = {}
# (a) non-fully-compensatory property on the real data and by construction
res["M_zero_when_S_zero_or_Q_zero"] = all((r["step12_multiplicative_joint_strength"] == 0) == (r["qfd_normalized"] == 0 or r["soc_weighted"] == 0) for r in rows)
res["high_Q_low_S_examples"] = sorted([(r["requirement_id"], round(r["qfd_normalized"], 3), round(r["soc_weighted"], 3), round(r["step12_multiplicative_joint_strength"], 3),
                                        round(r["step13_weighted_additive_score"], 3), r["multiplicative_rank"], r["weighted_additive_rank"]) for r in rows if r["qfd_normalized"] >= .9 and r["soc_weighted"] <= .4], key=lambda x: x[5])
syn = scoring.integrate({"A": 1.0, "B": 0.5}, {"A": 0.0, "B": 0.5}, {"alpha": .5, "beta": .5})
res["synthetic_Q1_S0_M"] = {r["requirement_id"]: [r["step12_multiplicative_joint_strength"], r["step13_weighted_additive_score"]] for r in syn}
res["zero_Q"] = sorted(r["requirement_id"] for r in rows if r["qfd_normalized"] == 0)
# (b)(c)(d) wording scan: strings in the workbook and the PDF
txt = []
wb = load_workbook(RUN + "/exports/SMPF_Results_DRAFT.xlsx", read_only=True, data_only=True)
for ws in wb.worksheets:
    for r in ws.iter_rows(values_only=True):
        for c in r:
            if isinstance(c, str) and len(c) > 8: txt.append((ws.title, c))
pdf = pymupdf.open(RUN + "/exports/SMPF_Quality_House_DRAFT.pdf")
for i, p in enumerate(pdf, 1): txt.append((f"pdf p{i}", p.get_text()))
pat = {"superiority": r"(乘法|M)[^。]{0,12}(優於|較佳|最佳|最優|更好|更可靠|普遍優)|universally superior|best method",
       "worthless": r"沒有價值|毫無價值|無價值", "validated_claim": r"已驗證有效|證實有效|已實證|empirically validated",
       "formal_claim": r"正式核准|officially approved"}
hits = {k: [] for k in pat}
for where, t in txt:
    for k, rx in pat.items():
        for m in re.finditer(rx, t):
            ctx = re.sub(r"\s+", " ", t[max(0, m.start() - 25): m.end() + 25]); hits[k].append((where, ctx))
res["wording_hits"] = {k: v_[:8] for k, v_ in hits.items()}
need = {"relative_min_note": r"相對零值|最低者（不是沒有價值）|不是沒有價值", "P_supplementary": r"補充敏感度分析|敏感度分析", "M_primary": r"主要聯合排序|主要排序", "not_empirical": r"非實證|不是研究結果|非正式結果"}
res["required_wording_present"] = {k: any(re.search(rx, t) for _, t in txt) for k, rx in need.items()}
res["formal_claim_context_ok"] = all(("不得" in c or "不是" in c or "never" in c.lower() or "非" in c) for _, c in hits["formal_claim"])
json.dump(res, open("/Users/adat/SMPF-MAS-v1/round6/audit/a15_interpretation.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, default=str)[:2800])

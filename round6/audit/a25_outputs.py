"""Round 6 AUDIT 25: PDF / Excel / metadata consistency against the run (read-only)."""
import json, re, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
import pymupdf
from openpyxl import load_workbook
from smpf_mas import integrity as integ
from smpf_mas.views import current_approval
RUN = sys.argv[1] if len(sys.argv) > 1 else "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/Users/adat/SMPF-MAS-v1/round6/audit/a25_outputs.json"
pdf = pymupdf.open(RUN + "/exports/SMPF_Quality_House_DRAFT.pdf"); texts = [p.get_text() for p in pdf]
wb = load_workbook(RUN + "/exports/SMPF_Results_DRAFT.xlsx", read_only=True, data_only=True)
res = {"pdf_pages": len(texts), "sheets": len(wb.sheetnames)}
flat = [re.sub(r"\s+", "", t) for t in texts]
# 1. version labels per page
ver = {}
for i, t in enumerate(flat, 1):
    found = sorted(set(re.findall(r"v0\.\d+(?:\.\d+)?(?:-dev)?", t)) | set(re.findall(r"引擎\d+\.\d+\.\d+|engine\d+\.\d+\.\d+|Engine\d+\.\d+\.\d+", t)))
    if found: ver[i] = found
res["version_strings_by_page"] = ver
res["pages_mentioning_v0.10.7"] = [i for i, t in enumerate(flat, 1) if "v0.10.7" in t]
res["pages_mentioning_v0.10.10"] = [i for i, t in enumerate(flat, 1) if "v0.10.10" in t]
res["context_v0.10.7"] = {i: re.findall(r".{30}v0\.10\.7.{40}", re.sub(r"\n", "", texts[i - 1]))[:2] for i in res["pages_mentioning_v0.10.7"][:6]}
# 2. same case / revision / run
v = integ.ReadOnlyView(RUN)
info = json.load(open(RUN + "/run.json"))
res["run_id"] = info["run_id"]; res["engine_at_creation"] = info["engine_version"]
sb = json.load(open(RUN + "/sandbox.json")); res["sandbox_label"] = sb["label"]; res["sandbox_forked_engine"] = sb["engine_version"]
footer_ids = set(re.findall(r"REV-\d+-[0-9A-F]{8}", "".join(flat))); res["revision_ids_in_pdf"] = sorted(footer_ids)
rows = list(wb["說明"].iter_rows(values_only=True)); rev_x = set()
for ws in wb.worksheets[:6]:
    for r in ws.iter_rows(values_only=True):
        for c in r:
            if isinstance(c, str):
                rev_x |= set(re.findall(r"REV-\d+-[0-9A-F]{8}", c))
res["revision_ids_in_xlsx_first_sheets"] = sorted(rev_x)
res["sandbox_label_in_pdf_footer"] = any(sb["label"] in t for t in flat) or any("SANDBOX" in t.upper() for t in flat)
res["export_unique_run_label_includes_sandbox_label"] = any(sb["label"].replace("-", "") in t for t in flat)
# 3. UR / DR sets
ap1, ap2, ap3, ap4 = (current_approval(v, g) for g in ("G1", "G2", "G3", "G4"))
urs = sorted(ap1["approved_need_ids"]); drs = sorted(ap2["active_requirement_ids"])
ws = wb["使用者需求UR"]; xur = sorted({r[0] for r in ws.iter_rows(values_only=True) if r and re.match(r"^UR\d+$", str(r[0]))})
ws = wb["設計要求DR"]; xdr = sorted({r[0] for r in ws.iter_rows(values_only=True) if r and re.match(r"^DR\d+$", str(r[0]))})
res["xlsx_UR_set_equal"] = xur == urs; res["xlsx_DR_set_equal"] = xdr == drs
allflat = "".join(flat)
res["pdf_mentions_all_URs"] = all(u in allflat for u in urs); res["pdf_mentions_all_DRs"] = all(d in allflat for d in drs)
# 4. matrix, k, S, Q, M, P, rank agreement (Excel literal cells vs the stored calculations)
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"]); rows_ = {r["requirement_id"]: r for r in pri["requirements"]}
ws = wb["QFD矩陣"]; mr = list(ws.iter_rows(values_only=True)); hdr = [str(h or "").split("\n")[0] for h in mr[0]]
k_x = {}; rel_x = {}
for r in mr[1:]:
    if r and str(r[0] or "").startswith("UR"):
        k_x[r[0]] = r[2]
        for j, h in enumerate(hdr):
            if h.startswith("DR") and isinstance(r[j], (int, float)): rel_x[(r[0], h)] = r[j]
k_db = {r["need_id"]: r["score"] for r in c2["importance_used"]}; rel_db = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}
res["xlsx_k_equal"] = all(k_x.get(n) == k_db[n] for n in k_db); res["xlsx_matrix_equal"] = rel_x == rel_db and len(rel_x) == 1056
ws = wb["三種排序"]; rk = {}
for r in ws.iter_rows(values_only=True):
    if r and str(r[0] or "").startswith("DR") and len(r) > 8 and r[1] is not None:
        try: rk[r[0]] = [float(r[1]), float(r[2]), float(r[3]), float(r[4]), int(r[5]), int(r[6]), int(r[7])]
        except (TypeError, ValueError): pass
ok = {"Q": True, "S": True, "M": True, "P": True, "rankQ": True, "rankM": True, "rankP": True}
for rid, x in rk.items():
    db = rows_[rid]
    if abs(x[0] - db["qfd_normalized"]) > 1e-9: ok["Q"] = False
    if abs(x[1] - db["soc_weighted"]) > 1e-9: ok["S"] = False
    if abs(x[2] - db["step12_multiplicative_joint_strength"]) > 1e-9: ok["M"] = False
    if abs(x[3] - db["step13_weighted_additive_score"]) > 1e-9: ok["P"] = False
    if x[4] != db["qfd_only_rank"]: ok["rankQ"] = False
    if x[5] != db["multiplicative_rank"]: ok["rankM"] = False
    if x[6] != db["weighted_additive_rank"]: ok["rankP"] = False
res["xlsx_rankings_agree_with_run"] = {"n_rows": len(rk), **ok}
# PDF main-page numbers: Q, S, M for DR17 and DR08 appear
main = "".join(flat[:1])
res["pdf_top1_value_present"] = f"{rows_['DR17']['step12_multiplicative_joint_strength']:.3f}" in main or f"{rows_['DR17']['step12_multiplicative_joint_strength']:.4f}" in main
# 5. SOC source label consistency (the legacy SOC sheet vs the provenance sheet)
ws = wb["SOC"]; legacy = {}
for r in ws.iter_rows(values_only=True):
    if r and str(r[0] or "").startswith("DR") and r[-1]: legacy[r[0]] = str(r[-1])
ws = wb["SOC來源狀態"]; prov = collections.defaultdict(dict)
for r in ws.iter_rows(values_only=True):
    if r and str(r[0] or "").startswith("DR"): prov[r[0]][r[1]] = str(r[3] or "")
sim_cells = [(d, dim) for d, x in prov.items() for dim, lab in x.items() if "SIMULATED" in lab or "模擬" in lab]
res["soc_simulated_cells_in_provenance_sheet"] = len(sim_cells)
abbr = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
mislabelled = [(d, dim) for d, dim in sim_cells if f"{abbr[dim]} 人工審查" in legacy.get(d, "")]
res["soc_sheet_simulated_labelled_human_review"] = mislabelled
# 6. current issue states / risk registry / gate state consistent between sheets
ws = wb["G2放行與議題生命週期"]; a1 = str(ws["A1"].value)
res["release_header"] = a1
ws = wb["Gate有效性"]; res["gate_validity_sheet"] = [[str(c)[:30] for c in r[:5]] for r in ws.iter_rows(values_only=True) if r and r[0] in ("G1", "G2", "G3", "G4")]
ws = wb["強制設計審查"]; res["mandatory_rows"] = sum(1 for r in ws.iter_rows(values_only=True) if r and str(r[0] or "").startswith("MR-"))
res["pdf_mentions_10_reviews"] = any("10項強制" in t or "強制審查" in t for t in flat)
ws = wb["議題治理分類"]; gov = collections.Counter(r[5] for r in ws.iter_rows(values_only=True) if r and r[0] and str(r[0]).startswith("QI-")); res["governance_counts_sheet"] = dict(gov)
v.close()
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, default=str)[:3800])

"""Round 6: deterministic validation of the audit agents' outputs (ids exist, scales valid, every item answered, quotations verbatim)."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import csi

base = Path("/Users/adat/SMPF-MAS-v1/round6/agent_tasks")
name = sys.argv[1]
pk = json.load(open(base / name / "task.json")); out_p = base / name / "output.json"
errs = []
try:
    out = json.load(open(out_p))
except Exception as exc:
    print("UNPARSEABLE", exc); sys.exit(1)
inp = pk["inputs"]
evid = {e["evidence_id"]: e for e in inp["evidence"]}
ur_ids = {u["need_id"] for u in inp["urs"]}; dr_ids = {d["requirement_id"] for d in inp.get("drs", [])}
ev_full = {}
import glob
src = json.load(open("/Users/adat/SMPF-MAS-v1/data/intake/DEV2_AC_INTERVIEW8/DEV2_AC_INTERVIEW8.bundle.json"))["original_evidence"]
ev_full = {e["evidence_id"]: e for e in src}
text = json.dumps(out, ensure_ascii=False)
if re.search(r"\d{8,}", text): errs.append("8+ digit run in output")
internal = [u["text"] for u in inp["urs"]] + [d.get("requirement_text") or "" for d in inp.get("drs", [])]
for d in inp.get("drs", []):
    internal += [str(d.get(k) or "") for k in ("core_name", "design_objective", "functional_objective", "principal_requirement", "trigger_context", "system_behavior", "observable_result")]
    internal += [str(x) for x in d.get("verification_criteria") or []]
    internal += [str(a.get("assumption") or "") for a in d.get("design_assumptions") or []]
    internal += [str(t.get("assumption") or "") for t in d.get("technical_assumptions") or []]
for code, subj, msg, _e, _c in csi.quote_findings(out, ev_full, attribution=csi.ATTR_EVIDENCE, internal=internal):
    if code in ("QUOTE_NOT_IN_EVIDENCE", "QUOTE_SOURCE_MISATTRIBUTED", "QUOTE_UNATTRIBUTED_NOT_FOUND"):
        errs.append(f"{code} {subj}: {msg[:140]}")
def eids(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if k.endswith("evidence_ids") and isinstance(v, list):
                for e in v:
                    if e not in evid: errs.append(f"unknown evidence {e} at {path}/{k}")
            elif k == "evidence_ids_by_need" and isinstance(v, dict):
                for lst in v.values():
                    for e in lst:
                        if e not in evid: errs.append(f"unknown evidence {e} at {path}/{k}")
            else: eids(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, x in enumerate(o): eids(x, f"{path}[{i}]")
eids(out)
def need_all(key, idkey, ids, label=None):
    got = [x.get(idkey) for x in out.get(key, [])] if isinstance(out.get(key), list) else []
    miss = sorted(ids - set(got)); extra = sorted(set(got) - ids)
    if miss: errs.append(f"{key}: missing {miss[:10]}{'…' if len(miss)>10 else ''}")
    if extra: errs.append(f"{key}: unknown {extra[:5]}")
    if len(got) != len(set(got)): errs.append(f"{key}: duplicates")
if name == "r6_A_need_audit":
    need_all("classification", "need_id", ur_ids); need_all("split_merge", "need_id", ur_ids); need_all("k_audit", "need_id", ur_ids)
    unc = set(inp["uncited_evidence_ids"]); need_all_u = [x.get("evidence_id") for x in (out.get("completeness") or {}).get("uncited_evidence_review", [])]
    if unc - set(need_all_u): errs.append(f"uncited_evidence_review missing {sorted(unc - set(need_all_u))[:6]}")
    for x in out.get("k_audit", []):
        k = x.get("proposed_k")
        if k is not None and (isinstance(k, bool) or k not in (1, 2, 3, 4, 5)): errs.append(f"k_audit {x.get('need_id')} invalid proposed_k {k}")
        own = {e for u in inp["urs"] if u["need_id"] == x.get("need_id") for e in u["evidence_ids"]}
        off = set(x.get("evidence_ids") or []) - own
        if off: errs.append(f"k_audit {x.get('need_id')} evidence off the UR's own: {sorted(off)}")
        if k is not None and not x.get("evidence_ids"): errs.append(f"k_audit {x.get('need_id')} k without evidence")
    for x in out.get("classification", []):
        a = x.get("audit") or {}
        if a.get("experience_level") not in ("visceral", "behavioral", "reflective") or a.get("design_category") not in ("form", "function", "use", "emotion"):
            errs.append(f"classification {x.get('need_id')} invalid audit classes {a}")
elif name == "r6_B_dr_coverage_audit":
    need_all("dr_quality", "requirement_id", dr_ids); need_all("coverage", "need_id", ur_ids)
    for x in out.get("coverage", []):
        if x.get("requirement_coverage") not in ("FULL", "PARTIAL", "UNADDRESSED", "UNCERTAIN"): errs.append(f"coverage {x.get('need_id')} invalid status")
        if x.get("technical_feasibility") not in ("untested", "documented_assumption", "supported", "unknown"): errs.append(f"coverage {x.get('need_id')} invalid feasibility")
        if x.get("specification_completeness") not in ("complete", "partial", "incomplete"): errs.append(f"coverage {x.get('need_id')} invalid spec")
        if x.get("product_effectiveness") not in ("not_tested", "supported", "unknown"): errs.append(f"coverage {x.get('need_id')} invalid effectiveness")
        for r in x.get("supporting_requirement_ids") or []:
            if r not in dr_ids: errs.append(f"coverage {x.get('need_id')} unknown DR {r}")
elif name == "r6_C_matrix_roof_audit":
    sb = {(r.split("|")[0], r.split("|")[1]) for r in inp["stage_b_pairs"]}
    got = {(x.get("requirement_id"), x.get("need_id")) for x in out.get("stage_b_verdicts", [])}
    if sb - got: errs.append(f"stage_b_verdicts missing {len(sb - got)} pairs")
    nz = {(x["requirement_id"], x["need_id"]) for x in inp["nonzero_relations"]}
    gn = {(x.get("requirement_id"), x.get("need_id")) for x in out.get("nonzero_review", [])}
    if nz - gn: errs.append(f"nonzero_review missing {len(nz - gn)}")
    for sec in ("stage_b_verdicts", "additional_candidates", "nonzero_review"):
        for x in out.get(sec, []):
            for fld in ("proposed_strength", "alternative_strength"):
                if x.get(fld) is not None and x.get(fld) not in (0, 1, 3, 5, 7, 9): errs.append(f"{sec} invalid {fld} {x.get(fld)}")
            if x.get("requirement_id") not in dr_ids or x.get("need_id") not in ur_ids: errs.append(f"{sec} unknown ids {x.get('requirement_id')}|{x.get('need_id')}")
    rp = {f"{min(r['requirement_a'], r['requirement_b'])}~{max(r['requirement_a'], r['requirement_b'])}" for r in inp["roof_pairs"]}
    gr = {x.get("pair") for x in out.get("roof_review", [])}
    if rp - gr: errs.append(f"roof_review missing {sorted(rp - gr)[:6]}")
elif name in ("r6_D2_soc_audit",):
    for x in out.get("soc_review", []):
        if x.get("verdict") not in ("consistent", "inconsistent", "uncertain"): errs.append("soc_review invalid verdict")
    n_vals = sum(1 for c in inp["soc_ai_candidates"] for d, v in (c.get("ai_candidate_ratings") or {}).items() if v is not None)
    if len(out.get("soc_review", [])) < n_vals: errs.append(f"soc_review has {len(out.get('soc_review', []))} of {n_vals} valued cells")
elif name == "r6_D_soc_risk_audit":
    need_all("risk_classification", "requirement_id", {d["requirement_id"] for d in inp["drs"]})
elif name in ("r6_E_independent_recheck", "r6_E2_roof_recheck"):
    refs = [i["ref"] for i in inp["items"]]; got = [v.get("ref") for v in out.get("verdicts", [])]
    if set(refs) - set(got): errs.append(f"missing refs {sorted(set(refs)-set(got))[:6]}")
    if set(got) - set(refs): errs.append(f"unknown refs {sorted(set(got)-set(refs))[:6]}")
    if len(got) != len(set(got)): errs.append("duplicate refs")
    for v in out.get("verdicts", []):
        if v.get("verdict") not in ("agree", "disagree", "uncertain"): errs.append(f"{v.get('ref')} invalid verdict")
print(name, "OK" if not errs else "REFUSED", len(errs))
for e in errs[:30]: print(" -", e)

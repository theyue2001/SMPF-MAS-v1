"""Round 6: deterministic validation of the audit agents' outputs (ids exist, scales valid, every item answered, quotations verbatim)."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import csi

base = Path("/Users/adat/SMPF-MAS-v1/round6b/agent_tasks")
name = sys.argv[1]
pk = json.load(open(base / name / "task.json")); out_p = base / name / "output.json"
errs = []
try:
    out = json.load(open(out_p))
except Exception as exc:
    print("UNPARSEABLE", exc); sys.exit(1)
inp = pk["inputs"]
evid = {e["evidence_id"]: e for e in inp["evidence"]}
ur_ids = {u["need_id"] for u in inp.get("urs", inp.get("items", []))}; dr_ids = {d["requirement_id"] for d in inp.get("drs", [])}
ev_full = {}
import glob
src = json.load(open("/Users/adat/SMPF-MAS-v1/data/intake/DEV2_AC_INTERVIEW8/DEV2_AC_INTERVIEW8.bundle.json"))["original_evidence"]
ev_full = {e["evidence_id"]: e for e in src}
text = json.dumps(out, ensure_ascii=False)
if re.search(r"\d{8,}", text): errs.append("8+ digit run in output")
internal = [u.get("text") or "" for u in inp.get("urs", inp.get("items", [])) if isinstance(u, dict)] + [d.get("requirement_text") or "" for d in inp.get("drs", [])]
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
def need_all(key, idkey, ids):
    got = [x.get(idkey) for x in out.get(key, [])] if isinstance(out.get(key), list) else []
    miss = sorted(ids - set(got)); extra = sorted(set(got) - ids)
    if miss: errs.append(f"{key}: missing {miss}")
    if extra: errs.append(f"{key}: unknown {extra}")
    if len(got) != len(set(got)): errs.append(f"{key}: duplicates")
if name == "r6b_K_k_reassessment":
    need_all("items", "need_id", {i["need_id"] for i in inp["items"]})
    for x in out.get("items", []):
        if x.get("proposed_k") not in (1, 2, 3, 4, 5, None) or isinstance(x.get("proposed_k"), bool): errs.append(f"{x.get('need_id')}: invalid proposed_k {x.get('proposed_k')!r}")
        if x.get("evidence_type") not in ("states_consequence", "states_minor_preference", "only_current_strength", "only_future_wish", "conflicting", "no_information"): errs.append(f"{x.get('need_id')}: invalid evidence_type")
        if x.get("proposed_k") == 1 and x.get("evidence_type") not in ("states_minor_preference",): errs.append(f"{x.get('need_id')}: k=1 without positive evidence of a minor preference")
elif name == "r6b_R_r_reassessment":
    got = [(c.get("requirement_id"), c.get("need_id")) for c in out.get("cells", [])]
    want = [(i["requirement_id"], i["need_id"]) for i in inp["items"]]
    if set(want) - set(got): errs.append(f"cells missing {sorted(set(want)-set(got))}")
    if set(got) - set(want): errs.append(f"cells unknown {sorted(set(got)-set(want))}")
    if len(got) != len(set(got)): errs.append("cells duplicates")
    for c in out.get("cells", []):
        if c.get("recommended_r") not in (0, 1, 3, 5, 7, 9) or isinstance(c.get("recommended_r"), bool): errs.append(f"{c.get('requirement_id')}x{c.get('need_id')}: invalid recommended_r")
print(name, "OK" if not errs else "REFUSED", len(errs))
for e in errs[:30]: print(" -", e)

"""Round 6 AUDIT 01 (evidence integrity, deterministic): source bundle vs the run's stored evidence vs every citation."""
import json, hashlib, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, csi
from smpf_mas.views import current_approval

R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
src = {e["evidence_id"]: e for e in json.load(open("/Users/adat/SMPF-MAS-v1/data/intake/DEV2_AC_INTERVIEW8/DEV2_AC_INTERVIEW8.bundle.json"))["original_evidence"]}
v = integ.ReadOnlyView(R5)
run_ev = {e["evidence_id"]: e for e in v.get("input/evidence")}
res = {"source_items": len(src), "run_items": len(run_ev)}
# 1. source vs stored: text identity, hash, participant, locator
mism = []
for eid, s in src.items():
    r = run_ev.get(eid)
    if r is None:
        mism.append((eid, "missing in run")); continue
    if r["text"] != s["text"]: mism.append((eid, "text differs"))
    if r["participant_id"] != s["participant_id"]: mism.append((eid, "participant differs"))
    if r["source_locator"] != s["source_locator"]: mism.append((eid, "locator differs"))
    if hashlib.sha256(s["text"].encode()).hexdigest() != s.get("content_sha256"): mism.append((eid, "content_sha256 does not match text"))
res["source_vs_run_mismatches"] = mism
res["participants"] = dict(sorted(collections.Counter(s["participant_id"] for s in src.values()).items()))
# duplicates
dup = collections.defaultdict(list)
for eid, s in src.items(): dup[s["text"].strip()].append(eid)
res["duplicated_text"] = [ids for ids in dup.values() if len(ids) > 1]
# 2. citations
ap1, ap2, ap3 = current_approval(v, "G1"), current_approval(v, "G2"), current_approval(v, "G3")
env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]); env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
approved = set(ap1["approved_need_ids"])
needs = [n for n in env1["needs"] if n["need_id"] in approved]
active = set(ap2["active_requirement_ids"])
cit = collections.defaultdict(lambda: collections.defaultdict(set))
for n in needs:
    for e in n.get("evidence_ids") or []: cit[e]["UR"].add(n["need_id"])
for r in env2["requirements"]:
    if r["requirement_id"] in active:
        for e in r.get("evidence_ids") or []: cit[e]["DR"].add(r["requirement_id"])
for d in env2["dr_details"]:
    for e in (d.get("evidence_basis") or {}).get("user_evidence_ids") or []: cit[e]["DR_basis"].add(d["requirement_id"])
for n in env2.get("relation_notes") or []:
    for e in n.get("evidence_ids") or []: cit[e]["relation_note"].add(f"{n['requirement_id']}|{n['need_id']}")
soc = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"])
for a in soc.get("assessments") or []:
    for dr in (a.get("dimension_rationales") or []):
        for e in dr.get("evidence_ids") or []: cit[e]["SOC"].add(a["requirement_id"])
hum = v.get("human/importance") or []
for h in hum:
    for e in h.get("evidence_ids") or []: cit[e]["k"].add(h["need_id"])
cited_any = set(cit)
cited_ur = {e for e in cit if cit[e].get("UR")}
res["n_UR"] = len(needs); res["n_DR"] = len(active)
res["cited_by_any_artifact"] = len(cited_any); res["cited_by_UR"] = len(cited_ur)
res["cited_unknown_ids"] = sorted(cited_any - set(src))
res["uncited_by_UR"] = sorted(set(src) - cited_ur)
res["uncited_by_any"] = sorted(set(src) - cited_any)
res["reuse_across_URs"] = {e: sorted(cit[e]["UR"]) for e in cit if len(cit[e].get("UR", ())) > 1}
# 3. evidence audit statuses (v0.10.8)
ea = {x["evidence_id"]: x for x in env1.get("evidence_audit") or []}
res["evidence_audit_n"] = len(ea)
res["evidence_audit_status_counts"] = dict(collections.Counter(x["status"] for x in ea.values()))
res["audit_missing_ids"] = sorted(set(src) - set(ea))
res["uncited_by_UR_audit_status"] = {e: (ea.get(e) or {}).get("status") for e in res["uncited_by_UR"]}
res["psych_signal_not_carried"] = [e for e in res["uncited_by_UR"] if (ea.get(e) or {}).get("psychological_support_signal")]
# 4. quote check over every agent-written text carrying quotation marks
internal = [n.get("text") or "" for n in needs] + [r.get("requirement_text") or "" for r in env2["requirements"]]
findings = []
for label, obj in (("G1 needs", env1), ("G2 requirements", env2), ("G3 soc", soc)):
    for code, subj, msg, _e, _c in csi.quote_findings(obj, run_ev, attribution=csi.ATTR_EVIDENCE, internal=internal):
        findings.append((label, code, subj, msg[:160]))
res["quote_findings"] = findings
# 5. per-evidence table
rows = []
for eid, s in sorted(src.items()):
    q, _, a = s["text"].partition("\n回答：")
    rows.append({"evidence_id": eid, "participant": s["participant_id"], "locator": s["source_locator"], "question": q.replace("問題：", "")[:60], "answer": a[:90],
                 "audit_status": (ea.get(eid) or {}).get("status"), "urs": sorted(cit[eid]["UR"]) if eid in cit else [],
                 "drs": sorted(cit[eid]["DR"] | cit[eid]["DR_basis"]) if eid in cit else []})
res["table"] = rows
json.dump(res, open("/Users/adat/SMPF-MAS-v1/round6/audit/a01_evidence.json", "w"), ensure_ascii=False, indent=1)
print({k: (v_ if not isinstance(v_, (list, dict)) or len(str(v_)) < 300 else f"<{len(v_)} items>") for k, v_ in res.items() if k != "table"})

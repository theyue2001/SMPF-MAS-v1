"""Round 6 AUDIT 19 / 20: gate history vs current validity, who decided what (real vs simulated), k / SOC review claims."""
import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, dependency, evaluation_mode as em, g2_audit
from smpf_mas.util import read_json
R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
PARENT = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/B1/RUN-20261121T080323-802c96"
info = dict(read_json(R5 + "/run.json"), _run_dir=R5)
res = {}
for label, d in (("R5_final", R5), ("formal_parent", PARENT)):
    v = integ.ReadOnlyView(d)
    fork = em.sandbox_fork_time(v)
    decs = []
    for x in v.get("human/decisions") or []:
        pl = x.get("payload") or {}
        decs.append({"request_id": x.get("request_id"), "decision": x.get("decision"), "reviewer_id": x.get("reviewer_id"), "reviewer_role": x.get("reviewer_role"),
                     "channel": x.get("channel"), "decided_at": x.get("decided_at"), "payload_keys": sorted(pl)[:6],
                     "instruction_source": x.get("instruction_source"), "has_instruction_text": bool(x.get("instruction_text")),
                     "simulated_role": em.is_simulated_decision(x), "after_fork": bool(fork and str(x.get("decided_at") or "") > str(fork))})
    res[label] = {"fork_time": fork, "n_decisions": len(decs),
                  "by_role_channel": {str(k_): n for k_, n in collections.Counter((x["reviewer_role"], x["channel"]) for x in decs).items()},
                  "by_reviewer": dict(collections.Counter(x["reviewer_id"] for x in decs)),
                  "simulated_or_after_fork": sum(1 for x in decs if x["simulated_role"] or x["after_fork"]),
                  "decisions": decs}
    if label == "R5_final":
        ap = {g: v.get(f"approved/{g}") for g in ("G1", "G2", "G3", "G4")}
        res["approvals"] = {g: {"version": v.latest_version(f"approved/{g}"), "keys": sorted(a)[:12], "simulated_decision": a.get("simulated_decision"),
                                "pilot_sandbox": a.get("pilot_sandbox"), "revalidation": a.get("revalidation"), "post_run_correction": bool(a.get("post_run_correction")),
                                "waived": len(a.get("waived_issue_ids") or [])} for g, a in ap.items()}
        hist = []
        for g in ("G1", "G2", "G3", "G4"):
            for n in range(1, (v.latest_version(f"approved/{g}") or 0) + 1):
                e = v.get_entry(f"approved/{g}", n); p = e["payload"]
                hist.append({"gate": g, "version": n, "created_at": e.get("created_at"), "simulated": p.get("simulated_decision"), "superseded": p.get("superseded"),
                             "basis": "revalidation" if p.get("revalidation") else ("post_run_correction" if p.get("post_run_correction") else "gate_pass"),
                             "has_fingerprints": bool(p.get("dependency_fingerprints"))})
        res["approval_history"] = hist
        res["gate_validity"] = [{k: g[k] for k in ("gate", "historical_passed", "approved_ref", "state", "changed")} for g in dependency.gate_validity(v)]
        # k review claims
        hum = {h["need_id"]: h for h in v.get("human/importance") or []}
        ks = collections.Counter(); rows = []
        for n, h in sorted(hum.items()):
            ph = h.get("provenance") == "human_entry" and h.get("ai_candidate_score") is None and "研究者規則" in str(h.get("review_note") or "")
            ks[(h.get("provenance"), h.get("rater_role"), ph)] += 1
            rows.append({"need_id": n, "k": h["score"], "provenance": h.get("provenance"), "rater_role": h.get("rater_role"), "rated_at": h.get("rated_at"),
                         "placeholder": ph, "has_evidence": bool(h.get("evidence_ids")), "ai_candidate_score": h.get("ai_candidate_score")})
        res["k_review"] = {"n": len(hum), "by_provenance_role_placeholder": {str(k_): n for k_, n in ks.items()}, "rows": rows,
                           "evidence_derived_reviewed": sum(1 for r in rows if not r["placeholder"] and r["has_evidence"]), "placeholders": sum(1 for r in rows if r["placeholder"]),
                           "placeholder_ids": [r["need_id"] for r in rows if r["placeholder"]]}
        # SOC review claims
        rev = v.get("human/G3/soc_review")
        n = v.latest_version("human/G3/soc_review") or 0
        cells = collections.Counter()
        for ver in range(1, n + 1):
            doc = v.get("human/G3/soc_review", ver) or {}
            for r in doc.get("ratings") or doc.get("soc_rating_review") or []:
                cells[(r.get("basis"), r.get("reviewer_role") or doc.get("reviewer_role"))] += 1
        res["soc_review_versions"] = n
        res["soc_review_cells_by_basis"] = {str(k_): c for k_, c in cells.items()}
        # request/decision of the method decision and weights
        for key in ("human/method_decision", "human/weights"):
            try:
                res[key] = {k_: (v_ if not isinstance(v_, (dict, list)) else "…") for k_, v_ in (v.get(key) or {}).items()} if not isinstance(v.get(key), list) else [x.get("approved_by_role") for x in v.get(key)]
            except Exception as exc:
                res[key] = str(exc)
        mr = [(m["review_id"], m["state"], m["reviewer_role"]) for m in __import__("smpf_mas.mandatory_review", fromlist=["x"]).states(v)]
        res["mandatory"] = mr
        el = em.eligibility(v, info, integ.current_integrity(v, info))
        res["eligibility"] = {"label": el["label"], "dev_complete": el["development_completion"]["complete"], "formal": el["formal_eligibility"]["eligible"],
                              "reasons": el["formal_eligibility"]["reasons"], "release": (el["rules_v01010"] or {}).get("release", {}).get("state")}
    v.close()
json.dump(res, open("/Users/adat/SMPF-MAS-v1/round6/audit/a19_a20.json", "w"), ensure_ascii=False, indent=1, default=str)
r5 = res["R5_final"]
print(json.dumps({"R5_decisions": {k: r5[k] for k in ("n_decisions", "by_role_channel", "by_reviewer", "simulated_or_after_fork")},
                  "parent_decisions": {k: res["formal_parent"][k] for k in ("n_decisions", "by_role_channel", "by_reviewer", "simulated_or_after_fork")},
                  "approval_history": res["approval_history"], "gate_validity": res["gate_validity"], "k_review": {k_: v_ for k_, v_ in res["k_review"].items() if k_ != "rows"},
                  "soc_review": [res["soc_review_versions"], res["soc_review_cells_by_basis"]], "eligibility": res["eligibility"]}, ensure_ascii=False, default=str)[:6500])

#!/usr/bin/env python
"""build15 descriptive observations (pre-registration section 8), read from a COPY of a run folder.

    python analysis/b15_observe.py <run_copy> <out.json>

Collects, without judging:
- the core-need judgment of every UR in every stage-1 version (structure_needs / revise_needs / self_revise_needs);
- every v3 assessment item offered to the checker (independent QC in B1, self-check in A), the checker's verdicts
  and reasons, per item kind (prior_claim / inference / coverage_effect / counterevidence_removed);
- every finding code per check task, with the OTHER findings quoted in full;
- the R-A1 decisions, D-04 rounds, gate events and the stop event from the execution log.
"""
import glob
import json
import os
import sys
from collections import Counter

KINDS = ("prior_claim", "inference", "coverage_effect", "counterevidence_removed")
ANSWERS = {"prior_claim": "prior_claim_assessments", "inference": "inference_assessments",
           "coverage_effect": "coverage_effect_assessments",
           "counterevidence_removed": "counterevidence_removal_assessments"}


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def walk_items(x, out):
    if isinstance(x, dict):
        iid = x.get("item_id")
        if isinstance(iid, str) and iid.split(":", 1)[0] in KINDS:
            out.append(iid)
        for v in x.values():
            walk_items(v, out)
    elif isinstance(x, list):
        for v in x:
            walk_items(v, out)


def main(run, dest):
    res = {"run": os.path.basename(run.rstrip("/")), "core": [], "checks": [], "log": []}
    for d in sorted(glob.glob(os.path.join(run, "agent_tasks", "*"))):
        name = os.path.basename(d)
        outs = glob.glob(os.path.join(d, "output*.json"))
        if not outs or not os.path.exists(os.path.join(d, "task.json")):
            continue
        task, out = load(os.path.join(d, "task.json")), load(outs[0])
        if isinstance(out, dict) and out.get("ur_details") and out.get("needs"):
            texts = {n.get("need_id"): n.get("text") for n in out["needs"]}
            res["core"].append({"task": name, "urs": [
                {"ur": u.get("need_id"), "text": texts.get(u.get("need_id")),
                 "evidence_ids": next((n.get("evidence_ids") for n in out["needs"]
                                       if n.get("need_id") == u.get("need_id")), None),
                 **{k: (u.get("core_need") or {}).get(k) for k in ("is_core", "basis", "criterion_ids", "rationale")}}
                for u in out["ur_details"]]})
        offered = []
        walk_items(task.get("inputs") or task, offered)
        if isinstance(out, dict) and ("findings" in out or offered):
            a = out.get("r3_v2_assessments") or {}
            kinds = {}
            for k in KINDS:
                items = [i for i in offered if i.startswith(k + ":")]
                answers = a.get(ANSWERS[k]) or []
                if items or answers:
                    kinds[k] = {"offered": len(items), "answered": len(answers),
                                "verdicts": dict(Counter(x.get("verdict") for x in answers)),
                                "answers": answers}
            fs = out.get("findings") or []
            res["checks"].append({"task": name, "stage": out.get("stage"), "status": out.get("status"),
                                  "v3_items": kinds, "finding_codes": dict(Counter(f.get("code") for f in fs)),
                                  "other_findings": [f for f in fs if f.get("code") == "OTHER"]})
    keep = ("d04_round", "r3_a_handover", "run_stopped", "gate_decision", "gate_result", "gate_opened",
            "human_decision", "r3_redesign_exit", "self_check", "semantic_qc", "user_rating_export",
            "user_rating_import", "consensus_import", "r3_x05_sealed", "export", "r3_mandatory_review")
    with open(os.path.join(run, "execution_log.jsonl"), encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            t = e.get("event_type") or ""
            if t in keep or t.startswith(("gate", "r3_gov", "human", "qc", "consensus", "user_rating")):
                d = e.get("details") or {}
                if t in ("self_check", "semantic_qc"):
                    d = {k: d.get(k) for k in ("round", "version", "codes")}
                res["log"].append({"seq": e["seq"], "event": t, "stage": e.get("stage"), "gate": e.get("gate_id"),
                                   "status": e.get("status"), "decision": e.get("decision"),
                                   "reviewer_role": e.get("reviewer_role"), "details": d})
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    tot = Counter()
    for c in res["checks"]:
        for k, v in c["v3_items"].items():
            tot[k + ":offered"] += v["offered"]
            tot[k + ":answered"] += v["answered"]
    print(json.dumps({"core_versions": len(res["core"]), "checks": len(res["checks"]), "v3_totals": dict(tot),
                      "other_findings": sum(len(c["other_findings"]) for c in res["checks"]),
                      "log_events": len(res["log"])}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

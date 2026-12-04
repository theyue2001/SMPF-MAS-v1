#!/usr/bin/env python
"""build16 descriptive observations (pre-registration DECISION_POLICY section 8), read from a COPY of a run folder.

    python analysis/b16_observe.py <run_copy> <out.json>

Everything build15's b15_observe.py collects (items 1-7), plus item 8 (engine 0.29.1 corrections), without judging:
- the revision scope every revision packet carried (A: self_revise_*; B1: revise_* after a return):
  allowed_items, dependent_items, not_adopted_items, unresolved_subjects, pending_expansion_requests, base version;
- the scope fields of the execution log events return_to_domain_agent / r3_revision_scope_bound
  (whole_output_by, unresolved_subjects, pending_expansion_requests), r3_revision_refused, r3_scope_expansion_recorded;
- the baseline_version of every P-2 coverage_effect / P-4 counterevidence_removed item offered to a checker.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import b15_observe as b15  # noqa: E402


def find_scopes(x, out, path=""):
    if isinstance(x, dict):
        if "allowed_items" in x and ("dependent_items" in x or "issue_keys" in x):
            out.append({"at": path, **{k: x.get(k) for k in (
                "stage", "base_ref", "allowed_items", "dependent_items", "not_adopted_items", "unresolved_subjects",
                "pending_expansion_requests", "issue_keys")}})
            return
        for k, v in x.items():
            find_scopes(v, out, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            find_scopes(v, out, f"{path}[{i}]")


def find_baselines(x, out):
    if isinstance(x, dict):
        iid = x.get("item_id")
        if isinstance(iid, str) and iid.split(":", 1)[0] in ("coverage_effect", "counterevidence_removed"):
            out.append({"item_id": iid, "baseline_version": x.get("baseline_version"),
                        "version": x.get("version")})
        for v in x.values():
            find_baselines(v, out)
    elif isinstance(x, list):
        for v in x:
            find_baselines(v, out)


def main(run, dest):
    tmp = dest + ".b15.json"
    b15.main(run, tmp)
    res = b15.load(tmp)
    os.remove(tmp)
    scopes, items = [], []
    for d in sorted(glob.glob(os.path.join(run, "agent_tasks", "*"))):
        tp = os.path.join(d, "task.json")
        if not os.path.exists(tp):
            continue
        task = b15.load(tp)
        found = []
        find_scopes(task.get("inputs") or {}, found)
        for s in found:
            base = s.get("base_ref") or {}
            scopes.append({"task": os.path.basename(d), "at": s["at"], "stage": s.get("stage"),
                           "base_version": base.get("version"),
                           "allowed_items": s.get("allowed_items"), "dependent_items": s.get("dependent_items"),
                           "not_adopted_items": s.get("not_adopted_items"),
                           "unresolved_subjects": [u.get("subject") for u in s.get("unresolved_subjects") or []],
                           "pending_expansion_requests": [(p.get("request") or {}).get("item_id")
                                                          for p in s.get("pending_expansion_requests") or []],
                           "issue_count": len(s.get("issue_keys") or [])})
        offered = []
        find_baselines(task.get("inputs") or {}, offered)
        if offered:
            items.append({"task": os.path.basename(d), "items": offered})
    scope_events = []
    with open(os.path.join(run, "execution_log.jsonl"), encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            t = e.get("event_type") or ""
            if t in ("return_to_domain_agent", "r3_revision_scope_bound", "r3_revision_refused",
                     "r3_scope_expansion_recorded"):
                d = e.get("details") or {}
                rs = d.get("revision_scope") or d
                scope_events.append({"seq": e["seq"], "event": t, "gate": e.get("gate_id"), "stage": e.get("stage"),
                                     "allowed_items": rs.get("allowed_items"),
                                     "dependent_items": rs.get("dependent_items"),
                                     "whole_output_by": d.get("whole_output_by"),
                                     "unresolved_subjects": d.get("unresolved_subjects"),
                                     "pending_expansion_requests": d.get("pending_expansion_requests"),
                                     "out_of_scope_items": d.get("out_of_scope_items"),
                                     "requests": [r.get("item_id") for r in d.get("requests") or []] or None,
                                     "by": d.get("by")})
    res["eng_0_29_1"] = {"packet_scopes": scopes, "scope_events": scope_events, "v3_item_baselines": items}
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps({"packet_scopes": len(scopes), "scope_events": len(scope_events),
                      "all_scopes": sum(1 for s in scopes if s["allowed_items"] == "ALL"),
                      "v3_item_tasks": len(items)}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

"""Round 6 decision package: deterministic applicability check for researcher-approved decisions in a fresh DEVELOPMENT run.

    apply_check.py MANIFEST.json REF_STATE.json NEW_STATE.json [--out REPORT.json]

* only decisions with status "approved" AND a named approver AND a decision record id are considered; everything else is "not_applied"
  (pending decisions are never applied, never defaulted, never imputed);
* an operation is APPLICABLE only if its target in the new run is the same thing the researcher saw in the reference run
  (same UR text + evidence set; same DR text), otherwise NEEDS_RECONFIRMATION (the new run regenerated different content);
* k values must be integers 1-5 or null (null = the UR gets no k in the fresh run's G2, i.e. stays unrated; never 0; the engine's post-run-correction cannot set null); r values 0/1/3/5/7/9 or null.
It reads two state files made by extract_state.py and writes only the report. It does not touch any run or approval.
"""
import hashlib, json, sys

K_OK = {1, 2, 3, 4, 5}
R_OK = {0, 1, 3, 5, 7, 9}


def _h(*parts):
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]


def ur_fp(state):
    return {u["need_id"]: _h(u["text"], ",".join(sorted(u["evidence_ids"]))) for u in state["urs"]}


def dr_fp(state):
    return {d["requirement_id"]: _h(d["text"]) for d in state["drs"]}


def check_value(op):
    kind, val = op.get("op"), op.get("value")
    if kind == "set_k":
        if val is None:
            return None
        if isinstance(val, bool) or not isinstance(val, int) or val not in K_OK:
            return f"k must be an integer 1-5 or null (got {val!r}); 0 and strings are refused"
    elif kind == "set_r":
        if val is None:
            return None
        if isinstance(val, bool) or not isinstance(val, int) or val not in R_OK:
            return f"r must be one of 0/1/3/5/7/9 or null (got {val!r})"
    else:
        return f"unsupported operation {kind!r}"
    return None


def evaluate(manifest, ref, new):
    ur_ref, ur_new, dr_ref, dr_new = ur_fp(ref), ur_fp(new), dr_fp(ref), dr_fp(new)
    rows = []
    for d in manifest["decisions"]:
        base = {"decision": d["id"], "status": d.get("status")}
        if d.get("status") != "approved":
            rows.append({**base, "result": "not_applied", "why": "decision is not approved (pending decisions are never applied)"}); continue
        if not (d.get("approved_by") and d.get("decision_record_id")):
            rows.append({**base, "result": "refused", "why": "approved without a named approver and decision record id"}); continue
        for op in d.get("ops") or []:
            row = {**base, "op": op.get("op"), "target": op.get("need_id") or op.get("requirement_id"), "value": op.get("value")}
            bad = check_value(op)
            if bad:
                rows.append({**row, "result": "refused", "why": bad}); continue
            urs = [op["need_id"]] if op.get("need_id") else []
            drs = [op["requirement_id"]] if op.get("requirement_id") else []
            miss = [u for u in urs if u not in ur_new] + [r for r in drs if r not in dr_new]
            if miss:
                rows.append({**row, "result": "needs_reconfirmation", "why": f"{miss} not present in the new run"}); continue
            changed = [u for u in urs if ur_ref.get(u) != ur_new[u]] + [r for r in drs if dr_ref.get(r) != dr_new[r]]
            if changed:
                rows.append({**row, "result": "needs_reconfirmation", "why": f"{changed}: content differs from what the researcher reviewed"}); continue
            rows.append({**row, "result": "applicable", "why": "target identical to the reviewed reference"})
    summ = {}
    for r in rows:
        summ[r["result"]] = summ.get(r["result"], 0) + 1
    return {"summary": summ, "rows": rows,
            "note": "applicable ≠ applied: the engine applies a value only through the researcher's own post-run-correction / G2 input in the fresh run."}


if __name__ == "__main__":
    man, a, b = (json.load(open(p)) for p in sys.argv[1:4])
    rep = evaluate(man, a, b)
    if "--out" in sys.argv:
        json.dump(rep, open(sys.argv[sys.argv.index("--out") + 1], "w"), ensure_ascii=False, indent=1)
    print(json.dumps(rep["summary"]))

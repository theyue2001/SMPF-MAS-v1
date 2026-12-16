"""Read-only root-cause trace of a recorded B1 G1 gate (engine 0.39.1 record, analysed with engine 0.40.0, 2026-12-16).

For the QC's own gate report of every attempt, say - per issue - WHICH condition of the recorded routing rule (B1-GEN2,
smpf_mas/r3_b1_general.py `kind`) made it a person's issue, and whether the relation that held it was structural or only
a free-text id. Also lists what the execution log recorded about each return (which agents were re-run) and how many
issues repeat the same item / evidence. Output: codes, subjects, ids and counts only - no issue text.

  python tools/replay/root_cause_trace.py <run_dir> <out.json>
"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from smpf_mas import r3_b1_general as g  # noqa: E402


def why_gen2(i: dict, open_: list, judged: bool) -> str:
    code = i["code"]
    if i["severity"] == "info" or i["resolution"] != "open":
        return "not_open"
    if not i.get("waivable") and i["severity"] == "escalate":
        return "non_waivable_by_rule (never routed)"
    if i["severity"] == "return":
        return "return_severity (agent path; stopped by the window)"
    if code in g.REVISE_FIRST:
        return "support_finding: never returned to the agent, a person from the first check"
    if code in g.GENERAL_REVISABLE or code == g.OTHER_CODE:
        return "general: revisable, carried at a budget stop"
    if code == g.CAP_DIRECT:
        blockers = [b["code"] + ":" + b["subject"] for b in open_ if b["code"] in g.CAP_BLOCKERS]
        return f"cascade: global blocker open anywhere in the gate ({','.join(blockers)})" if blockers else "carried (cap)"
    if code == g.FLAG_EVIDENCE:
        blockers = [b["code"] + ":" + b["subject"] for b in open_ if b["code"] in g.CAP_BLOCKERS]
        rel = g.related_major(i, open_)
        if rel:
            return "related_major (free-text ids)"
        if blockers:
            return f"cascade: global blocker open anywhere in the gate ({','.join(blockers)})"
        return "flag not judged (QC impact review)" if not judged else "carried"
    if code == g.CONFLICT_CODE or g.is_flag(code):
        rel = g.related_major(i, open_)
        if rel:
            structural = [r for r in rel if g.refs3(i) & g.refs3(r)]
            return ("related_major: structural relation too" if structural
                    else "related_major: ONLY through ids in free text") + " -> " + ",".join(
                        sorted({r["code"] + ":" + r["subject"] for r in rel}))[:140]
        return "flag/conflict not judged (QC impact review)" if not judged else "carried"
    return "other"


def main(argv):
    run_dir, out_path = argv[:2]
    db = sqlite3.connect(f"file:{run_dir}/memory.sqlite?mode=ro", uri=True)
    out = {"run_dir": run_dir, "attempts": []}
    pre = [(rid, ver) for rid, ver in db.execute("select id, version from entries where key='gate/G1/report' order by id")
           if ver % 2 == 1]
    for k, (rid, ver) in enumerate(pre, start=1):
        rep = json.loads(db.execute("select payload from entries where id=?", (rid,)).fetchone()[0])
        qrec = db.execute("select payload from entries where key='gate/G1/semantic_qc' and id<=? order by id desc limit 1",
                          (rid,)).fetchone()
        qrec = json.loads(qrec[0])
        open_ = [i for i in rep["issues"] if i["resolution"] == "open" and i["severity"] != "info"]
        rows = []
        for i in open_:
            rows.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"],
                         "severity": i["severity"], "waivable": bool(i.get("waivable")),
                         "evidence_ids": list(i.get("evidence_ids") or []), "why_gen2": why_gen2(i, open_, k < 3)})
        ev_sets = {}
        for i in open_:
            for e in g.refs3(i):
                if e.startswith("E"):
                    ev_sets.setdefault(e, []).append(i["issue_id"])
        shared = [e for e, ids in ev_sets.items() if len(ids) > 1]
        out["attempts"].append({
            "attempt": k, "qc_review": {"scope": qrec.get("scope"), "trigger": qrec.get("trigger"),
                                         "complete": (qrec.get("coverage") or {}).get("complete"),
                                         "required": (qrec.get("coverage") or {}).get("required"),
                                         "base_ref": ((qrec.get("change_impact") or {}).get("base_ref"))},
            "open_non_info": len(open_), "by_reason": dict(Counter(r["why_gen2"].split(" ->")[0] for r in rows)),
            "evidence_ids_named_by_more_than_one_open_issue": len(shared), "issues": rows})
    log = []
    for line in open(f"{run_dir}/execution_log.jsonl", encoding="utf-8"):
        e = json.loads(line)
        if e.get("event_type") in ("return_to_domain_agent", "d04_round", "escalate_to_human", "gate_check"):
            d = e.get("details") or {}
            log.append({"event": e["event_type"], "status": e.get("status"), "attempt": d.get("attempt"),
                        "rerun_agents": d.get("rerun_agents"), "reasons": d.get("reasons"),
                        "retry": d.get("retry"), "window": (d.get("budget") or {}).get("window_auto"),
                        "gate_total": (d.get("budget") or {}).get("gate_total"),
                        "run_total": (d.get("budget") or {}).get("run_total")})
    out["log"] = log
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for a in out["attempts"]:
        print(f"attempt {a['attempt']}: qc={a['qc_review']} open={a['open_non_info']} shared_evidence={a['evidence_ids_named_by_more_than_one_open_issue']}")
        for r, n in sorted(a["by_reason"].items(), key=lambda x: -x[1]):
            print(f"   {n:3d}  {r}")
    for e in log:
        print(e)


if __name__ == "__main__":
    main(sys.argv[1:])

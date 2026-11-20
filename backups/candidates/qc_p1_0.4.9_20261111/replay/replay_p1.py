"""P1 replay (sandbox only): re-run the QC step of one historical C round with the P1 engine.

Takes a COPY of C (a restored backup, never the live run), cuts its memory right after the impact QC
record of that round (entries with a higher id are deleted from the copy), turns on qc_same_round_full
and calls semantic_review('G2') exactly as the gate would. The impact record that is already there
stays (no impact re-run); the P1 engine then needs the full review. First call prints the packet; once a
subagent has answered, the second call prints the consolidated result.

usage: replay_p1.py <engine_root> <source_run_dir> <cut_entry_id> <out_dir>
"""
import json
import shutil
import sqlite3
import sys
from pathlib import Path

engine, src, cut, out = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])
sys.path.insert(0, str(engine))
sys.stdout.reconfigure(encoding="utf-8")

run = out / "run"
if not run.exists():
    shutil.copytree(src, run, ignore=shutil.ignore_patterns("agent_tasks", "reports", "run_owner.json"))
    info = json.loads((run / "run.json").read_text(encoding="utf-8"))
    info["config"]["qc_same_round_full"] = True
    (run / "run.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    db = sqlite3.connect(run / "memory.sqlite")
    db.execute("DELETE FROM entries WHERE id > ?", (cut,))
    db.commit()
    db.close()

from smpf_mas import ENGINE_VERSION  # noqa: E402
from smpf_mas.agents.backends import AgentTaskPending  # noqa: E402
from smpf_mas.agents.quality import QualityChecker  # noqa: E402
from smpf_mas.workflow import open_context  # noqa: E402

ctx = open_context(run)
qc = QualityChecker(ctx)
assert qc.same_round_full(), "flag not on"
try:
    qc.semantic_review("G2")
except AgentTaskPending as p:
    print(json.dumps({"status": "pending", "engine": ENGINE_VERSION, "packet": p.info}, ensure_ascii=False, indent=1))
    sys.exit(0)

recs = qc._round_records("G2", qc._review_subject("G2", qc.mem.get_entry("stage2/requirements"))[0])
issues = qc._semantic_issues("G2")
res = {"engine": ENGINE_VERSION, "cut": cut,
       "subject_version": qc.mem.get_entry("stage2/requirements")["version"],
       "reviews": [{"scope": r.get("scope"), "trigger": r.get("trigger"), "status": r.get("status"),
                    "prompt": r.get("prompt_version"), "findings": len(r.get("findings") or []),
                    "coverage": (r.get("coverage") or {}).get("complete")} for r in recs],
       "issues": [{"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"],
                   "evidence_ids": i.get("evidence_ids"), "resolution": i["resolution"], "waivable": i["waivable"]}
                  for i in issues],
       "full_qualifies": QualityChecker.qualifies_for_approval(recs[-1]) if recs else None}
(out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))

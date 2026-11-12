"""P0: baseline efficiency metrics of a recorded run (read-only, zero LLM).

Reads an extracted COPY of a run (memory.sqlite with mode=ro, agent_tasks listing) and prints the
indicators defined for acceptance F (touchpoints, individual decisions, LLM task packets, QC
records by scope, Gate attempts, issue instances). The same script runs on any later replay, so
before/after numbers are computed identically.

  python -B tools/baseline_metrics.py RUN_DIR [--out metrics.json]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sqlite3
import sys
from pathlib import Path


def metrics(run_dir: Path) -> dict:
    db = sqlite3.connect(f"file:{run_dir / 'memory.sqlite'}?mode=ro", uri=True)

    def rows(key):
        return [json.loads(p) for (p,) in db.execute("select payload from entries where key=? order by version", (key,))]

    out = {"run": run_dir.name}
    gates = {}
    for g in ("G1", "G2", "G3", "G4"):
        reps = rows(f"gate/{g}/report")
        if not reps:
            continue
        issues = {}
        for r in reps:
            for i in r["issues"]:
                if i["severity"] != "info":
                    issues.setdefault(i["issue_id"], i["code"])
        esc = [r for r in reps if r["decision"] == "escalate_to_human"]
        gates[g] = {"attempts": len(reps), "decisions": dict(collections.Counter(r["decision"] for r in reps)),
                    "issue_instances_non_info": len(issues),
                    "escalations_with_<=2_open": sum(1 for r in esc if sum(
                        1 for i in r["issues"] if i["resolution"] == "open") <= 2)}
    out["gates"] = gates
    dec = (rows("human/decisions") or [[]])[-1]
    out["human_decisions_total"] = len(dec)  # = touchpoints (one submission each)
    out["human_decisions_by_kind"] = dict(collections.Counter(d["decision"] for d in dec))
    rev = rows("human/G2/revision")
    out["g2_revisions"] = {"total": len(rev),
                           "touching_relation_values": sum(1 for r in rev if r["revision"].get("relations")),
                           "text_or_roof_only": sum(1 for r in rev if not r["revision"].get("relations"))}
    out["waivers"] = len((rows("workflow/waivers") or [{}])[-1])
    tasks = collections.Counter()
    td = run_dir / "agent_tasks"
    if td.exists():
        for n in td.iterdir():
            tasks[re.sub(r"__a\d+.*", "", n.name)] += 1
    out["llm_task_packets"] = {"total": sum(tasks.values()), "by_task": dict(tasks)}
    qc = collections.Counter()
    for g in ("G1", "G2", "G3"):
        for r in rows(f"gate/{g}/semantic_qc"):
            qc[(g, r.get("scope"), r.get("status"))] += 1
    out["semantic_qc_records"] = {f"{g}|{s}|{st}": n for (g, s, st), n in sorted(qc.items(), key=str)}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    m = metrics(Path(a.run_dir))
    text = json.dumps(m, indent=1, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

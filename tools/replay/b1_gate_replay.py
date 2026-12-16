"""Read-only replay of a recorded B1 G1/G2 gate through the B1 routing rules (engine 0.40.0, root-cause instruction of
2026-12-16, DEVELOPMENT).

Nothing is written to the run and no agent is called: the recorded memory (sqlite, opened read-only) supplies the
QC's own pre-routing gate report of every attempt, the stage output, the semantic-QC records and the workflow state as
they were just before that check. The routing rule under test is applied to a copy of that report; every write the rule
makes goes to RAM. Output holds issue codes, subjects, evidence ids, classes and budget counters only - never the
text of an issue (it paraphrases participant evidence).

  python tools/replay/b1_gate_replay.py <run_dir> <config.json> <out.json> [--gate G1]

The replay first applies the ORIGINAL rule of the run (config as recorded) and compares the result with the routed
report the run stored: a replay that does not reproduce the recorded routing is not trusted.
"""
from __future__ import annotations

import copy
import json
import sqlite3
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from smpf_mas import issue_groups, r3_b1_general as g  # noqa: E402
from smpf_mas.agents.quality import QualityChecker  # noqa: E402


class ReplayMem:
    """Memory as it stood when row `cutoff` was written (read-only; put() goes to RAM)."""

    def __init__(self, db: sqlite3.Connection, cutoff: int):
        self.rows = {}
        for key, ver, payload in db.execute("select key, version, payload from entries where id <= ? order by id", (cutoff,)):
            self.rows.setdefault(key, {})[ver] = json.loads(payload)
        self.ram: list = []

    def latest_version(self, key):
        v = self.rows.get(key)
        return max(v) if v else None

    def get(self, key, version=None):
        v = self.rows.get(key) or {}
        if not v:
            return None
        return copy.deepcopy(v[version if version is not None else max(v)]) if (version in v or version is None) else None

    def get_entry(self, key):
        v = self.rows.get(key)
        if not v:
            return None
        n = max(v)
        return {"key": key, "version": n, "payload": copy.deepcopy(v[n])}

    def put(self, key, payload):
        self.ram.append((key, copy.deepcopy(payload)))
        return 1000 + len(self.ram)


class Log:
    def __init__(self):
        self.events = []

    def event(self, kind, **kw):
        self.events.append((kind, kw))


def shim(db, cutoff, config, st):
    mem = ReplayMem(db, cutoff)
    qc = types.SimpleNamespace(mem=mem, SEMANTIC_KEYS=QualityChecker.SEMANTIC_KEYS,
                               qualifies_for_approval=QualityChecker.qualifies_for_approval)
    qc._review_subject = types.MethodType(QualityChecker._review_subject, qc)
    qc._qc_records = types.MethodType(QualityChecker._qc_records, qc)
    run = types.SimpleNamespace(ctx=types.SimpleNamespace(config=config, condition_id="B1", log=Log()))
    return run, qc


def summarize(report: dict) -> dict:
    out = {}
    for i in report["issues"]:
        if i["severity"] == "info":
            continue
        out[i["issue_id"]] = {"code": i["code"], "subject": i["subject"], "severity": i["severity"],
                              "resolution": i["resolution"], "waivable": bool(i.get("waivable")),
                              "evidence_ids": list(i.get("evidence_ids") or [])}
    return out


def klass(i: dict, promoted: set, waiting: set, held: set, carried_reason: dict) -> str:
    """The handling class of one issue after routing (see the report's table)."""
    iid = i["issue_id"]
    if i["severity"] == "info":
        return "info"
    if i["resolution"] == "carried_forward":
        r = carried_reason.get(iid, "")
        return "carried_after_qc_judgement" if r.startswith("judged") else "carried_budget_stop" if r == "budget stop" \
            else "carried_count_cap"
    if iid in promoted:
        return "returned_to_domain_agent"
    if iid in waiting:
        return "waiting_for_related_revision"
    if i["severity"] == "return":
        return "returned_to_domain_agent" if iid not in held else "held_for_a_person"
    if not i.get("waivable"):
        return "mandatory_block_person"
    if iid in held:
        return "held_for_a_person"
    return "person_decision"


def replay_attempt(db, cutoff_pre: int, final_hist: list, config: dict, prior_pre_reports: dict, force_stop=False,
                   states: list = None):
    rep_row = db.execute("select payload from entries where id=?", (cutoff_pre,)).fetchone()
    report = json.loads(rep_row[0])
    cutoff = cutoff_pre  # memory as of the QC's own report (the routed report is the next row)
    needs_v = max(v for (v,) in db.execute("select version from entries where key='stage1/needs' and id<=?", (cutoff,)))
    st_row = db.execute("select payload from entries where key='workflow/state' and id<=? order by id desc limit 1",
                        (cutoff,)).fetchone()
    st = json.loads(st_row[0])
    st.setdefault("gov", {}).setdefault("G1", {"history": [], "extension": None})
    st["gov"]["G1"]["history"] = [copy.deepcopy(h) for h in final_hist if h.get("version") <= needs_v]
    st["gov"]["G1"]["extension"] = None
    # the rest of the run's gov counters at that moment: only the G1 history (this gate) counts at G1
    st["gov"] = {"G1": st["gov"]["G1"]}
    st["gov_progress"] = {"G1": {str(v): g.actionable_keys(r["issues"]) for v, r in prior_pre_reports.items() if v < needs_v}}
    run, qc = shim(db, cutoff, config, st)
    if force_stop:
        from smpf_mas import r3_gov_flow
        real = r3_gov_flow.auto_return
        r3_gov_flow.auto_return = lambda *a, **k: (False, {"budget": None, "reasons": ["replay: revision stopped"]})
    try:
        routed = g.route(run, st, "G1", copy.deepcopy(report), qc)
    finally:
        if force_stop:
            r3_gov_flow.auto_return = real
    return report, routed, st, run, qc


def main(argv):
    run_dir, cfg_path, out_path = argv[:3]
    db = sqlite3.connect(f"file:{run_dir}/memory.sqlite?mode=ro", uri=True)
    config = json.load(open(cfg_path, encoding="utf-8"))
    rows = [(rid, ver) for rid, ver in db.execute("select id, version from entries where key='gate/G1/report' order by id")]
    pre = {ver: rid for rid, ver in rows if ver % 2 == 1}      # QC's own report of attempt k = version 2k-1
    routed_rec = {ver: json.loads(db.execute("select payload from entries where key='gate/G1/report' and version=?",
                                              (ver,)).fetchone()[0]) for rid, ver in rows if ver % 2 == 0}
    final_state = json.loads(db.execute("select payload from entries where key='workflow/state' order by id desc limit 1").fetchone()[0])
    final_hist = final_state["gov"]["G1"]["history"]
    pre_reports = {}
    for ver, rid in sorted(pre.items()):
        pre_reports[db.execute("select version from entries where key='stage1/needs' and id<=? order by id desc limit 1",
                               (rid,)).fetchone()[0]] = json.loads(db.execute("select payload from entries where id=?", (rid,)).fetchone()[0])
    out = {"run_dir": run_dir, "config_id": config.get("config_id"), "routing": config.get(g.CONFIG_KEY), "attempts": []}
    for k, (ver, rid) in enumerate(sorted(pre.items()), start=1):
        for stop in (False, True):
            report, routed, st, run, qc = replay_attempt(db, rid, final_hist, config, pre_reports, force_stop=stop)
            sm = (routed.get("summary") or {}).get("r3_b1_general_routing") or {}
            promoted = set(sm.get("returned") or [])
            waiting = set(sm.get("waiting_for_related_revision") or [])
            held = set(sm.get("support_findings_held_for_a_person") or [])
            reasons = sm.get("carried_reasons") or {}
            issues = {i["issue_id"]: i for i in routed["issues"]}
            rows_ = []
            for iid, i in issues.items():
                if i["severity"] == "info":
                    continue
                before = next(x for x in report["issues"] if x["issue_id"] == iid)
                rows_.append({"issue_id": iid, "code": i["code"], "subject": i["subject"],
                              "evidence_ids": list(i.get("evidence_ids") or []), "waivable": bool(i.get("waivable")),
                              "severity_before": before["severity"], "severity_after": i["severity"],
                              "resolution_after": i["resolution"],
                              "class": klass(i, promoted, waiting, held, reasons)})
            human = [r for r in rows_ if r["class"] in ("person_decision", "mandatory_block_person", "held_for_a_person")
                     or (r["class"] == "returned_to_domain_agent" and False)]
            groups = issue_groups.group_issues([i for i in routed["issues"] if i["resolution"] == "open"
                                                and i["severity"] in ("escalate", "blocked")])
            budget = (sm.get("budget") or {})
            rec = {"attempt": k, "needs_version": ver, "stop_forced": stop, "decision_before": report["decision"],
                   "decision_after": routed["decision"], "judged": sm.get("semantic_qc_judged_current_output"),
                   "counts": {c: sum(1 for r in rows_ if r["class"] == c) for c in sorted({r["class"] for r in rows_})},
                   "person_total": len(human), "groups_for_person": len(groups),
                   "budget": {k2: budget.get(k2) for k2 in ("window_auto", "window_auto_raw", "window_cap", "gate_total",
                                                           "gate_cap", "run_total", "run_cap")},
                   "stop_reasons": sm.get("stop_reasons"), "issues": rows_,
                   "events": [e[0] for e in run.ctx.log.events]}
            if not stop and not config.get(g.CONFIG_KEY) == g.RULE_ID_3:
                rec["recorded_routing_reproduced"] = (
                    {i["issue_id"]: (i["severity"], i["resolution"]) for i in routed["issues"]}
                    == {i["issue_id"]: (i["severity"], i["resolution"]) for i in routed_rec[ver + 1]["issues"]}
                    and routed["decision"] == routed_rec[ver + 1]["decision"])
            out["attempts"].append(rec)
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for a in out["attempts"]:
        print(f"attempt {a['attempt']} stop_forced={a['stop_forced']} decision {a['decision_before']}→{a['decision_after']} "
              f"judged={a['judged']} person={a['person_total']} groups={a['groups_for_person']} budget={a['budget']} "
              f"reproduced={a.get('recorded_routing_reproduced')} counts={a['counts']}")


if __name__ == "__main__":
    main(sys.argv[1:])

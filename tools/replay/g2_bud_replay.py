"""Read-only replay of a recorded B1 G2 gate through QFD1, B1-GEN5 and BUD1 (engine 0.42.0, researcher's instruction of
2026-12-16, DEVELOPMENT). No LLM is called, no recorded agent output or run file is changed (memory.sqlite is opened
read-only; every write the routing code makes goes to RAM).

  python tools/replay/g2_bud_replay.py <run_dir> <recorded_config.json> <out.json>

Records used: the QC's own (pre-routing) gate report of every G2 attempt, the stage-2 output of that version, the
semantic-QC records, the workflow state and the gate version history. Five variants over the SAME records:

  recorded  the recorded config (B1-GEN4, run limit 10): must reproduce what the run stored, or the replay is not trusted
  qfd1      the recorded config + QFD1 only
  gen5      the recorded config + B1-GEN5 only
  bud1      the recorded config + BUD1 only
  all       QFD1 + B1-GEN5 + BUD1

The new rules change what the engine itself emits, so the recorded pre-routing report is first brought to what the NEW program
checks would have emitted for the SAME recorded stage output, by code only (never by text):
  * QFD1: r3_qfd_rule.apply() on the report with the recorded stage-2 output (the real function);
  * B1-GEN5: R3_REVISION_OUT_OF_SCOPE and R3_SCOPE_EXPANSION_REQUEST are not emitted (stage-2 scope is the whole output);
  * BUD1: the budget counters / limits come from the real code (r3_gov.budget with the BUD1 parameters);
  * SEMANTIC_QC_NOT_PERFORMED (the last version had no review) is marked `qc_would_run`: with BUD1 / an unblocked return the
    gate runs the review (an agent call, NOT replayed). `judged_counterfactual` shows the routing with the QC assumed to
    complete without a new finding; it is a counterfactual, not a prediction.
Limits: agents and the QC are not re-run; what they would write differently under the new prompts is not replayed.

Output: issue codes, subjects, ids, classes and counters only; never the text of an issue.
"""
from __future__ import annotations

import copy
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b1_gate_replay as base  # noqa: E402
from smpf_mas import issue_groups, r3_b1_general as g, r3_gov, r3_gov_flow, r3_qfd_rule, r3_stage_budget  # noqa: E402

SCOPE_CODES = ("R3_REVISION_OUT_OF_SCOPE", "R3_SCOPE_EXPANSION_REQUEST")
VARIANTS = ("recorded", "qfd1", "gen5", "bud1", "all")


def variant_config(rec: dict, name: str) -> dict:
    c = copy.deepcopy(rec)
    if name in ("qfd1", "all"):
        c[r3_qfd_rule.CONFIG_KEY] = r3_qfd_rule.RULE_ID
    if name in ("gen5", "all"):
        c[g.CONFIG_KEY] = g.RULE_ID_5
    if name in ("bud1", "all"):
        c[r3_stage_budget.CONFIG_KEY] = r3_stage_budget.RULE_ID
    return c


def decide(issues: list) -> str:
    return g.decision_of(issues)


def adjust(report: dict, env: dict, config: dict) -> tuple[dict, dict]:
    """The recorded pre-routing report as the new program checks would have emitted it (by code only)."""
    r = copy.deepcopy(report)
    notes = {"scope_not_emitted": [], "qfd1_recorded_not_asked": [], "qc_would_run": []}
    out = []
    for i in r["issues"]:
        if g.level(config) >= 5 and i["code"] in SCOPE_CODES:
            notes["scope_not_emitted"].append(i["issue_id"])
            continue
        out.append(i)
    r["issues"] = out
    notes["qfd1_recorded_not_asked"] = [x[0] for x in r3_qfd_rule.apply(out, env, config)]
    r["decision"] = decide(out)
    return r, notes


def build_state(st0: dict, final_state: dict, pre_reports: dict, stage2_ver: int, config: dict) -> dict:
    st = copy.deepcopy(st0)
    gov = copy.deepcopy(final_state["gov"])
    for gate in ("G1", "G2"):
        if gate in gov:
            lim = stage2_ver if gate == "G2" else 10 ** 9
            gov[gate]["history"] = [h for h in gov[gate]["history"] if h.get("version", 0) <= lim]
            gov[gate]["extension"] = None
    st["gov"] = gov
    st["gov_progress"] = {"G2": {str(v): g.actionable_keys(r["issues"]) for v, r in pre_reports.items() if v < stage2_ver}}
    st["gov_carried"] = {}
    st["gov_stalled"] = {}
    st.pop("stage_budget_used", None)
    return st


def classes(routed: dict, pre: dict) -> list:
    sm = (routed.get("summary") or {}).get("r3_b1_general_routing") or {}
    promoted = set(sm.get("returned") or [])
    waiting = set(sm.get("waiting_for_related_revision") or [])
    held = set(sm.get("support_findings_held_for_a_person") or [])
    reasons = sm.get("carried_reasons") or {}
    rows = []
    for i in routed["issues"]:
        if i["severity"] == "info":
            continue
        before = next((x for x in pre["issues"] if x["issue_id"] == i["issue_id"]), i)
        rows.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"],
                     "evidence_ids": list(i.get("evidence_ids") or []), "waivable": bool(i.get("waivable")),
                     "severity_before": before["severity"], "severity_after": i["severity"],
                     "resolution_after": i["resolution"], "class": base.klass(i, promoted, waiting, held, reasons)})
    return rows


def main(argv):
    run_dir, cfg_path, out_path = argv[:3]
    db = sqlite3.connect(f"file:{run_dir}/memory.sqlite?mode=ro", uri=True)
    rec_cfg = json.load(open(cfg_path, encoding="utf-8"))
    rows = [(rid, ver) for rid, ver in db.execute("select id, version from entries where key='gate/G2/report' order by id")]
    qc_own = [(rid, ver) for rid, ver in rows]
    # the QC's own report of attempt k is the one written right after its check; a routed report follows only when routing
    # changed something. Distinguish them by the routing marker in the summary.
    pre, routed_rec = [], {}
    for rid, ver in qc_own:
        pl = json.loads(db.execute("select payload from entries where id=?", (rid,)).fetchone()[0])
        if (pl.get("summary") or {}).get("r3_b1_general_routing"):
            routed_rec[len(pre)] = pl
        else:
            pre.append((rid, ver, pl))
    final_state = json.loads(db.execute("select payload from entries where key='workflow/state' order by id desc limit 1").fetchone()[0])
    out = {"run_dir": run_dir, "recorded_config_id": rec_cfg.get("config_id"), "variants": list(VARIANTS), "attempts": [],
           "attempt_count": len(pre), "recorded_report_versions": len(rows)}
    pre_reports = {}
    for k, (rid, ver, report) in enumerate(pre, start=1):
        s2v = db.execute("select version from entries where key='stage2/requirements' and id<=? order by id desc limit 1",
                         (rid,)).fetchone()[0]
        pre_reports[s2v] = report
    for k, (rid, ver, report) in enumerate(pre, start=1):
        s2v = db.execute("select version from entries where key='stage2/requirements' and id<=? order by id desc limit 1",
                         (rid,)).fetchone()[0]
        env = json.loads(db.execute("select payload from entries where key='stage2/requirements' and version=?", (s2v,)).fetchone()[0])
        st0 = json.loads(db.execute("select payload from entries where key='workflow/state' and id<=? order by id desc limit 1",
                                    (rid,)).fetchone()[0])
        att = {"attempt": k, "stage2_version": s2v, "report_issues_all": len(report["issues"]),
               "open_by_severity": {s: sum(1 for i in report["issues"] if i["resolution"] == "open" and i["severity"] == s)
                                    for s in ("return", "escalate", "blocked")},
               "info_issues": sum(1 for i in report["issues"] if i["severity"] == "info"), "variants": {}}
        for name in VARIANTS:
            cfg = variant_config(rec_cfg, name)
            adj, notes = adjust(report, env, cfg)
            for cf in ("as_is", "judged_counterfactual", "budget_stop_after_final_qc"):
                st = build_state(st0, final_state, pre_reports, s2v, cfg)
                run, qc = base.shim(db, rid, cfg, st)
                qc.SEMANTIC_KEYS = dict(qc.SEMANTIC_KEYS)
                rep = copy.deepcopy(adj)
                real = real_ar = None
                if cf != "as_is":
                    # the final review of the last version is assumed to complete without a new finding
                    rep["issues"] = [i for i in rep["issues"] if i["code"] != "SEMANTIC_QC_NOT_PERFORMED"]
                    rep["decision"] = decide(rep["issues"])
                    real = g.qc_judged3
                    g.qc_judged3 = lambda *a, **kw: True
                if cf == "budget_stop_after_final_qc":
                    # every revision allowance is assumed used: the automatic revision stops (what is general is carried
                    # forward, what is mandatory goes to a person)
                    real_ar = r3_gov_flow.auto_return
                    r3_gov_flow.auto_return = lambda *a, **kw: (False, {"budget": None, "reasons": ["replay: revision stopped"]})
                try:
                    run.ctx.config = cfg
                    routed = g.route(run, st, "G2", rep, qc) if g.applies(run, "G2") else rep
                finally:
                    if real is not None:
                        g.qc_judged3 = real
                    if real_ar is not None:
                        r3_gov_flow.auto_return = real_ar
                rows_ = classes(routed, adj)
                p = r3_gov_flow._params(run)
                hist = st["gov"]["G2"]["history"]
                b = r3_gov.budget(hist, p, None, r3_gov_flow.run_total(st), "G2")
                groups = issue_groups.group_issues([i for i in routed["issues"] if i["resolution"] == "open"
                                                    and i["severity"] in ("escalate", "blocked")])
                person = [r for r in rows_ if r["class"] in ("person_decision", "mandatory_block_person", "held_for_a_person")]
                notes_ = dict(notes)
                notes_["qc_would_run"] = [i["issue_id"] for i in adj["issues"] if i["code"] == "SEMANTIC_QC_NOT_PERFORMED"]
                att["variants"].setdefault(name, {})[cf] = {
                    "decision_before": report["decision"], "decision_after": routed["decision"],
                    "counts": {c: sum(1 for r in rows_ if r["class"] == c) for c in sorted({r["class"] for r in rows_})},
                    "person_total": len(person), "groups_for_person": len(groups),
                    "person_by_code": {c: sum(1 for r in person if r["code"] == c) for c in sorted({r["code"] for r in person})},
                    "budget": {x: b.get(x) for x in ("gate_total", "gate_cap", "gate_max", "run_total", "run_cap", "run_max",
                                                     "window_auto", "window_cap")},
                    "notes": {k2: len(v) for k2, v in notes_.items()}, "issues": rows_}
            if name == "recorded":
                routed_ = routed_rec.get(k)
                got = att["variants"]["recorded"]["as_is"]
                want = {i["issue_id"]: (i["severity"], i["resolution"]) for i in (routed_ or report)["issues"]
                        if i["severity"] != "info"}
                have = {r["issue_id"]: (r["severity_after"], r["resolution_after"]) for r in got["issues"]}
                att["recorded_routing_reproduced"] = have == want
        out["attempts"].append(att)
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for a in out["attempts"]:
        for n in VARIANTS:
            v = a["variants"][n]["as_is"]
            j = a["variants"][n]["judged_counterfactual"]
            print(f"attempt {a['attempt']} {n:8s} as_is: {v['decision_before']}→{v['decision_after']} person={v['person_total']} "
                  f"budget={v['budget']['gate_total']}/{v['budget']['gate_cap']},{v['budget']['run_total']}/{v['budget']['run_cap']} | "
                  f"judged: person={j['person_total']} counts={j['counts']}")
        print("  recorded reproduced:", a.get("recorded_routing_reproduced"))


if __name__ == "__main__":
    main(sys.argv[1:])

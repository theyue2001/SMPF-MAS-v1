"""Read-only replay of a recorded B1 G1 gate through COV1 and B1-GEN4 (engine 0.41.0, researcher's instruction of
2026-12-16, DEVELOPMENT). No LLM is called and no recorded agent output is changed.

  python tools/replay/cov1_gen4_replay.py <run_dir> <recorded_config.json> <out.json>

What is replayed. The recorded memory (opened read-only) gives the QC's own pre-routing gate report of every attempt, the
stage-1 outputs, the semantic-QC records and the workflow state as they were. The routing code under test is applied to a
RAM copy of each report; nothing is written to the run. Four variants, same records:

  recorded  the recorded config (B1-GEN3): must reproduce the routing the run stored, or the replay is not trusted
  gen4      the recorded config with B1-GEN4 only (the T02 isolation and the stage-1 revision authority; core question and
            scope-expansion issues exist as recorded)
  cov1      the recorded config with COV1 only (rule change of the common method; the recorded routing otherwise)
  cov1_gen4 both

COV1 and GEN4 change what the engine itself emits, so the recorded pre-routing report is first brought to what the NEW
program checks would have emitted for the SAME recorded stage output, by code only (never by text):
  * R3_CORE_UNDETERMINED / R3_CORE_NEED_MISSING are not emitted under COV1 (no core judgement);
  * CANDIDATE_NOT_CARRIED is an info record under COV1 (a recorded decision, not a question);
  * R3_SCOPE_EXPANSION_REQUEST is not emitted when the stage-1 scope is the whole output (B1-GEN4);
  * the per-version `concerns` of the gate history are re-derived from the adjusted reports.
Limits: the QC and the agents are not re-run, so a finding the QC would not have raised on a UR written without a core
record, and the agent's own different output under the new prompts, are NOT replayed. This shows what the new routing does
with the same recorded issues, not what a new run would produce.

Output: issue codes, subjects, evidence ids, classes and counters only; never the text of an issue.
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
from smpf_mas import r3_b1_general as g, r3_gov  # noqa: E402

CORE_CODES = ("R3_CORE_UNDETERMINED", "R3_CORE_NEED_MISSING")
SCOPE_CODE = "R3_SCOPE_EXPANSION_REQUEST"


def variant_config(rec: dict, name: str) -> dict:
    c = copy.deepcopy(rec)
    if name in ("gen4", "cov1_gen4"):
        c[g.CONFIG_KEY] = g.RULE_ID_4
    if name in ("cov1", "cov1_gen4"):
        c["r3_need_rule"] = "COV1"
    return c


def adjust(report: dict, name: str) -> tuple[dict, dict]:
    """The recorded pre-routing report as the new program checks would have emitted it (by code only)."""
    r = copy.deepcopy(report)
    gone = {"core_judgement_withdrawn": [], "candidate_to_info_record": [], "scope_expansion_not_emitted": []}
    out = []
    for i in r["issues"]:
        if name in ("cov1", "cov1_gen4") and i["code"] in CORE_CODES:
            gone["core_judgement_withdrawn"].append(i["issue_id"])
            continue
        if name in ("gen4", "cov1_gen4") and i["code"] == SCOPE_CODE:
            gone["scope_expansion_not_emitted"].append(i["issue_id"])
            continue
        if name in ("cov1", "cov1_gen4") and i["code"] == "CANDIDATE_NOT_CARRIED" and i["resolution"] == "open":
            i["severity"], i["waivable"] = "info", False
            gone["candidate_to_info_record"].append(i["issue_id"])
        out.append(i)
    r["issues"] = out
    # the decision of a report the program built: re-derived from what is open
    sev = {i["severity"] for i in out if i["resolution"] == "open"}
    r["decision"] = ("return_to_domain_agent" if "return" in sev else "blocked" if "blocked" in sev else
                     "escalate_to_human" if "escalate" in sev else "abstain" if "abstain" in sev else "pass")
    return r, gone


def run_variant(db, name: str, rec_config: dict, pre_ids: dict, final_hist: list, pre_reports_raw: dict) -> list:
    config = variant_config(rec_config, name)
    adj = {v: adjust(rp, name)[0] for v, rp in pre_reports_raw.items()}
    hist = []
    for h in final_hist:
        h = copy.deepcopy(h)
        if h.get("version") in adj:
            h["concerns"] = r3_gov.open_concerns("stage1", adj[h["version"]]["issues"])
        hist.append(h)
    attempts = []
    for k, (ver, rid) in enumerate(sorted(pre_ids.items()), start=1):
        rep_row = db.execute("select payload from entries where id=?", (rid,)).fetchone()
        raw = json.loads(rep_row[0])
        needs_v = max(v for (v,) in db.execute("select version from entries where key='stage1/needs' and id<=?", (rid,)))
        report, gone = adjust(raw, name)
        st_row = db.execute("select payload from entries where key='workflow/state' and id<=? order by id desc limit 1",
                            (rid,)).fetchone()
        st = json.loads(st_row[0])
        st["gov"] = {"G1": {"history": [copy.deepcopy(h) for h in hist if h.get("version") <= needs_v], "extension": None}}
        st["gov_progress"] = {"G1": {str(v): g.actionable_keys(r["issues"]) for v, r in adj.items() if v < needs_v}}
        run, qc = base.shim(db, rid, config, st)
        routed = g.route(run, st, "G1", copy.deepcopy(report), qc)
        sm = (routed.get("summary") or {}).get("r3_b1_general_routing") or {}
        promoted = set(sm.get("returned") or [])
        waiting = set(sm.get("waiting_for_related_revision") or [])
        held = set(sm.get("support_findings_held_for_a_person") or [])
        stalled_kept = set(sm.get("stalled_kept_blocking") or [])
        reasons = sm.get("carried_reasons") or {}
        rows = []
        for i in routed["issues"]:
            if i["severity"] == "info":
                rows.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"], "class": "info_record"})
                continue
            before = next((x for x in report["issues"] if x["issue_id"] == i["issue_id"]), i)
            klass = ("stalled_kept_blocking_for_person" if i["issue_id"] in stalled_kept else
                     base.klass(i, promoted, waiting, held, reasons))
            rows.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"],
                         "evidence_ids": list(i.get("evidence_ids") or []), "waivable": bool(i.get("waivable")),
                         "severity_before": before["severity"], "severity_after": i["severity"],
                         "resolution_after": i["resolution"], "class": klass})
        person = [r for r in rows if r["class"] in ("person_decision", "mandatory_block_person", "held_for_a_person",
                                                    "stalled_kept_blocking_for_person")]
        bud = sm.get("budget") or {}
        attempts.append({"attempt": k, "needs_version": ver, "decision_before": report["decision"],
                         "decision_after": routed["decision"],
                         "counts": {c: sum(1 for r in rows if r["class"] == c) for c in sorted({r["class"] for r in rows})},
                         "person_total": len(person), "stop_reasons": sm.get("stop_reasons"),
                         "stalled_concerns": sm.get("stalled_concerns"),
                         "adjusted_by_rule": {k2: v for k2, v in gone.items() if v},
                         "budget": {k2: bud.get(k2) for k2 in ("window_auto", "window_auto_raw", "gate_total", "gate_cap",
                                                              "run_total", "run_cap")},
                         "issues": rows})
    return attempts


def main(argv):
    run_dir, cfg_path, out_path = argv[:3]
    db = sqlite3.connect(f"file:{run_dir}/memory.sqlite?mode=ro", uri=True)
    rec_config = json.load(open(cfg_path, encoding="utf-8"))
    rows = [(rid, ver) for rid, ver in db.execute("select id, version from entries where key='gate/G1/report' order by id")]
    pre = {ver: rid for rid, ver in rows if ver % 2 == 1}
    routed_rec = {ver: json.loads(db.execute("select payload from entries where key='gate/G1/report' and version=?",
                                              (ver,)).fetchone()[0]) for rid, ver in rows if ver % 2 == 0}
    final_state = json.loads(db.execute("select payload from entries where key='workflow/state' order by id desc limit 1")
                             .fetchone()[0])
    final_hist = final_state["gov"]["G1"]["history"]
    pre_reports = {}
    for ver, rid in sorted(pre.items()):
        nv = db.execute("select version from entries where key='stage1/needs' and id<=? order by id desc limit 1",
                        (rid,)).fetchone()[0]
        pre_reports[nv] = json.loads(db.execute("select payload from entries where id=?", (rid,)).fetchone()[0])
    out = {"run_dir": run_dir, "recorded_config_id": rec_config.get("config_id"),
           "recorded_routing": rec_config.get(g.CONFIG_KEY), "variants": {}}
    for name in ("recorded", "gen4", "cov1", "cov1_gen4"):
        out["variants"][name] = run_variant(db, name, rec_config, pre, final_hist, pre_reports)
    # the replay is trusted only if the recorded rule reproduces the routing the run stored
    ok = []
    for k, (ver, rid) in enumerate(sorted(pre.items()), start=1):
        rec = out["variants"]["recorded"][k - 1]
        stored = routed_rec[ver + 1]
        ok.append({i["issue_id"]: (i["severity"], i["resolution"]) for i in stored["issues"] if i["severity"] != "info"}
                  == {r["issue_id"]: (r["severity_after"], r["resolution_after"]) for r in rec["issues"]
                      if r["class"] != "info_record"} and stored["decision"] == rec["decision_after"])
    out["recorded_routing_reproduced_by_attempt"] = ok
    Path(out_path).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, atts in out["variants"].items():
        for a in atts:
            print(f"{name:10s} attempt {a['attempt']} {a['decision_before']}→{a['decision_after']} person={a['person_total']} "
                  f"stalled={a['stalled_concerns']} counts={a['counts']} stop={a['stop_reasons']}")
    print("recorded routing reproduced:", ok)


if __name__ == "__main__":
    main(sys.argv[1:])
